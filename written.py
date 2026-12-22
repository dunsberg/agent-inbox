"""When the user last wrote in a Claude conversation, according to its transcript.

What it had said by then, they have seen. Never write to client data.
"""
import json
import re
import time

from feeds import CLAUDE, UUID, stamp

# How much of a transcript's end is searched at first. The reader of replies takes as much.
TAIL = 524288
# After this many seconds, a transcript is looked for again. With a worktree it moves to another folder.
AGAIN = 60
# Versions before 2.1.334 don't say when a line was sent, and the queue has to tell. What it lets out
# within this many seconds is taken not to have waited in it.
AT_ONCE = 1
# Versions 2.1.2xx also put the user's name on another conversation's messages and on what a scheduled
# task begins with, and don't say so.
OTHERS = "<cross-session-message", "<scheduled-task"


def from_others(said):
    """Whether a line with the user's name on it isn't theirs: it says so, or begins like one of others."""
    if said.get("turnOrigin") not in (None, "human"):
        return True
    content = said["prompt"] if "prompt" in said else (said.get("message") or {}).get("content")
    if isinstance(content, list):
        content = next((part["text"] for part in content if part.get("type") == "text"), None)
    return isinstance(content, str) and content.lstrip().startswith(OTHERS)


def writer(entry):
    """Who wrote a line on the user's side, or None if the transcript doesn't say.

    Notices and other agents' messages are on that side too, under other names. A line the user writes
    while Claude is at work is kept as an attachment if Claude takes it up before it has finished.
    """
    if not isinstance(entry, dict) or entry.get("isSidechain") or entry.get("isMeta"):
        return None
    said = entry.get("attachment") if entry.get("type") == "attachment" else entry
    if not isinstance(said, dict) or said.get("type") not in ("user", "queued_command"):
        return None
    origin = said.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    return None if kind == "human" and from_others(said) else kind


class Transcript:
    """One transcript, read on from where the last look ended."""

    def __init__(self, path):
        self.path, self.place = path, None
        # What is typed while Claude is at work waits in a queue. When those were put into it that are
        # still there, and those that were let out and are not recorded yet.
        self.waiting, self.let_out = [], []
        # The lines that were taken in. Claude can copy them to the end later, without the queue.
        self.taken = set()
        self.last = 0

    def wrote(self, now):
        try:
            size = self.path.stat().st_size
            if self.place is None or self.place > size:
                self.place, self.waiting, self.let_out = max(0, size-TAIL), [], []
            if self.place < size:
                self.read(now)
        except OSError:
            pass  # Gone. What it said before still holds.
        if self.last > now+1:
            self.last = 0  # The clock was set back. Kept, that time would acknowledge replies yet to come.
        return self.last

    def read(self, now):
        with self.path.open("rb") as file:
            file.seek(self.place)
            for line in file:
                if not line.endswith(b"\n"):
                    break  # Still being written.
                self.place += len(line)
                if b'"queue-operation"' not in line and b'"origin"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                    self.take(entry, stamp(entry["timestamp"]), now)
                except (ValueError, AttributeError, KeyError, TypeError):
                    continue

    def queue(self, operation, at):
        """Which one is let out isn't said. It is taken to be the first, and in doubt an older one: taken for
        later than it was, a line would mark a reply as read that came after it.
        """
        if operation == "enqueue":
            self.waiting = [*self.waiting, at]
        elif operation == "dequeue":
            if self.waiting and at-self.waiting[-1] < AT_ONCE:
                # It did not have to wait, so nothing else is taken to. Much leaves the queue unrecorded.
                self.waiting, self.let_out = self.waiting[-1:], []
            # One that isn't known came with the one before it, or before the part that is read.
            first, *self.waiting = self.waiting or self.let_out[-1:] or [0]
            self.let_out = [*self.let_out, first]
        elif operation in ("remove", "popAll", "popOne"):
            # Claude took one up at once, or the user took it back. The earliest is taken to wait still.
            self.waiting = self.waiting[:-1]

    def take(self, entry, at, now):
        if entry.get("type") == "queue-operation":
            self.queue(entry.get("operation"), at)
            return
        name = entry.get("uuid")
        if name in self.taken:
            return
        if name:
            self.taken.add(name)
        # A line that waited for the reply is recorded after it, with that time. It was sent before.
        sent, says = at, entry.get("sentAtMs")
        if entry.get("origin") and self.let_out:
            sent, *self.let_out = self.let_out
        at = min(at, says/1000 if type(says) is int and says > 0 else sent)
        if writer(entry) == "human" and at <= now+1:
            self.last = max(self.last, at)


class Written:
    """When the user last wrote in each conversation."""

    def __init__(self):
        self.transcripts = {}

    def last(self, session):
        """A time in seconds, or 0 if the end of the transcript doesn't say."""
        if not isinstance(session, str) or not re.fullmatch(UUID, session):
            return 0
        now = time.time()
        asked, known = self.transcripts.get(session, (None, {}))
        if asked is None or not 0 <= now-asked < AGAIN:
            known = {path: known.get(path) or Transcript(path) for path in CLAUDE.glob("*/"+session+".jsonl")}
            self.transcripts[session] = now, known
        return max((transcript.wrote(now) for transcript in known.values()), default=0)
