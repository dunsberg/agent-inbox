"""Local reply events from ZCode desktop, Hermes and Kimi desktop's agent sessions."""
from collections import Counter
import json
import logging
from pathlib import Path
import re
import sqlite3

from feeds import db, clean, Note, ShardState, UUID
import system

Z_DB = Path.home() / ".zcode/cli/db/db.sqlite"
KIMI = system.client_data() / "kimi-desktop"
DAIMON = KIMI / "daimon-share/daimon"
K_DB = DAIMON / "agents/main/sessions/hosted-logical/conversations.sqlite"
K_ROOT = DAIMON / "runtime/kimi-code/home/sessions"


HERMES_DB = system.hermes_data() / "state.db"
HERMES_ID = r"[A-Za-z0-9_][A-Za-z0-9_-]{0,159}"
HERMES_PROFILE = r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
_SQLITE_TRANSIENT = (5, 6)  # SQLITE_BUSY, SQLITE_LOCKED
_DEFAULT_SHARD, _LISTING_SHARD = "", "*"
_warned_shards = set()


def _transient_sqlite_error(err):
    code = getattr(err, "sqlite_errorcode", None)
    return code is not None and (code & 0xFF) in _SQLITE_TRANSIENT


def _warn_hermes_shard(shard, err):
    key = (shard, type(err).__name__)
    if key not in _warned_shards:
        _warned_shards.add(key)
        label = {_DEFAULT_SHARD: "default db", _LISTING_SHARD: "profiles dir"}.get(shard, f"profile {shard}")
        logging.warning("Hermes %s unavailable, will retry from checkpoint: %s", label, type(err).__name__)


def hermes_profiles(base=None, strict=False):
    folder = (base or HERMES_DB).parent / "profiles"
    try:
        entries = sorted(folder.iterdir())
    except FileNotFoundError:
        return {}
    except OSError:
        if strict:
            raise
        return {}
    return {
        p.name: p / "state.db"
        for p in entries
        if re.fullmatch(HERMES_PROFILE, p.name) and (p / "state.db").is_file()
    }


def hermes_in_use(base=None):
    root = base or HERMES_DB
    return root.is_file() or bool(hermes_profiles(root))


def hermes_agent(target):
    agent, sep, sid = (target or "").partition("/")
    if sep and re.fullmatch(HERMES_PROFILE, agent) and re.fullmatch(HERMES_ID, sid):
        return agent
    return None


def hermes_session_db(target, base=None, profiles=None):
    root = base or HERMES_DB
    agent = hermes_agent(target)
    if agent:
        db_path = (hermes_profiles(root) if profiles is None else profiles).get(agent)
        return (db_path, target.partition("/")[2]) if db_path else None
    return (root, target) if re.fullmatch(HERMES_ID, target or "") else None


def _query_hermes_db(path, since, agent=None):
    with db(path) as c:
        rows = c.execute("""
            SELECT m.id,m.session_id,s.title,m.content,m.timestamp
            FROM messages m JOIN sessions s ON s.id=m.session_id
            WHERE m.timestamp>=? AND m.role='assistant' AND m.active=1
            AND m.finish_reason IN ('stop','end_turn') AND m.tool_calls IS NULL
            AND s.source IN ('local','gui') AND s.hidden=0 AND s.archived=0
            AND s.parent_session_id IS NULL ORDER BY m.timestamp DESC,m.id DESC
        """, (since,))
        for mid, sid, title, text, at in rows:
            if not isinstance(sid, str) or not re.fullmatch(HERMES_ID, sid):
                continue
            body = clean(text) if isinstance(text, str) else ""
            if not body:
                continue
            key = f"h:{agent}:{sid}:{mid}" if agent else f"h:{sid}:{mid}"
            target = f"{agent}/{sid}" if agent else sid
            yield Note(5, key, target, clean(title, 96), body, at)


def hermes(since, shards=None):
    track = shards is not None
    shards = shards or {}

    def since_for(*names):
        checkpoints = [shards[n] for n in names if shards.get(n) is not None]
        return min([since, *checkpoints])

    has_default = HERMES_DB.exists()
    if not has_default and not (HERMES_DB.parent / "profiles").exists():
        raise FileNotFoundError(HERMES_DB)

    jobs = []
    if has_default:
        jobs.append((_DEFAULT_SHARD, HERMES_DB, None, since_for(_DEFAULT_SHARD)))
    elif track and _DEFAULT_SHARD in shards:
        yield ShardState(_DEFAULT_SHARD, since_for(_DEFAULT_SHARD))

    try:
        profiles = hermes_profiles(strict=True)
    except OSError as err:
        _warn_hermes_shard(_LISTING_SHARD, err)
        if track:
            yield ShardState(_LISTING_SHARD, since_for(_LISTING_SHARD))
        profiles = None

    if profiles is not None:
        if track and _LISTING_SHARD in shards:
            yield ShardState(_LISTING_SHARD, remove=True)
        for name, db_path in profiles.items():
            jobs.append((name, db_path, name, since_for(name, _LISTING_SHARD)))
        if track:
            for name in shards:
                if name not in (_DEFAULT_SHARD, _LISTING_SHARD) and name not in profiles:
                    yield ShardState(name, since_for(name, _LISTING_SHARD))

    for shard, db_path, agent, begin in jobs:
        try:
            notes = list(_query_hermes_db(db_path, begin, agent))
        except sqlite3.Error as err:
            if _transient_sqlite_error(err):
                raise
            _warn_hermes_shard(shard, err)
            if track:
                yield ShardState(shard, begin)
            continue
        yield from notes
        if track:
            yield ShardState(shard, None)


