"""Read the desktop clients' local view receipts. Never write to client data."""
from collections import defaultdict
import json
import re
import sqlite3
import time

from feeds import AG, CODEX, DESKTOP, HOME, UUID, db
from desktop_feeds import HERMES_DB, K_DB, KIMI, hermes_profiles, hermes_session_db
import grok
from system import claude_foreground
from written import Written

TASKS = HOME / ".zcode/v2/tasks-index.sqlite"
KIMI_AGENT = KIMI / "kimi-agent"
VIEW_TIME = re.compile(r"\blast_user_view_time\s*:\s*\{([^{}]*)\}")
SECONDS = re.compile(r"\bseconds\s*:\s*(\d+)\b")
NANOS = re.compile(r"\bnanos\s*:\s*(\d+)\b")


def codex(groups):
    # Order by actual turns, not timestamps, which have only second resolution.
    with db(CODEX / "state_5.sqlite") as state, db(CODEX / "thread_history_1.sqlite") as history:
        for target, notes in groups.items():
            row = state.execute("""SELECT first_unread_turn,last_published_turn
                FROM thread_read_receipts WHERE thread_id=?""", (target,)).fetchone()
            if not row or not row[1]:
                continue
            first, last = row
            turns = dict(history.execute("""SELECT turn_id,rollout_ordinal
                FROM thread_turns WHERE thread_id=?""", (target,)))
            if last not in turns or (first is not None and first not in turns):
                continue
            for key, _ in notes:
                ordinal = turns.get(key.removeprefix("g:"))
                if ordinal is not None and ordinal <= turns[last] and (first is None or ordinal < turns[first]):
                    yield key


def antigravity(groups):
    for target, notes in groups.items():
        if not re.fullmatch(UUID, target):
            continue
        try:
            text = (AG.parent / "annotations" / (target + ".pbtxt")).read_text("utf8")
        except OSError:
            continue
        # Exclude quoted titles. A timestamp inside user text isn't a receipt.
        match = VIEW_TIME.search(re.sub(r'"(?:\\.|[^"\\])*"', '', text))
        if not match:
            continue
        seconds = SECONDS.search(match[1])
        nanos = NANOS.search(match[1])
        if seconds and (not nanos or int(nanos[1]) < 10**9):
            viewed = int(seconds[1]) + (int(nanos[1]) / 1e9 if nanos else 0)
            if viewed <= time.time() + 1:
                yield from (key for key, at in notes if at <= viewed)


def unique_claude_session(title, target):
    # Include sessions without inbox messages. A duplicate caption is ambiguous.
    found = False
    for path in DESKTOP.glob("*/*/local_*.json"):
        try:
            record = json.loads(path.read_bytes())
        except (OSError, ValueError):
            return False
        if not isinstance(record, dict):
            return False
        if record.get("title") == title:
            if found or path.stem != target or record.get("sessionId") != target:
                return False
            found = True
    return found


def claude(groups, written):
    active = claude_foreground()
    for target, notes in groups.items():
        if not re.fullmatch("local_" + UUID, target):
            # No desktop record. A terminal session is filed under the name of its transcript.
            viewed = written.last(target)
            yield from (key for key, at in notes if at <= viewed)
            continue
        for path in DESKTOP.glob("*/*/" + target + ".json"):
            try:
                record = json.loads(path.read_bytes())
            except (OSError, ValueError):
                continue
            if not isinstance(record, dict) or record.get("sessionId") != target:
                continue
            viewed = written.last(record.get("cliSessionId"))
            focused = record.get("lastFocusedAt")
            if type(focused) is int and 0 < focused <= (time.time()+1)*1000:
                viewed = max(viewed, focused/1000)
                # Staying in the same chat doesn't refresh lastFocusedAt.
                if (active and active[1].strip() and active[1] == record.get("title")
                        and not record.get("isArchived") and any(at > viewed for _, at in notes)
                        and unique_claude_session(active[1], target) and claude_foreground() == active):
                    viewed = time.time()
            yield from (key for key, at in notes if at <= viewed)


