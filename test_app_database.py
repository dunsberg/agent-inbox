"""Reading another app's database leaves its folder as it was. The apps are made up. No installed clients required."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("APPDATA", tempfile.gettempdir())
import desktop_feeds
import feeds
import questions
import receipts

# An app in a process of its own. It runs every line it gets on its database and never waits for a lock. "crash" ends
# it at once. It has to do that itself: on Windows, killing it from here could reach only the launcher of a venv.
APP = """
import os, sqlite3, sys
c = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=0)
for line in sys.stdin:
    if line.strip() == "crash":
        os._exit(1)
    try:
        c.execute(line).fetchall()
    except sqlite3.Error as error:
        print(error, flush=True)
    else:
        print("done", flush=True)
c.close()
"""
# Replies on many pages. A reader that has the first one still has most of the file before it.
MANY = ("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<300) "
        "INSERT INTO replies SELECT printf('old %0500d', i) FROM n")


def snapshot(folder):
    """Every file in a folder, with a hash of its content."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


class AppCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "app.db"

    def app(self, mode="wal"):
        """An app in this process that has its database open, with one reply in it."""
        c = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self.addCleanup(c.close)
        c.execute(f"PRAGMA journal_mode={mode}")
        c.execute("CREATE TABLE replies(body)")
        c.execute("INSERT INTO replies VALUES ('Done')")
        return c

    def start_app(self, *lines):
        """Start an app in another process. Returns a function that runs one more line there and says how it went."""
        app = subprocess.Popen([sys.executable, "-B", "-c", APP, str(self.path)],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for step in (lambda: app.wait(20), app.stdout.close, app.stdin.close):
            self.addCleanup(step)

        def run(line):
            app.stdin.write(line + "\n")
            app.stdin.flush()
            if line == "crash":
                app.wait(20)
            return app.stdout.readline().strip()
        for line in lines:
            self.assertEqual(run(line), "done", line)
        return run

    def when_opened(self, then=lambda: None):
        """Call `then` right after a database is opened. A reader that waits for a lock at all now waits for twenty
        seconds, so that a busy computer can't hide whether it does."""
        connect = sqlite3.connect

        def connecting(*args, timeout=5, **options):
            c = connect(*args, timeout=timeout and 20, **options)
            then()
            return c
        return patch.object(sqlite3, "connect", connecting)

    def files(self):
        return sorted(path.name for path in self.root.iterdir())

    def replies(self, path=None):
        with feeds.db(path or self.path) as c:
            return [body for body, in c.execute("SELECT body FROM replies ORDER BY rowid")]

    def error(self):
        """The SQLite error code that reading fails with."""
        with self.assertRaises(sqlite3.OperationalError) as failed:
            self.replies()
        return failed.exception.sqlite_errorcode & 0xFF


class ClosedApp(AppCase):
    def crashed_app(self):
        """An app that crashed with its last reply still in the -wal."""
        self.start_app("PRAGMA journal_mode=wal", "CREATE TABLE replies(body)", "PRAGMA wal_checkpoint(truncate)",
                       "INSERT INTO replies VALUES ('Done')")("crash")

    def test_no_file_is_added_or_changed(self):
        self.app().close()
        before = snapshot(self.root)
        self.assertEqual(list(before), ["app.db"], "the app removes its other two files when it quits")
        self.assertEqual(self.replies(), ["Done"])
        self.assertEqual(snapshot(self.root), before)

    def test_last_reply_before_a_crash_is_read_from_the_wal(self):
        self.crashed_app()
        before = snapshot(self.root)
        self.assertEqual(sorted(before), ["app.db", "app.db-shm", "app.db-wal"])
        self.assertEqual(self.replies(), ["Done"])
        self.assertEqual(snapshot(self.root), before)

    def test_wal_with_only_a_header_does_not_block(self):
        # With a read-only -shm, SQLite would retry this one for ten seconds and then give up.
        self.crashed_app()
        os.truncate(self.root / "app.db-wal", 32)
        before = snapshot(self.root)
        self.assertEqual(self.replies(), [])
        self.assertEqual(snapshot(self.root), before)

    def test_wal_without_shm_is_left_until_the_app_is_back(self):
        # Reading it would mean creating a -shm.
        self.crashed_app()
        (self.root / "app.db-shm").unlink()
        before = snapshot(self.root)
        self.assertEqual(self.error(), sqlite3.SQLITE_CANTOPEN)
        self.assertEqual(snapshot(self.root), before)
        self.start_app("SELECT * FROM replies")
        self.assertEqual(self.replies(), ["Done"])

    def test_empty_wal_is_read_with_or_without_shm(self):
        # The first is what reading with mode=ro alone has left behind until now.
        self.crashed_app()
        os.truncate(self.root / "app.db-wal", 0)
        for files in (["app.db", "app.db-shm", "app.db-wal"], ["app.db", "app.db-wal"]):
            before = snapshot(self.root)
            self.assertEqual(sorted(before), files)
            self.assertEqual(self.replies(), [])
            self.assertEqual(snapshot(self.root), before)
            (self.root / "app.db-shm").unlink(missing_ok=True)

    def test_database_dated_in_the_future_does_not_block(self):
        self.app().close()
        ahead = time.time() + 3600
        os.utime(self.path, (ahead, ahead))
        with patch("time.sleep") as wait:
            self.assertEqual(self.replies(), ["Done"])
        self.assertLess(max((call.args[0] for call in wait.call_args_list), default=0), 1)

    def test_files_beside_an_empty_database_are_kept(self):
        # SQLite takes them for leftovers and deletes them. Except on Windows, one byte counts as empty too.
        for content in (b"", b"S"):
            for beside in (("-journal", "-shm", "-wal"), ("-journal",)):
                with self.subTest(content=content, beside=beside):
                    for path in self.root.iterdir():
                        path.unlink()
                    self.path.write_bytes(content)
                    for suffix in beside:
                        (self.root / ("app.db" + suffix)).write_bytes(b"leftover" * 500)
                    before = snapshot(self.root)
                    with self.assertRaises(sqlite3.DatabaseError):
                        self.replies()
                    self.assertEqual(snapshot(self.root), before)

    def test_missing_database_is_not_created(self):
        self.assertEqual(self.error(), sqlite3.SQLITE_CANTOPEN)
        self.assertEqual(self.files(), [])


class RunningApp(AppCase):
    def test_new_replies_are_read_and_no_file_changes(self):
        run = self.start_app("PRAGMA journal_mode=wal", "CREATE TABLE replies(body)",
                             "INSERT INTO replies VALUES ('Done')")
        for replies in (["Done"], ["Done", "Once more"]):
            before = snapshot(self.root)
            self.assertEqual(self.replies(), replies)
            self.assertEqual(snapshot(self.root), before)
            run("INSERT INTO replies VALUES ('Once more')")

    def test_app_that_writes_and_empties_its_wal_meanwhile(self):
        # Nothing is waiting in the -wal, neither before nor after. Only the time of the database shows the change, and
        # on Windows that is not certain while the app has it open. So this takes SQLite's locks.
        run = self.start_app("PRAGMA journal_mode=wal", "CREATE TABLE replies(body)", MANY,
                             "PRAGMA wal_checkpoint(truncate)")
        with feeds.db(self.path) as c:
            rows = c.execute("SELECT substr(body,1,3) FROM replies")
            found = {rows.fetchone()}
            run("UPDATE replies SET body=replace(body,'old','new')")
            run("PRAGMA wal_checkpoint(truncate)")
            found.update(rows)
        self.assertEqual(found, {("old",)})

    @unittest.skipIf(sys.platform == "win32", "SQLite doesn't follow links there")
    def test_wal_is_found_through_a_link(self):
        self.app()
        link = self.root / "elsewhere" / "link.db"
        link.parent.mkdir()
        link.symlink_to(self.path)
        self.assertEqual(self.replies(link), ["Done"])

    def test_quitting_app_is_not_waited_for(self):
        # It holds its database until its files are gone. A reader that waited would come right after that, and
        # SQLite would create new ones.
        app, over = self.app(), threading.Event()
        app.execute("PRAGMA locking_mode=exclusive")
        app.execute("INSERT INTO replies VALUES ('Good night')")
        # It has quit once the read is over, or after a second if the read waits for that.
        quitting = threading.Thread(target=lambda: (over.wait(1), app.close()))
        with self.when_opened(quitting.start):
            self.error()
        over.set()
        quitting.join()
        self.assertEqual(self.files(), ["app.db"])
        self.assertEqual(self.replies(), ["Done", "Good night"])

    def test_app_that_quits_just_after_the_look_at_its_files(self):
        app = self.app()
        with self.when_opened(app.close):
            self.error()
        self.assertEqual(self.files(), ["app.db"])
        self.assertEqual(self.replies(), ["Done"])

    def test_the_same_with_nothing_waiting_in_the_wal(self):
        app = self.app()
        app.execute("PRAGMA wal_checkpoint(truncate)").fetchall()
        with self.when_opened(app.close):
            self.error()
        self.assertEqual(self.files(), ["app.db"])


class StartingApp(AppCase):
    """The app starts while its closed database is being read. No lock keeps it from writing."""

    def read_while(self, starting, error=None):
        self.app().close()
        # Last used long ago. The clock for file times can be too coarse to tell two quick changes apart.
        os.utime(self.path, (1000, 1000))
        with feeds.db(self.path) as c:
            found = c.execute("SELECT body FROM replies").fetchall()
            app = sqlite3.connect(self.path, isolation_level=None)
            self.addCleanup(app.close)
            starting(app)
            if error:
                raise error
        return found

    def check_discarded(self, starting, error=None, replies=("Done", "Back again")):
        with self.assertRaises(sqlite3.OperationalError) as failed:
            self.read_while(starting, error)
        self.assertEqual(failed.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
        self.assertEqual(self.replies(), list(replies), "the next scan finds everything")

    def test_what_was_read_is_discarded_if_the_app_wrote(self):
        self.check_discarded(lambda app: app.execute("INSERT INTO replies VALUES ('Back again')"))

    def test_also_if_it_has_quit_again(self):
        def visit(app):
            app.execute("INSERT INTO replies VALUES ('Back again')")
            app.close()
        self.check_discarded(visit)

    def test_also_if_only_its_files_show_that_it_is_open(self):
        # It may have written and emptied its -wal. On Windows nothing else is certain to show that yet.
        self.check_discarded(lambda app: app.execute("SELECT * FROM replies").fetchall(), replies=["Done"])

    def test_also_right_after_an_earlier_change(self):
        # On Windows the time of a file advances in steps of 16 ms. A second change in the same step doesn't show.
        step = 15_625_000

        def visit(reply):
            app = sqlite3.connect(self.path, isolation_level=None)
            app.execute("PRAGMA synchronous=off")
            app.execute("UPDATE replies SET body=?", (reply,))
            app.close()
            if sys.platform != "win32":
                os.utime(self.path, ns=(self.path.stat().st_mtime_ns // step * step,) * 2)
        self.app().close()
        for number in range(10):
            visit(f"Before {number}")
            with self.assertRaises(sqlite3.OperationalError) as failed, feeds.db(self.path) as c:
                c.execute("SELECT body FROM replies").fetchall()
                visit(f"After {number}")
            self.assertEqual(failed.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)

    def test_the_database_itself_is_looked_at_last(self):
        # The app may quit between two of these looks. Its files show that it is open until just before then, and on
        # Windows the time of its database is only certain from then on.
        from app_database import _state
        with patch.object(os, "stat", wraps=os.stat) as looked:
            _state(self.path)
        self.assertEqual([Path(call.args[0]).name for call in looked.call_args_list],
                         ["app.db-wal", "app.db-shm", "app.db"])

    def test_half_changed_database_is_not_reported_as_damaged(self):
        damaged = sqlite3.DatabaseError("database disk image is malformed")
        self.check_discarded(lambda app: app.execute("INSERT INTO replies VALUES ('Back again')"), damaged)

    def test_app_that_wrote_nothing_and_quit_is_no_reason(self):
        def visit(app):
            app.execute("SELECT * FROM replies").fetchall()
            app.close()
        self.assertEqual(self.read_while(visit), [("Done",)])

    def test_other_errors_are_passed_on(self):
        damaged = sqlite3.DatabaseError("file is not a database")
        with self.assertRaises(sqlite3.DatabaseError) as failed:
            self.read_while(lambda app: app.close(), damaged)
        self.assertIs(failed.exception, damaged)


class WithoutWal(AppCase):
    """An app that keeps a rollback journal is read under SQLite's locks, as before."""

    def test_no_file_is_added_or_changed(self):
        self.app("delete").close()
        before = snapshot(self.root)
        self.assertEqual(self.replies(), ["Done"])
        self.assertEqual(snapshot(self.root), before)

    def test_app_that_is_writing_is_waited_for(self):
        app = self.app("delete")
        app.execute("BEGIN EXCLUSIVE")
        app.execute("INSERT INTO replies VALUES ('Once more')")
        writing = threading.Timer(.1, app.execute, ("COMMIT",))
        writing.start()
        with self.when_opened():
            self.assertEqual(self.replies(), ["Done", "Once more"])
        writing.join()

    def test_but_not_for_long(self):
        self.app("delete").execute("BEGIN EXCLUSIVE")
        self.assertEqual(self.error(), sqlite3.SQLITE_BUSY)

    def test_half_written_database_is_left_to_the_app(self):
        # Undoing that is up to the app. A connection that may write would do it.
        self.start_app("PRAGMA journal_mode=delete", "CREATE TABLE replies(body)", "PRAGMA cache_size=1", "BEGIN",
                       MANY)("crash")
        before = snapshot(self.root)
        self.assertEqual(sorted(before), ["app.db", "app.db-journal"])
        self.assertEqual(self.error(), sqlite3.SQLITE_READONLY)
        self.assertEqual(snapshot(self.root), before)

    def test_second_reader_does_not_drop_the_lock_of_the_first(self):
        # Closing a file by hand would: POSIX drops every lock the process has on it.
        self.app("delete").execute("INSERT INTO replies VALUES ('Once more')")
        with feeds.db(self.path) as c:
            rows = c.execute("SELECT body FROM replies")
            self.assertEqual(self.replies(), ["Done", "Once more"])
            run = self.start_app()
            self.assertEqual(run("INSERT INTO replies VALUES ('Too soon')"), "database is locked")
            self.assertEqual(len(rows.fetchall()), 2)
        self.assertEqual(run("INSERT INTO replies VALUES ('Now')"), "done")


class EverySource(unittest.TestCase):
    # The tables that are read, by the name each database gets here.
    TABLES = {
        "state_5.sqlite": """
            CREATE TABLE threads(id,name,title,archived,source,rollout_path);
            CREATE TABLE thread_read_receipts(thread_id,first_unread_turn,last_published_turn);""",
        "thread_history_1.sqlite": """
            CREATE TABLE thread_turns(thread_id,turn_id,final_agent_item_id,completed_at,started_at,status,
                rollout_ordinal,rollout_byte_offset);
            CREATE TABLE thread_items(thread_id,turn_id,item_id,item_json);""",
        "antigravity.db": """
            CREATE TABLE conversation_summaries(conversation_id,title,last_modified_time,last_user_input_step_index,
                step_count,last_user_input_time,status,not_fully_idle,killed,nesting_depth);
            CREATE TABLE conversations_fts(conversation_id,chunk_index,agent_step_byte_offsets,agent_body);""",
        "zcode.db": """
            CREATE TABLE session(id,title,parent_id,time_deleted,time_archived,task_type,time_updated);
            CREATE TABLE message(id,session_id,time_updated,sequence,data);
            CREATE TABLE part(message_id,session_id,sequence,data);""",
        "tasks.db": """
            CREATE TABLE tasks(task_id,unread_at,last_unread_at,cli_updated_at,task_status,deleted,archived);""",
        "kimi.db": """
            CREATE TABLE conversations(conversation_id,conversation_key,title,kernel_records_path,kernel_type,origin,
                updated_at_ms);""",
        "hermes.db": """
            CREATE TABLE sessions(id,title,source,hidden,archived,parent_session_id,last_read_at);
            CREATE TABLE messages(id,session_id,role,content,timestamp,finish_reason,active,tool_calls);""",
    }
    PATHS = [(feeds, "CODEX", "."), (receipts, "CODEX", "."), (questions, "CODEX", "."),
             (feeds, "AG", "antigravity.db"), (desktop_feeds, "Z_DB", "zcode.db"), (receipts, "TASKS", "tasks.db"),
             (desktop_feeds, "K_DB", "kimi.db"), (receipts, "K_DB", "kimi.db"), (receipts, "KIMI_AGENT", "."),
             (desktop_feeds, "HERMES_DB", "hermes.db"), (receipts, "HERMES_DB", "hermes.db")]

    def sources(self):
        """Everything that looks into another app's database."""
        store = feeds.Store(":memory:")
        self.addCleanup(store.c.close)
        unread, saved = {"demo": [("key", 1)]}, receipts.Receipts()

        def title(app):
            return desktop_feeds.sidebar_title(feeds.Note(app, "key", "demo", "", "", 0))
        return {
            "GPT replies": lambda: list(feeds.gpt(0)),
            "GPT receipts": lambda: list(receipts.codex(unread)),
            "GPT questions": lambda: questions.Questions()._poll(store, False),
            "Antigravity replies": lambda: list(feeds.antigravity(0)),
            "ZCode replies": lambda: list(desktop_feeds.zcode(0)),
            "ZCode receipts": lambda: list(saved.zcode(unread)),
            "ZCode title": lambda: title(3),
            "Kimi replies": lambda: list(desktop_feeds.Kimi().scan(0)),
            "Kimi receipts": lambda: list(saved.kimi(unread)),
            "Kimi title": lambda: title(4),
            "Hermes replies": lambda: list(desktop_feeds.hermes(0)),
            "Hermes receipts": lambda: list(receipts.hermes(unread)),
        }

    def closed_apps(self):
        """All apps with their databases, each in WAL mode and closed, in a folder of its own."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for name, tables in self.TABLES.items():
            with closing(sqlite3.connect(root / name)) as c:
                c.executescript("PRAGMA journal_mode=wal;" + tables)
        (root / "conversation-unread.json").write_text("[]")
        (root / "conversation-statuses.json").write_text("{}")
        for module, name, path in self.PATHS:
            place = patch.object(module, name, root / path)
            place.start()
            self.addCleanup(place.stop)
        return root

    def test_none_leaves_a_file_beside_a_closed_app(self):
        for name, read in self.sources().items():
            with self.subTest(name):
                root = self.closed_apps()
                before = snapshot(root)
                with patch.object(sqlite3, "connect", wraps=sqlite3.connect) as opened:
                    read()
                opened.assert_called()
                self.assertEqual(snapshot(root), before)


if __name__ == "__main__":
    unittest.main()