hermes.sharded = True


def zcode(since):
    cutoff = int(since * 1000)
    with db(Z_DB) as c:
        sessions = c.execute("""
            SELECT id,title FROM session WHERE parent_id IS NULL
            AND time_deleted IS NULL AND time_archived IS NULL
            AND task_type='interactive' AND time_updated>=?""", (cutoff,))
        for sid, title in sessions:
            if not re.fullmatch("sess_" + UUID, sid):
                continue
            messages = c.execute("""
                SELECT id,data FROM message WHERE session_id=? AND time_updated>=?
                ORDER BY sequence DESC""", (sid, cutoff))
            for mid, message in messages:
                d = json.loads(message)
                if d.get("role") != "assistant" or d.get("finish") != "stop" or d.get("error"):
                    continue
                when = d.get("time", {}).get("completed")
                if not when or when < cutoff:
                    continue
                parts = c.execute("""
                    SELECT data FROM part WHERE message_id=? AND session_id=?
                    ORDER BY sequence""", (mid, sid))
                texts = []
                for raw, in parts:
                    part = json.loads(raw)
                    if part.get("type") == "text" and not part.get("synthetic") and not part.get("ignored"):
                        texts.append(part.get("text", ""))
                body = clean(" ".join(texts))
                if body:
                    yield Note(3, "z:"+sid+":"+mid, sid, clean(title, 96), body, when/1000)


def kimi_events(records, v2):
    """Only use the final text step of a successful main-agent turn."""
    step, chunks, ready = None, [], None
    for line in records:
        if not line.endswith(b"\n"):
            break
        if b"context.append_loop_event" not in line and b"turn.ended" not in line:
            continue
        try:
            row = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        if not isinstance(row, dict) or row.get("agentId", "main") != "main":
            continue
        if row.get("type") == "turn.ended":
            if v2 and ready and row.get("reason") == "completed" and str(row.get("turnId")) == ready[0]:
                yield ready
            ready = None
            continue
        ev = row.get("event") or {}
        if not isinstance(ev, dict) or row.get("type") != "context.append_loop_event":
            continue
        current = str(ev.get("turnId")), ev.get("step")
        if ev.get("type") == "step.begin":
            step, chunks, ready = current, [], None
        elif ev.get("type") == "content.part":
            part = ev.get("part") or {}
            if part.get("type") == "text" and isinstance(part.get("text"), str):
                if step != current:
                    step, chunks = current, []
                chunks.append(part["text"])
        elif ev.get("type") == "step.end":
            if step == current and ev.get("finishReason") == "end_turn" and chunks:
                body = clean("".join(chunks))
                if body and row.get("time"):
                    ready = (current[0], row["time"] / 1000, body)
                    if not v2:
                        yield ready
            step, chunks = None, []


class Kimi:
    def __init__(self):
        self.cache = {}

    def scan(self, since):
        root = K_ROOT.resolve()
        with db(K_DB) as c:
            rows = c.execute("""
                SELECT conversation_id,title,kernel_records_path,kernel_type FROM conversations
                WHERE origin='client' AND kernel_type IN ('kimi-code','kimi-code-v2')
                AND updated_at_ms>=? ORDER BY updated_at_ms DESC""", (int(since*1000),)).fetchall()
        for cid, title, raw, kernel in rows:
            if not raw or not re.fullmatch(UUID, cid or ""):
                continue
            path = Path(raw)
            if not path.is_absolute() or path.name != "wire.jsonl" or path.parent.name != "main":
                continue
            # Windows can store the same directory in long or 8.3 form.
            if path.drive.casefold() != root.drive.casefold():
                continue
            if not path.resolve().is_relative_to(root):
                continue
            try:
                stat = path.stat()
                marker = (stat.st_mtime_ns, stat.st_size)
                if self.cache.get(path) == marker:
                    continue
                with path.open("rb") as f:
                    # Re-read a bounded tail so partial writes can complete on the next poll.
                    f.seek(max(0, stat.st_size-2*1024*1024))
                    events = list(kimi_events(f, kernel == "kimi-code-v2"))
            except FileNotFoundError:
                continue
            for turn, at, body in events:
                if at >= since:
                    yield Note(4, "k:"+cid+":"+turn+":"+str(at), cid,
                               clean(title, 96), body, at)
            self.cache[path] = marker


def sidebar_title(note):
    """Never select an ambiguous, renamed or missing conversation by guesswork."""
    if note.app == 3:
        path = Z_DB
        query = """SELECT id,title FROM session WHERE parent_id IS NULL
                   AND time_deleted IS NULL AND task_type='interactive'"""
    elif note.app == 4:
        path = K_DB
        query = "SELECT conversation_id,title FROM conversations WHERE origin='client'"
    else:
        return None
    with db(path) as c:
        titles = {key: (title or "").strip() for key, title in c.execute(query)}
    title = titles.get(note.target)
    if title and len(title) <= 160 and Counter(titles.values())[title] == 1:
        return title