def hermes(groups):
    by_db = defaultdict(dict)
    profiles = hermes_profiles(HERMES_DB)
    for target, notes in groups.items():
        resolved = hermes_session_db(target, HERMES_DB, profiles)
        if resolved:
            by_db[resolved[0]][resolved[1]] = notes
    for path, sessions in by_db.items():
        try:
            with db(path) as c:
                rows = [(sid, c.execute("SELECT last_read_at FROM sessions WHERE id=?", (sid,)).fetchone())
                        for sid in sessions]
        except (sqlite3.Error, OSError):
            continue
        for sid, row in rows:
            if row and isinstance(row[0], (float, int)) and 0 < row[0] <= time.time()+1:
                yield from (key for key, at in sessions[sid] if at <= row[0])


class Receipts:
    def __init__(self):
        self.badges = {3: set(), 4: set()}
        self.written = Written()

    def claude(self, groups):
        return claude(groups, self.written)

    def zcode(self, groups):
        with db(TASKS) as index:
            for target, notes in groups.items():
                row = index.execute("""SELECT unread_at,last_unread_at,cli_updated_at,task_status
                    FROM tasks WHERE task_id=? AND deleted=0 AND archived=0""", (target,)).fetchone()
                if not row:
                    continue
                unread, last, updated, status = row
                if unread is not None:
                    self.badges[3].update(key for key, at in notes if updated and at <= updated/1000)
                    continue
                if type(updated) is not int or status != "completed":
                    continue
                for key, at in notes:
                    # A conversation left in view may not get a new badge.
                    # Let the task index settle before trusting that absence.
                    if at <= updated/1000 and (key in self.badges[3] or
                            (type(last) is int and last > 0 and
                             (at <= last/1000 or time.time() >= updated/1000 + 5))):
                        yield key

    def kimi(self, groups):
        path = KIMI_AGENT / "conversation-unread.json"
        saved = path.stat().st_mtime
        unread = json.loads(path.read_bytes())
        if not isinstance(unread, list) or not all(
                isinstance(k, str) and re.fullmatch(UUID, k.split(":")[-1]) for k in unread):
            return
        states = json.loads((KIMI_AGENT / "conversation-statuses.json").read_bytes())
        if not isinstance(states, dict):
            return
        with db(K_DB) as index:
            for target, notes in groups.items():
                row = index.execute("""SELECT conversation_key,updated_at_ms FROM conversations
                    WHERE conversation_id=? AND origin='client'""", (target,)).fetchone()
                if not row or not isinstance(row[0], str) or not row[0].endswith(":"+target) or not row[1]:
                    continue
                name, updated = row
                if any(k in (target, name) or k.endswith(":"+target) for k in unread):
                    self.badges[4].update(key for key, at in notes if at <= updated/1000)
                    continue
                if states.get(name) != "completed":
                    continue
                for key, at in notes:
                    if at <= updated/1000 and (key in self.badges[4] or at <= saved):
                        yield key

    def sync(self, store, app):
        groups = defaultdict(list)
        for key, target, at in store.c.execute(
                "SELECT k,target,at FROM notes WHERE app=? AND unread=1", (app,)):
            groups[target].append((key, at))
        if app in self.badges:
            self.badges[app].intersection_update(k for notes in groups.values() for k, _ in notes)
        if not groups:
            return False
        reader = (codex, antigravity, self.claude, self.zcode, self.kimi, hermes, grok.viewed)[app]
        try:
            keys = list(reader(groups))
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
            # Missing, locked or partially rewritten client metadata must not
            # block reply delivery or acknowledge an unknown conversation.
            return False
        if not keys:
            return False
        with store.c:
            result = store.c.executemany(
                "UPDATE notes SET unread=0 WHERE app=? AND k=? AND unread=1",
                ((app, key) for key in keys))
        return result.rowcount > 0
