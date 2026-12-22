from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import uuid

os.environ.setdefault("APPDATA", ".")
import desktop_feeds as feeds


class TestDesktopFeeds(unittest.TestCase):
    def test_hermes_completed_desktop_replies_and_read_boundary(self):
        import receipts
        from feeds import Store
        path = self.root / "state.db"
        c = sqlite3.connect(path)
        self.addCleanup(c.close)
        c.executescript("""
          CREATE TABLE sessions(id,title,source,hidden,archived,parent_session_id,last_read_at);
          CREATE TABLE messages(id,session_id,role,content,timestamp,finish_reason,active,tool_calls);
          INSERT INTO sessions VALUES ('local-abc','Demo','local',0,0,NULL,NULL),
            ('gui-demo','Other','gui',0,0,NULL,0),('hidden','Hidden','gui',1,0,NULL,NULL),
            ('nested','Child','local',0,0,'local-abc',NULL);
          INSERT INTO messages VALUES (1,'local-abc','assistant','Tools',10,'tool_calls',1,'[]'),
            (2,'local-abc','assistant','First',11,'stop',1,NULL),
            (3,'local-abc','assistant','Next',13,'stop',1,NULL),
            (4,'gui-demo','assistant','Other',13,'end_turn',1,NULL),
            (5,'hidden','assistant','Hidden',13,'stop',1,NULL),
            (6,'nested','assistant','Nested',13,'stop',1,NULL),
            (7,'local-abc','assistant','Removed',13,'stop',0,NULL);
        """)
        with patch.object(feeds,'HERMES_DB',path), patch.object(receipts,'HERMES_DB',path):
            self.assertEqual({n.body for n in feeds.hermes(12)}, {'Next','Other'})
            store = Store(':memory:')
            self.addCleanup(store.c.close)
            reader = receipts.Receipts()
            with patch('feeds.time.time',return_value=15):
                self.assertTrue(store.collect(5, feeds.hermes, 9))
                self.assertFalse(store.collect(5, feeds.hermes, 9))
            self.assertEqual(len(store.items(5)), 3)
            self.assertFalse(reader.sync(store,5))
            with c:
                c.execute("UPDATE sessions SET last_read_at=12 WHERE id='local-abc'")
            self.assertTrue(reader.sync(store,5))
            self.assertEqual({n.body for n in store.items(5) if n.unread}, {'Next','Other'})

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_zcode_excludes_tools_nested_and_errors(self):
        db = self.root / "db.sqlite"
        sid = "sess_" + str(uuid.uuid4())
        nested = "sess_" + str(uuid.uuid4())
        c = sqlite3.connect(db)
        self.addCleanup(c.close)
        c.executescript("""
            CREATE TABLE session(id,title,parent_id,time_deleted,time_archived,task_type,time_updated);
            CREATE TABLE message(session_id,id TEXT,time_updated,sequence,data);
            CREATE TABLE part(session_id,message_id TEXT,sequence,data);
        """)
        for session,parent in [(sid,None),(nested,sid)]:
            c.execute("INSERT INTO session VALUES (?, 'Demo',?,NULL,NULL,'interactive',2000)",(session,parent))
            for mid, finish in enumerate(["stop","tool-calls","error"]):
                data = {"role":"assistant","finish":finish,"time":{"completed":2000}}
                c.execute("INSERT INTO message VALUES (?,?,2000,?,?)",(session,mid,mid,json.dumps(data)))
                for idx, kind in enumerate(["reasoning","text"]):
                    data = {"type":kind,"text":kind}
                    c.execute("INSERT INTO part VALUES (?,?,?,?)",(session,mid,idx,json.dumps(data)))
        c.commit()
        with patch.object(feeds,"Z_DB",db):
            notes = list(feeds.zcode(1))
            self.assertEqual([(n.app,n.body,n.at) for n in notes],[(3,"text",2)])
            self.assertEqual(feeds.sidebar_title(notes[0]), "Demo")
            c.execute("UPDATE session SET parent_id=NULL")
            c.commit()
            self.assertIsNone(feeds.sidebar_title(notes[0]))
            self.assertEqual(list(feeds.zcode(3)),[])

    def test_kimi_waits_for_completed_turn_and_partial_lines(self):
        root = self.root / "sessions"
        file = root / "example/agents/main/wire.jsonl"
        file.parent.mkdir(parents=True)
        db = self.root / "conversations.sqlite"
        c = sqlite3.connect(db)
        self.addCleanup(c.close)
        c.execute("CREATE TABLE conversations(conversation_id,title,kernel_records_path,kernel_type,origin,updated_at_ms)")
        c.execute("INSERT INTO conversations VALUES (?,'Demo',?,'kimi-code-v2','client',5000)",
                  (str(uuid.uuid4()),str(file)))
        c.commit()
        def event(kind, **values):
            return json.dumps({"type":"context.append_loop_event","time":4000,
                               "event":dict(type=kind,turnId="3",step=1,**values)}) + "\n"
        text = event("content.part",part={"type":"think","think":"ignored"})
        text += event("content.part",part={"type":"text","text":"Example"})
        text += event("step.end",finishReason="end_turn")
        end = json.dumps({"type":"turn.ended","time":4100,"turnId":3,"reason":"completed"})
        file.write_text(text+end,encoding="utf8")
        with patch.object(feeds,"K_DB",db), patch.object(feeds,"K_ROOT",root):
            source = feeds.Kimi()
            self.assertFalse(list(source.scan(0)))
            with file.open("ab") as f:
                f.write(b"\n")
            notes = list(source.scan(0))
            self.assertEqual([(n.app,n.body,n.at) for n in notes],[(4,"Example",4)])
            self.assertEqual(list(source.scan(0)),[])
            file.write_text(text+end.replace("completed","cancelled")+"\n",encoding="utf8")
            self.assertEqual(list(source.scan(0)),[])
            with patch.object(feeds, "K_ROOT", self.root / "elsewhere"):
                self.assertEqual(list(feeds.Kimi().scan(0)),[])

    def _hermes_db(self, path, rows=()):
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as c, c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS sessions(id,title,source,hidden,archived,parent_session_id,last_read_at);
                CREATE TABLE IF NOT EXISTS messages(id,session_id,role,content,timestamp,finish_reason,active,tool_calls);
            """)
            for mid, sid, title, body, ts, read_at in rows:
                c.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,'gui',0,0,NULL,?)", (sid, title, read_at))
                c.execute("INSERT OR REPLACE INTO messages VALUES (?,?, 'assistant',?,?,'stop',1,NULL)", (mid, sid, body, ts))
        return path

    def test_hermes_reads_multiple_profiles_and_syncs_per_profile_receipts(self):
        import receipts
        from feeds import Store
        default_db = self._hermes_db(self.root / "hermes" / "state.db", [(1, "s_def", "Main", "From default", 20, None)])
        scout_db = self._hermes_db(self.root / "hermes" / "profiles" / "scout" / "state.db",
                                   [(1, "s_one", "Report", "From scout", 25, None)])
        muse_db = self._hermes_db(self.root / "hermes" / "profiles" / "muse" / "state.db",
                                  [(2, "s_one", "Draft", "From muse", 30, 30)])
        # Unsafe folder names are ignored.
        self._hermes_db(self.root / "hermes" / "profiles" / ".hidden" / "state.db",
                        [(1, "s_bad", "Bad", "Ignored", 30, None)])

        with patch.object(feeds, "HERMES_DB", default_db), patch.object(receipts, "HERMES_DB", default_db):
            self.assertTrue(feeds.hermes_in_use())
            store = Store(":memory:")
            self.addCleanup(store.c.close)
            with patch("feeds.time.time", return_value=40):
                self.assertTrue(store.collect(5, feeds.hermes, 10))
            got = {(n.key, n.target, n.body, feeds.hermes_agent(n.target)) for n in store.items(5)}
            self.assertEqual(got, {
                ("h:s_def:1", "s_def", "From default", None),
                ("h:scout:s_one:1", "scout/s_one", "From scout", "scout"),
                ("h:muse:s_one:2", "muse/s_one", "From muse", "muse"),
            })
            reader = receipts.Receipts()
            with patch("receipts.time.time", return_value=40):
                # muse already has last_read_at=30; scout and default are still unread.
                self.assertTrue(reader.sync(store, 5))
            self.assertEqual({n.target for n in store.items(5) if n.unread}, {"s_def", "scout/s_one"})
            # Corrupting muse's db must not prevent scout's receipt from syncing.
            muse_db.write_bytes(b"corrupt")
            with closing(sqlite3.connect(scout_db)) as c, c:
                c.execute("UPDATE sessions SET last_read_at=26 WHERE id='s_one'")
            with patch("receipts.time.time", return_value=40):
                self.assertTrue(reader.sync(store, 5))
            self.assertEqual({n.target for n in store.items(5) if n.unread}, {"s_def"})

    def test_hermes_isolates_corrupt_profile_and_raises_on_transient_lock(self):
        from feeds import Store
        default_db = self._hermes_db(self.root / "hermes" / "state.db", [(1, "s_def", "Main", "Healthy", 20, None)])
        bad_db = self.root / "hermes" / "profiles" / "broken" / "state.db"
        bad_db.parent.mkdir(parents=True)
        bad_db.write_bytes(b"not a sqlite file")

        with patch.object(feeds, "HERMES_DB", default_db):
            store = Store(":memory:")
            self.addCleanup(store.c.close)
            with patch("feeds.time.time", return_value=30):
                self.assertTrue(store.collect(5, feeds.hermes, 10))
            self.assertEqual([n.body for n in store.items(5)], ["Healthy"])

            busy = sqlite3.OperationalError("database is locked")
            busy.sqlite_errorcode = 5  # SQLITE_BUSY
            with patch.object(feeds, "_query_hermes_db", side_effect=busy):
                with self.assertRaises(sqlite3.OperationalError):
                    store.collect(5, feeds.hermes, 10)

    def test_hermes_recovers_replies_from_temporarily_moved_profile_across_restarts(self):
        from feeds import Store
        store_path = self.root / "inbox.sqlite"
        hermes_root = self.root / "hermes"
        scout_dir = hermes_root / "profiles" / "scout"
        muse_db = self._hermes_db(hermes_root / "profiles" / "muse" / "state.db",
                                  [(1, "m1", "Muse", "Initial muse", 100, None)])
        scout_db = self._hermes_db(scout_dir / "state.db",
                                   [(1, "s1", "Scout", "Initial scout", 100, None)])
        away_dir = self.root / "away_scout"

        with patch.object(feeds, "HERMES_DB", hermes_root / "state.db"):
            self.assertTrue(feeds.hermes_in_use())
            store = Store(store_path)
            with patch("feeds.time.time", return_value=110):
                self.assertTrue(store.collect(5, feeds.hermes, 50))
            store.c.close()

            # While panel is closed for hours, scout receives a reply at t=150 and is moved away.
            self._hermes_db(scout_db, [(2, "s1", "Scout", "Said while away", 150, None)])
            scout_dir.rename(away_dir)

            # Panel reopens much later at t=1000, muse keeps talking up to t=1500, and panel restarts again.
            store = Store(store_path)
            with patch("feeds.time.time", return_value=1000):
                store.collect(5, feeds.hermes, 1000)
            self._hermes_db(muse_db, [(2, "m1", "Muse", "Later muse", 1450, None)])
            with patch("feeds.time.time", return_value=1500):
                self.assertTrue(store.collect(5, feeds.hermes, 1000))
            store.c.close()

            # Scout returns after restart at t=2000 (well beyond the normal 120s lookback window).
            away_dir.rename(scout_dir)
            store = Store(store_path)
            self.addCleanup(store.c.close)
            with patch("feeds.time.time", return_value=2000):
                self.assertTrue(store.collect(5, feeds.hermes, 2000))
            bodies = {n.body for n in store.items(5)}
            self.assertIn("Said while away", bodies)
            self.assertIn("Later muse", bodies)

    def test_panel_reveals_hermes_profiles_and_prefixes_agent_on_screen(self):
        import runpy
        import threading
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtWidgets import QApplication
        from feeds import Store

        app = QApplication.instance() or QApplication(["AgentInboxTest", "-platform", "offscreen"])
        self.assertIsNotNone(app)
        self._hermes_db(self.root / "hermes" / "profiles" / "scout" / "state.db",
                        [(1, "s1", "Daily Brief", "All green", 100, None)])
        prefs_path = self.root / "settings.json"
        prefs_path.write_text(json.dumps({
            "visible": ["GPT"],
            "tones": ["wood", "water", "strings", "drum", "glass"],
        }))
        ns = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))
        store = Store(":memory:")
        self.addCleanup(store.c.close)
        store.c.execute("INSERT INTO notes VALUES (5, 'h:scout:s1:1', 'scout/s1', 'Daily Brief', 'All green', 100, 1)")
        monitor = ns["Monitor"]()
        monitor.stop = threading.Event()
        with patch.dict(ns["Panel"].__init__.__globals__, DIR=self.root, PREF=prefs_path,
                        HERMES_DB=self.root / "hermes" / "state.db"):
            panel = ns["Panel"](store, monitor)
            self.addCleanup(panel.tray.hide)
            self.addCleanup(panel.close)
            self.assertIn(5, panel.visible_ids)
            self.assertEqual(panel.title_for(panel.items[5][0]), "Daily Brief")
            pix = QPixmap(panel.size())
            painter = QPainter(pix)
            panel.paint(painter)
            painter.end()
            row_tips = [tip for _, key, tip in panel.hits if key == ("row", 5, "h:scout:s1:1")]
            self.assertTrue(row_tips and "scout · Daily Brief" in row_tips[0])


if __name__ == "__main__":
    unittest.main()
