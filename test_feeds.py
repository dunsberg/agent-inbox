"""Synthetic tests. No installed agent or live conversation is needed."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from unittest.mock import patch

os.environ.setdefault("APPDATA", ".")
import feeds


class FeedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def database(self, path, sql):
        with closing(sqlite3.connect(path)) as c:
            c.executescript(sql)

    def test_codex_only_returns_final_answers(self):
        self.database(self.root / "state_5.sqlite", """
            CREATE TABLE threads(id, name, title, archived, source);
            INSERT INTO threads VALUES ('demo', 'Plan', 'Draft', 0, 'desktop');
        """)
        self.database(self.root / "thread_history_1.sqlite", """
            CREATE TABLE thread_turns(thread_id,turn_id,final_agent_item_id,completed_at,status);
            CREATE TABLE thread_items(thread_id,turn_id,item_id,item_json);
            INSERT INTO thread_turns VALUES
              ('demo','1','a',100,'completed'), ('demo','2','b',101,'completed'),
              ('demo','3','c',102,'interrupted');
            INSERT INTO thread_items VALUES
              ('demo','1','a','{"phase":"final_answer","text":"**Done**"}'),
              ('demo','2','b','{"phase":"commentary","text":"Working"}'),
              ('demo','3','c','{"text":"Partial"}');
        """)
        with patch.object(feeds, "CODEX", self.root):
            notes = list(feeds.gpt(0))
            self.assertEqual([(n.title, n.body) for n in notes], [("Plan", "Done")])
            self.assertEqual(list(feeds.gpt(101)), [])

    def test_antigravity_uses_utf8_offsets_and_waits_for_idle(self):
        path = self.root / "summary.db"
        self.database(path, """
            CREATE TABLE conversation_summaries(conversation_id,title,last_modified_time,
                last_user_input_step_index,step_count,last_user_input_time,status,
                not_fully_idle,killed,nesting_depth);
            CREATE TABLE conversations_fts(conversation_id,chunk_index,agent_step_byte_offsets,agent_body);
            INSERT INTO conversation_summaries VALUES ('sample','Example','2026-01-02T00:00:00Z',
                1,3,'turn','CASCADE_RUN_STATUS_IDLE',0,0,0);
            INSERT INTO conversations_fts VALUES ('sample',0,'[[0,0],[2,3]]','前完成');
        """)
        with patch.object(feeds, "AG", path):
            self.assertEqual([n.body for n in feeds.antigravity(0)], ["完成"])
            self.database(path, "UPDATE conversation_summaries SET not_fully_idle=1;")
            self.assertEqual(list(feeds.antigravity(0)), [])

    def test_claude_waits_for_complete_lines_and_maps_desktop_session(self):
        sid = "00000000-0000-4000-8000-000000000001"
        project = self.root / "projects" / "example"
        project.mkdir(parents=True)
        desktop = self.root / "desktop" / "account" / "team"
        desktop.mkdir(parents=True)
        (desktop / "local_example.json").write_text(json.dumps({
            "sessionId": "local_" + sid, "cliSessionId": sid, "title": "Demo"
        }))
        transcript = project / (sid + ".jsonl")
        entry = {"timestamp": "2026-01-01T00:00:00Z", "type": "assistant",
                 "message": {"id": "sample", "stop_reason": "end_turn",
                             "content": [{"type": "text", "text": "Hello"}]}}
        transcript.write_bytes(json.dumps(entry).encode())
        with patch.object(feeds, "CLAUDE", project.parent), patch.object(feeds, "DESKTOP", self.root / "desktop"):
            reader = feeds.Claude()
            self.assertEqual(list(reader.scan(0)), [])
            with transcript.open("ab") as f:
                f.write(b"\n")
            notes = list(reader.scan(0))
            self.assertEqual([(n.target, n.body) for n in notes], [("local_" + sid, "Hello")])
            self.assertEqual(list(reader.scan(0)), [])

    def _write_claude_session(self, sid, text, at="2026-01-01T00:00:00Z", **extra):
        project = self.root / "projects" / "example"
        project.mkdir(parents=True, exist_ok=True)
        rows = [
            {"type": "queue-operation"},
            {"timestamp": at, "type": "user", "entrypoint": "claude-desktop",
             "message": {"content": "Run"}, **extra},
            {"timestamp": at, "type": "assistant", "entrypoint": "claude-desktop", **extra,
             "message": {"id": "m1", "stop_reason": "end_turn",
                         "content": [{"type": "text", "text": text}]}},
        ]
        (project / f"{sid}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        return project.parent

    def test_claude_skips_inherited_background_runs_unless_listed_in_desktop(self):
        main_sid = "00000000-0000-4000-8000-000000000011"
        sub_sid = "00000000-0000-4000-8000-000000000012"
        listed_sid = "00000000-0000-4000-8000-000000000013"
        claude_dir = self._write_claude_session(main_sid, "Visible reply")
        self._write_claude_session(sub_sid, "Subagent output", entrypointInherited=True)
        self._write_claude_session(listed_sid, "Desktop listed", entrypointInherited=True)
        desktop = self.root / "desktop" / "acc" / "org"
        desktop.mkdir(parents=True)
        (desktop / "local_listed.json").write_text(json.dumps({
            "sessionId": "local_" + listed_sid, "cliSessionId": listed_sid, "title": "Listed"
        }))
        with patch.object(feeds, "CLAUDE", claude_dir), patch.object(feeds, "DESKTOP", self.root / "desktop"):
            got = [(n.target, n.body) for n in feeds.Claude().scan(0)]
            self.assertEqual(set(got), {(main_sid, "Visible reply"), ("local_" + listed_sid, "Desktop listed")})

    def test_store_prunes_legacy_inherited_claude_runs_once(self):
        kept = "00000000-0000-4000-8000-000000000021"
        sub = "00000000-0000-4000-8000-000000000022"
        gone = "00000000-0000-4000-8000-000000000023"
        listed = "00000000-0000-4000-8000-000000000024"
        claude_dir = self._write_claude_session(kept, "Main")
        self._write_claude_session(sub, "Sub", entrypointInherited=True)
        self._write_claude_session(listed, "Listed", entrypointInherited=True)
        desktop = self.root / "desktop" / "acc" / "org"
        desktop.mkdir(parents=True)
        (desktop / "local_bad.json").write_text("{")
        (desktop / "local_ok.json").write_text(json.dumps({
            "sessionId": "local_" + listed, "cliSessionId": listed, "title": "Kept Desktop"
        }))
        now = time.time()
        store = feeds.Store(self.root / "prune.sqlite")
        with closing(store.c), patch.object(feeds, "CLAUDE", claude_dir), patch.object(feeds, "DESKTOP", self.root / "desktop"):
            seed = [kept, sub, gone, "local_" + sub, listed]
            store.collect(2, lambda _: [feeds.Note(2, "c:" + t, t, "T", "Old", now - 40) for t in seed], now - 50)
            store.collect(0, lambda _: [feeds.Note(0, "g:1", sub, "T", "OtherApp", now - 40)], now - 50)
            reader = feeds.Claude()
            # Pre-consume live transcripts so collect only observes pruning.
            list(reader.scan(0))
            self.assertTrue(store.collect(2, reader.scan, now))
            self.assertEqual({n.target for n in store.items(2)}, {kept, gone, "local_" + sub, listed})
            self.assertEqual([n.target for n in store.items(0)], [sub])
            self.assertFalse(store.collect(2, reader.scan, now))

    def test_unread_is_persistent_and_scoped_to_app(self):
        path = self.root / "store.sqlite"
        start = time.time()
        notes = [feeds.Note(0, str(i), "thread", "Test", "Old", start - 500 - i)
                 for i in range(6)]

        def reader(since):
            return [n for n in notes if n.at >= since]

        db = feeds.Store(path)
        with closing(db.c):
            db.collect(0, reader, start)
            self.assertEqual([n.unread for n in db.items(0)], [0, 0, 0])
            notes.extend(feeds.Note(0, "new" + str(i), "thread", "Test", "New", start + i)
                         for i in range(2))
            db.collect(0, reader, start)
            db.collect(1, lambda _: [feeds.Note(1, "other", "demo", "Test", "New", start)], start)
            self.assertEqual(db.items(0)[0].key, "new1")
            db.read(0, "new1")
        db = feeds.Store(path)
        with closing(db.c):
            self.assertFalse(db.collect(0, reader, start))
            self.assertEqual([n.unread for n in db.items(0)], [0, 1, 0, 0, 0])
            db.read(0)
            self.assertFalse(any(n.unread for n in db.items(0)))
            self.assertTrue(db.items(1)[0].unread)

    def test_existing_store_upgrades_with_shards_table(self):
        path = self.root / "legacy.sqlite"
        with closing(sqlite3.connect(path)) as old:
            with old:
                old.execute("create table notes (app integer,k text primary key,target text,title text,body text,at real,unread integer)")
                old.execute("create table sync(app integer primary key, last real, born real)")
                old.execute("insert into notes values (5,'h:s:1','s','Title','Saved',10,1)")
                old.execute("insert into sync values (5,200,1)")

        def sharded_reader(since, shards):
            yield feeds.ShardState("scout", since)
        sharded_reader.sharded = True

        store = feeds.Store(path)
        with closing(store.c):
            self.assertEqual([n.body for n in store.items(5)], ["Saved"])
            store.collect(5, sharded_reader, 1)
            self.assertEqual(store.c.execute("select shard,retry_since from shards").fetchall(), [("scout", 80.0)])


if __name__ == "__main__":
    unittest.main()
