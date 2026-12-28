"""Read another app's SQLite database and leave its folder as it was.

mode=ro alone doesn't do that. An app that uses WAL mode has two more files beside its database while it runs: -wal
holds what is new, and -shm is shared by everyone who has the database open. The app removes both when it quits. If a
reader comes after that, SQLite creates them again, and a read-only connection can't remove them.

So while the app has them there, its database is read along with them, and the -shm is opened read-only (readonly_shm).
Once they are gone, it is read as the single file it is (immutable). That takes no lock, so what was read is discarded
if the app is open by then or wrote meanwhile.

A -wal that still holds something but has lost its -shm can't be read without creating one. An app that crashed while
it was quitting can leave that behind. It has to wait until the app is opened again.

A database without WAL mode is read under SQLite's locks, as with mode=ro alone.
"""
from contextlib import closing, contextmanager
import os
import sqlite3
import time

__all__ = ["db"]

# Seconds to wait for an app that has locked its database.
TIMEOUT = .5
# A -wal begins with a header of this many bytes. The changes follow it.
WAL_HEADER = 32
# Seconds in which the time of a file is sure to advance. On Windows it does so in steps of 16 ms.
CLOCK_STEP = .02


def _size_beside(path, suffix):
    """The size of a file that SQLite keeps beside a database, or None if there is none."""
    try:
        # Except on Windows, SQLite follows a link to the database first.
        return os.stat((os.path.realpath(path) if os.name == "posix" else str(path)) + suffix).st_size
    except OSError:
        return None


def _state(path):
    """The sizes of the -wal, of the -shm and of the database, and when the database last changed.

    The database comes last. On Windows its time is only certain once the app has closed it, and until just before that
    the other two show that it is open.
    """
    beside = _size_beside(path, "-wal"), _size_beside(path, "-shm")
    try:
        own = os.stat(path)
    except OSError:
        return None, None, 0, 0
    return *beside, own.st_size, own.st_mtime_ns


def _in_wal_mode(path):
    """Whether the database is in WAL mode. SQLite refuses to read one without locks, before it creates any file.

    The first bytes of the file say so as well. But closing a file drops every lock this process has on it, except on
    Windows, and another thread may be reading the same database.
    """
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&nolock=1", uri=True)) as c:
        try:
            c.execute("PRAGMA schema_version")
        except sqlite3.Error as error:
            return getattr(error, "sqlite_errorcode", 0) & 0xFF == sqlite3.SQLITE_CANTOPEN
    return False


def _failure(code, message):
    """An error with its code, like SQLite's own. SQLITE_BUSY means that the next scan can succeed."""
    error = sqlite3.OperationalError(message)
    error.sqlite_errorcode = code
    return error


@contextmanager
def db(path):
    """Connect to another app's database to read it. What was read counts only if the block ends without an error."""
    before = wal, shm, size, changed = _state(path)
    # SQLite takes what lies beside an empty database for leftovers and deletes it, so that is always read alone. Except
    # on Windows, it counts a file of one byte as empty.
    empty = size < 2
    # A crash can leave a -wal with only a header. Nothing is waiting in that, but with a read-only -shm SQLite would
    # retry for ten seconds to make sense of it.
    together = not empty and wal is not None and (wal > WAL_HEADER or (wal == 0 and shm is not None))
    alone = empty or (not together and _in_wal_mode(path))
    if alone:
        # Right after a change, the time of the database might not show another one.
        time.sleep(max(0, min(CLOCK_STEP, changed / 1e9 + CLOCK_STEP - time.time())))
    # An app that is quitting locks its database until its other files are gone. A reader that waited for that would
    # come right after it, and SQLite would create new ones.
    c = sqlite3.connect(f"{path.as_uri()}?mode=ro&{'immutable' if alone else 'readonly_shm'}=1",
                        uri=True, timeout=0 if together else TIMEOUT)
    failed = None
    with closing(c):
        # The app may have quit since the first look at its files. Then, too, SQLite would create new ones.
        if together and _size_beside(path, "-shm") is None:
            raise _failure(sqlite3.SQLITE_CANTOPEN, "the -wal can't be read without its -shm")
        try:
            yield c
        except sqlite3.Error as error:
            failed = error
    if alone and _state(path) != before:
        raise _failure(sqlite3.SQLITE_BUSY, "the app opened its database while it was read") from failed
    if failed:
        raise failed
