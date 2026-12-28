"""Synthetic conversation view events. No installed clients required."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("APPDATA", tempfile.gettempdir())
import receipts
from feeds import Store


class ReadSync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        paths = patch.multiple(receipts, CODEX=root, AG=root/"ag.db", DESKTOP=root,
                               TASKS=root/"tasks.db", K_DB=root/"kimi.db", KIMI_AGENT=root)
        paths.start()
        self.addCleanup(paths.stop)
        transcripts = patch("written.CLAUDE", root)
        transcripts.start()
        self.addCleanup(transcripts.stop)
        self.store = Store(":memory:")
        self.addCleanup(self.store.c.close)
        self.reader = receipts.Receipts()
        self.id = str(uuid4())
        self.other = str(uuid4())

    def seed(self, app, prefix=""):
        self.app = app
        self.target = prefix+self.id
        with self.store.c:
            self.store.c.executemany("INSERT INTO notes VALUES (?, ?, ?, 'Same title', '', ?, 1)", [
                (app, "g:a", self.target, 10), (app, "g:b", self.target, 20),
                (app, "g:c", prefix+self.other, 9)])

    def check(self, expected, changed=True):
        self.assertEqual(self.reader.sync(self.store, self.app), changed)
        items = self.store.items(self.app)
        self.assertEqual(len(items), 3)
        self.assertEqual({n.key for n in items if n.unread}, {"g:"+s for s in expected})
        self.assertFalse(self.reader.sync(self.store, self.app))

    def client(self, path, sql):
        c = sqlite3.connect(path)
        self.addCleanup(c.close)
        c.executescript(sql)
        return c

    def test_codex_turn_boundary_and_stale_receipt(self):
        self.seed(0)
        state = self.client(self.root/"state_5.sqlite",
            "CREATE TABLE thread_read_receipts(thread_id, first_unread_turn, last_published_turn)")
        hist = self.client(self.root/"thread_history_1.sqlite",
            "CREATE TABLE thread_turns(thread_id, turn_id, rollout_ordinal)")
        with hist, state:
            hist.executemany("INSERT INTO thread_turns VALUES(?,?,?)",
                             [(self.id, "a", 1), (self.id, "b", 2)])
            state.execute("INSERT INTO thread_read_receipts VALUES(?, 'missing', 'b')", (self.id,))
        self.check("abc", False)
        with state:
            state.execute("UPDATE thread_read_receipts SET first_unread_turn='b'")
        self.check("bc")
        with state:
            state.execute("UPDATE thread_read_receipts SET first_unread_turn=NULL,last_published_turn='a'")
        self.check("bc", False)
        with state:
            state.execute("UPDATE thread_read_receipts SET last_published_turn='b'")
        self.check("c")

    def test_antigravity_timestamp_and_quoted_text(self):
        self.seed(1)
        path = self.root/"annotations"/(self.id+".pbtxt")
        path.parent.mkdir()
        path.write_text('title:"last_user_view_time:{seconds:30}"')
        self.check("abc", False)
        path.write_text("last_user_view_time: { seconds: 19 nanos: 999000000 }")
        self.check("bc")

    def test_claude_matching_desktop_session_only(self):
        self.seed(2, "local_")
        path = self.root/"user"/"account"/(self.target+".json")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(sessionId=self.other, lastFocusedAt=15000)))
        self.check("abc", False)
        path.write_text(json.dumps(dict(sessionId=self.target, lastFocusedAt=15000)))
        self.check("bc")

    def desktop_chat(self, target, title):
        path = self.root/"user"/"account"/(target+".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(sessionId=target, title=title, lastFocusedAt=5000)))
        return path

    def test_claude_reply_arrives_while_already_viewing(self):
        self.seed(2, "local_")
        self.desktop_chat(self.target, "Chat")
        self.desktop_chat("local_"+self.other, "Chat 2")
        with patch("receipts.claude_foreground", return_value=(42, "Chat")):
            self.check("c")

    def test_claude_does_not_guess_from_background_or_duplicate_titles(self):
        self.seed(2, "local_")
        self.desktop_chat(self.target, "Chat")
        with patch("receipts.claude_foreground") as active:
            for value in (None, (42, "Chat 2"), (42, "")):
                active.return_value = value
                self.check("abc", False)
            active.side_effect = [(42, "Chat"), (42, "Other")]
            self.assertFalse(self.reader.sync(self.store, 2))
            active.side_effect = None
            active.return_value = (42, "Chat")
            other = self.desktop_chat("local_"+str(uuid4()), "Chat")
            self.check("abc", False)
            other.write_text("{")
            self.check("abc", False)

    def test_claude_terminal_title_is_not_a_desktop_receipt(self):
        self.seed(2)
        with patch("receipts.claude_foreground", return_value=(42, "Same title")):
            self.check("abc", False)

    def test_zcode_badge_cleared_only_through_known_reply(self):
        self.seed(3, "sess_")
        index = self.client(receipts.TASKS, """CREATE TABLE tasks(task_id,unread_at,last_unread_at,
            cli_updated_at,task_status,deleted,archived)""")
        with index:
            index.execute("INSERT INTO tasks VALUES (?,11000,11000,12000,'completed',0,0)", (self.target,))
        self.check("abc", False)
        with index:
            index.execute("UPDATE tasks SET unread_at=NULL")
        self.check("bc")
        with index:
            index.execute("UPDATE tasks SET cli_updated_at=21000")
        with patch("receipts.time.time", return_value=22):
            self.check("bc", False)
        with patch("receipts.time.time", return_value=27):
            self.check("c")

    def test_kimi_unread_list_and_freshness(self):
        self.seed(4)
        index = self.client(receipts.K_DB, """CREATE TABLE conversations(
            conversation_id,conversation_key,updated_at_ms,origin)""")
        name = "agent:main:main:demo:"+self.id
        with index:
            index.execute("INSERT INTO conversations VALUES (?,?,21000,'client')", (self.id, name))
        path = self.root/"conversation-unread.json"
        (self.root/"conversation-statuses.json").write_text(json.dumps({name: "completed"}))
        for bad in ["[", "{}", "[null]", '["unknown"]']:
            path.write_text(bad)
            self.check("abc", False)
        path.write_text("[]")
        os.utime(path, (15, 15))
        self.check("bc")
        for key in (self.id, name):
            path.write_text(json.dumps([key]))
            self.check("bc", False)
        path.write_text(json.dumps([self.other]))
        self.check("c")

    def test_missing_clients_and_manual_read(self):
        self.seed(0)
        self.store.read(0, "g:c")
        self.check("ab", False)
        self.store.read(0)
        self.check("", False)
