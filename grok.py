"""Messages from the bots in Grok Bot desktop. Read-only.

The bots run on Grok's servers. The desktop app saves its bot list about a quarter
of a second after any change, with each bot's latest message and last view time.
"""
import base64
import json
import re
import time
from urllib.parse import quote

from feeds import Note, clean
import system

RECORDS = system.client_data() / "Grok Bot/sand-client-persistence"
SLOT = "sand.client.slice.client-meta.account-slot"
BOT_ID = r"[A-Za-z0-9_-]{1,128}"
# A turn's own prompt and its attachments end in "u". Offers to buy more usage aren't replies.
NOT_A_REPLY = re.compile(r"t[0-9a-z]+u(a\d+)?|usage-offer:.*")
DAY = 86400


def _record(name):
    """The file of a saved record, named after it in lowercase base32 without padding."""
    return RECORDS / (base64.b32encode(name.encode()).decode().rstrip("=").lower() + ".blob")


def _record_name(path):
    stem = path.stem.upper()
    try:
        return base64.b32decode(stem + "=" * (-len(stem) % 8)).decode("utf8")
    except ValueError:
        return ""


def signed_in():
    """The account in use in Grok Bot, or None after signing out."""
    account = json.loads(_record(SLOT).read_bytes())["value"]
    if account is not None and (not isinstance(account, str) or not account):
        raise ValueError("Unknown Grok account format")
    return account


def in_use():
    try:
        return signed_in() is not None
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _rosters(account):
    """The saved bot lists of an account, oldest first. Each of its teams has its own."""
    owner = quote(account, safe="!~*'()").replace(".", "%2E")
    name = re.compile(rf"sand\.client\.slice\.account\.{re.escape(owner)}\.(team\.[^.]+\.)?roster\.last-roster")
    return sorted((path for path in RECORDS.glob("*.blob") if name.fullmatch(_record_name(path))),
                  key=lambda path: path.stat().st_mtime)


def bots():
    """Every bot of the account in use. Lists left behind by other accounts are not opened."""
    account = signed_in()
    if account is None:
        return []
    paths, found = _rosters(account), {}
    if not paths:
        raise FileNotFoundError("No Grok bot list")
    for path in paths:
        rows = json.loads(path.read_bytes())["value"]["rows"]
        valid = [row for row in rows if isinstance(row, dict) and "lastMessageId" in row
                 and isinstance(row.get("id"), str) and re.fullmatch(BOT_ID, row["id"])]
        if rows and not valid:
            raise ValueError("Unknown Grok bot list format")
        found.update((row["id"], row) for row in valid)
    return list(found.values())


def _time(value):
    """Milliseconds to seconds, or None for a bot without that time."""
    return value / 1000 if type(value) in (int, float) and value > 0 else None


def _note(bot):
    message, at = bot["lastMessageId"], _time(bot.get("lastActivityAt"))
    if not isinstance(message, str) or not message or at is None or NOT_A_REPLY.fullmatch(message):
        return None
    preview = (bot.get("lastEntry") or {}).get("text")
    return Note(6, f"x:{bot['id']}:{message}", bot["id"], clean(bot.get("name"), 96), clean(preview), at)


def _silenced(bot):
    return (bot.get("isHiddenFromSidebar") or bot.get("isRemovedFromSidebar")
            or not bot.get("notifyOnUpdatesEnabled", True))


class Grok:
    def __init__(self):
        # The latest message of each bot: its key, its time, whether it came while the bot was
        # muted or hidden, and the start of the scans that deliver it although it is older.
        self.seen = {}

    def scan(self, since):
        seen, fresh = dict(self.seen), []
        for bot in bots():
            note, silenced = _note(bot), _silenced(bot)
            if not note:
                continue
            known = note.target in seen
            key, at, muted, late = seen.get(note.target, (None, 0, False, None))
            if key != note.key:
                # A message can reach this computer long after it was written, so one that replaces
                # an earlier one counts whatever its time. For a bot seen for the first time, only
                # an unread message may be up to a day older.
                missed = note.at >= at if known else note.at >= since - DAY and bot.get("hasUnread")
                muted, late = silenced, since if missed else None
                seen[note.target] = note.key, note.at, muted, late
            # The start moves on once the panel has saved a message, so a failed save is repeated.
            # A message that came while its bot was muted stays silent for good.
            if not silenced and not muted and (note.at >= since or late == since):
                fresh.append(note)
        self.seen = seen
        yield from fresh


def viewed(groups):
    """Keys of the notes written before their bot was last viewed, on any device."""
    for bot in bots():
        at = _time(bot.get("lastViewedAt"))
        if at and at <= time.time() + 1:
            yield from (key for key, written in groups.get(bot["id"], ()) if written <= at)
