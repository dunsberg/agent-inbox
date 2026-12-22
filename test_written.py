"""Synthetic Claude transcripts. No installed clients required."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("APPDATA", tempfile.gettempdir())
import receipts
import written
from feeds import Store


class WrittenAfterwards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 1000
        for change in (patch.object(written, "CLAUDE", self.root/"projects"),
                       patch.object(receipts, "DESKTOP", self.root/"desktop"),
                       patch("receipts.claude_foreground", return_value=None),
                       patch("written.time.time", side_effect=lambda: self.now)):
            change.start()
            self.addCleanup(change.stop)
        self.store = Store(":memory:")
        self.addCleanup(self.store.c.close)
        self.reader = receipts.Receipts()
        # A terminal session. Its replies are filed under the name of its transcript.
        self.session = self.target = str(uuid4())
        self.path = self.root/"projects"/"-demo"/(self.session+".jsonl")
        self.path.parent.mkdir(parents=True)
        self.record("assistant", 1)

    def reply(self, at, target=None):
        with self.store.c:
            self.store.c.execute("INSERT INTO notes VALUES (2,?,?,'Demo','',?,1)",
                                 (f"c:{target}:{at}", target or self.target, at))

    def record(self, kind, at, **entry):
        when = datetime.fromtimestamp(at, timezone.utc).isoformat()
        with self.path.open("a", encoding="utf8") as file:
            file.write(json.dumps({"type": kind, "timestamp": when, **entry})+"\n")

    def typed(self, at, by="human", **entry):
        self.record("user", at, origin={"kind": by}, message={"content": "a line"}, **entry)

    def in_the_desktop_app(self, **record):
        self.target = "local_"+self.session
        path = self.root/"desktop"/"user"/"account"/(self.target+".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"sessionId": self.target, "title": "Demo", **record}))

    def unread(self):
        self.reader.sync(self.store, 2)
        return sorted(note.at for note in self.store.items(2) if note.unread)

    def test_a_line_in_the_terminal_reads_what_came_before_it(self):
        other = str(uuid4())
        self.reply(10)
        self.reply(30)
        self.reply(5, other)
        self.assertEqual(self.unread(), [5, 10, 30])
        self.typed(20)
        self.assertEqual(self.unread(), [5, 30])

    def test_a_line_in_the_desktop_app_counts_without_a_new_focus_time(self):
        # The app doesn't record a new focus time while the user stays in the conversation.
        self.in_the_desktop_app(cliSessionId=self.session, lastFocusedAt=1000)
        self.reply(10)
        self.reply(30)
        self.assertEqual(self.unread(), [10, 30])
        self.typed(20)
        self.assertEqual(self.unread(), [30])
        self.in_the_desktop_app(cliSessionId=self.session)
        self.typed(40)
        self.assertEqual(self.unread(), [])

    def test_a_damaged_record_does_not_lead_to_other_transcripts(self):
        self.typed(20)
        self.in_the_desktop_app()
        self.reply(10)
        for name in ("*", None, 5):
            self.in_the_desktop_app(cliSessionId=name)
            self.assertEqual(self.unread(), [10])

    def test_only_what_the_user_wrote_counts(self):
        self.reply(10)
        self.typed(20, by="task-notification")
        self.typed(20, isSidechain=True)
        self.typed(20, isMeta=True)
        self.record("user", 20, message={"content": "an older version doesn't say who wrote this"})
        self.record("user", 20, origin="human", message={"content": "damaged"})
        self.assertEqual(self.unread(), [10])

    def test_a_line_that_waited_for_the_reply_does_not_read_it(self):
        self.reply(10)
        self.reply(30)
        self.record("queue-operation", 20, operation="enqueue")
        self.record("queue-operation", 31, operation="dequeue")
        self.typed(31)
        self.assertEqual(self.unread(), [30], "typed at 20, before the reply came")
        self.typed(40)
        self.assertEqual(self.unread(), [])

    def through(self, *steps):
        """What went through the queue: each step and its time."""
        for what, at in steps:
            if what == "reply":
                self.reply(at)
            elif what in ("line", "notice"):
                self.typed(at, "human" if what == "line" else "task-notification")
            else:
                self.record("queue-operation", at, operation=what)

    def test_a_line_that_says_when_it_was_sent_counts_from_then(self):
        # Claude Code can hold a line back and put it into the queue only when the reply is there.
        for n, (sent, queue, left) in enumerate(((20, ("enqueue", "dequeue"), [30]), (40, ("enqueue", "dequeue"), []), (39, ("dequeue",), []),
                                                 (39, ("enqueue", "enqueue", "dequeue"), []), (20, (), [30]))):
            with self.subTest(sent=sent, queue=queue):
                self.reply(30+100*n)
                for what in queue:
                    self.record("queue-operation", 40+100*n, operation=what)
                self.typed(40+100*n, sentAtMs=(sent+100*n)*1000)
                self.assertEqual(self.unread(), [at+100*n for at in left])
                self.store.read(2)

    def test_a_line_with_no_sensible_time_of_sending_counts_as_before(self):
        for n, sent in enumerate(("soon", True, -5, None, 0)):
            with self.subTest(sent):
                self.through(*((what, at+100*n) for what, at in (("reply", 10), ("enqueue", 20), ("reply", 30), ("dequeue", 40))))
                self.typed(40+100*n, sentAtMs=sent)
                self.assertEqual(self.unread(), [30+100*n])
                self.store.read(2)

    def test_what_the_app_writes_by_itself_does_not_count(self):
        # After the computer slept, the desktop app goes on under the name of the user.
        self.reply(10)
        self.typed(20, turnOrigin="auto_continuation")
        self.assertEqual(self.unread(), [10])
        self.typed(20, turnOrigin="human")
        self.assertEqual(self.unread(), [])

    def test_a_notice_behind_a_waiting_line_does_not_make_the_line_later(self):
        self.typed(1, uuid="made-up")
        self.through(("enqueue", 20), ("reply", 30), ("enqueue", 35), ("dequeue", 40))
        self.typed(1, uuid="made-up")  # A copy of an old line takes nobody's place.
        self.through(("line", 40), ("dequeue", 41), ("notice", 41))
        self.assertEqual(self.unread(), [30])

    def test_lines_let_out_together_count_from_when_they_were_typed(self):
        self.through(("reply", 10), ("enqueue", 20), ("reply", 24), ("enqueue", 26), ("reply", 30),
                     ("dequeue", 40), ("dequeue", 40), ("notice", 40), ("line", 40))
        self.assertEqual(self.unread(), [30])

    def test_a_line_let_out_at_once_with_a_notice_counts(self):
        self.through(("reply", 30), ("enqueue", 40), ("enqueue", 40), ("dequeue", 40), ("dequeue", 40), ("notice", 40), ("line", 40))
        self.assertEqual(self.unread(), [])

    def test_a_line_from_before_the_part_that_is_read_does_not_count(self):
        self.through(("reply", 30), ("dequeue", 40), ("line", 40))
        self.assertEqual(self.unread(), [30])

    def test_what_left_the_queue_does_not_hold_back_the_next_line(self):
        for n, left in enumerate(("remove", "popAll", "popOne")):
            with self.subTest(left):
                self.through(*((what, at+100*n) for what, at in (
                    ("enqueue", 10), (left, 12), ("reply", 15), ("enqueue", 20), ("reply", 30), ("dequeue", 40), ("line", 40))))
                self.assertEqual(self.unread(), [30+100*n])
                self.store.read(2)

    def test_the_earliest_line_still_waits_after_one_of_them_left(self):
        for n, left in enumerate(("remove", "popAll", "popOne")):
            with self.subTest(left):
                self.through(*((what, at+100*n) for what, at in (
                    ("reply", 5), ("enqueue", 10), ("reply", 15), ("enqueue", 20), (left, 21), ("reply", 30), ("dequeue", 40), ("line", 40))))
                self.assertEqual(self.unread(), [15+100*n, 30+100*n])
                self.store.read(2)

    def test_a_second_tells_whether_a_line_had_to_wait(self):
        for n, (out, left) in enumerate(((40.8, []), (41.2, [30]))):
            with self.subTest(out):
                self.through(*((what, at+100*n) for what, at in (("enqueue", 10), ("reply", 30), ("enqueue", 40), ("dequeue", out), ("line", out))))
                self.assertEqual(self.unread(), [at+100*n for at in left])
                self.store.read(2)

    def test_what_was_left_in_the_queue_does_not_hold_back_a_line_that_did_not_wait(self):
        # Claude was closed with it, or it was let out and never recorded, as many commands are.
        for n, left in enumerate(((), (("dequeue", 13),))):
            with self.subTest(left):
                self.through(*((what, at+100*n) for what, at in (
                    ("enqueue", 10), *left, ("reply", 15), ("enqueue", 20), ("dequeue", 20), ("line", 20))))
                self.assertEqual(self.unread(), [])
                self.through(*((what, at+100*n) for what, at in (("reply", 24), ("enqueue", 26), ("reply", 30), ("dequeue", 40), ("line", 40))))
                self.assertEqual(self.unread(), [30+100*n])
                self.store.read(2)

    def test_a_line_counts_from_when_it_was_recorded_if_the_queue_says_later(self):
        # The clock was set back in between.
        self.through(("reply", 30), ("enqueue", 400), ("dequeue", 40), ("line", 40), ("reply", 50))
        self.assertEqual(self.unread(), [50])

    def test_a_copy_of_a_line_that_waited_does_not_count(self):
        # Claude Code can copy old lines to the end, with their time but without the queue.
        self.through(("enqueue", 20), ("reply", 30), ("dequeue", 40))
        for _ in range(2):
            self.typed(40, uuid="made-up")
            self.assertEqual(self.unread(), [30])

    def test_what_others_wrote_under_the_name_of_the_user_does_not_count(self):
        self.reply(10)
        for words in '<cross-session-message from="other">a line</cross-session-message>', '\n<scheduled-task name="demo">a line</scheduled-task>':
            self.record("user", 20, origin={"kind": "human"}, message={"content": words})
            self.record("user", 20, origin={"kind": "human"}, message={"content": [{"type": "text", "text": words}]})
            self.record("attachment", 20, attachment={"type": "queued_command", "prompt": words, "origin": {"kind": "human"}})
        self.assertEqual(self.unread(), [10])
        self.record("user", 20, origin={"kind": "human"}, message={"content": [{"type": "image"}, {"type": "text", "text": "a <scheduled-task>?"}]})
        self.assertEqual(self.unread(), [])

    def test_a_line_of_another_shape_is_passed_over(self):
        self.reply(10)
        for message in "a line", {"content": ["a line"]}, {"content": [{"type": "text"}]}:
            self.record("user", 20, origin={"kind": "human"}, message=message)
        self.assertEqual(self.unread(), [10])

    def test_a_line_taken_up_before_the_reply_counts_from_when_it_was_typed(self):
        self.reply(10)
        self.reply(21)
        self.reply(30)
        self.record("queue-operation", 20, operation="enqueue")
        self.typed(22)
        self.record("queue-operation", 25, operation="remove")
        self.record("attachment", 20, attachment={"type": "queued_command", "origin": {"kind": "human"}})
        self.assertEqual(self.unread(), [30], "the latest line counts, not the last one in the file")
        self.record("attachment", 40, attachment={"type": "queued_command", "origin": {"kind": "human"}})
        self.assertEqual(self.unread(), [])

    def test_a_half_written_line_counts_once_it_is_whole(self):
        self.reply(10)
        self.typed(20)
        whole = self.path.read_bytes()
        self.path.write_bytes(whole[:-9])
        self.assertEqual(self.unread(), [10])
        self.path.write_bytes(whole)
        self.assertEqual(self.unread(), [])

    def test_a_transcript_is_read_on_and_only_when_it_has_grown(self):
        self.reply(10)
        self.assertEqual(self.unread(), [10])
        with patch.object(Path, "open", side_effect=AssertionError("Nothing new to read")):
            self.assertEqual(self.unread(), [10])
            self.now += written.AGAIN
            self.assertEqual(self.unread(), [10])
        self.typed(20)
        self.assertEqual(self.unread(), [])

    def test_a_transcript_that_was_replaced_by_a_shorter_one_is_read_again(self):
        self.reply(10)
        self.typed(5)
        self.typed(6)
        self.assertEqual(self.unread(), [10])
        self.path.write_bytes(b"")
        self.typed(20)
        self.assertEqual(self.unread(), [])

    def test_a_conversation_is_followed_to_another_folder(self):
        self.reply(10)
        self.typed(5)
        self.assertEqual(self.unread(), [10])
        folder = self.root/"projects"/"-demo-worktree"
        folder.mkdir()
        self.path = self.path.rename(folder/self.path.name)
        self.typed(20)
        self.assertEqual(self.unread(), [10])
        self.now += written.AGAIN
        self.assertEqual(self.unread(), [])

    def test_only_the_end_of_a_long_transcript_is_searched(self):
        self.reply(10)
        self.typed(20)
        for at in range(21, 40):
            self.record("assistant", at)
        with patch.object(written, "TAIL", 500):
            self.assertEqual(self.unread(), [10])
        self.typed(50)
        self.assertEqual(self.unread(), [])

    def test_a_line_from_the_future_does_not_count(self):
        self.reply(10)
        self.reply(30)
        self.typed(20)
        self.typed(self.now+100)
        self.assertEqual(self.unread(), [30])

    def test_nothing_is_kept_from_before_the_clock_was_set_back(self):
        self.typed(900)
        self.reply(950)
        self.assertEqual(self.unread(), [950])
        self.now = 500
        self.reply(510)
        self.assertEqual(self.unread(), [510, 950])


if __name__ == "__main__":
    unittest.main()
