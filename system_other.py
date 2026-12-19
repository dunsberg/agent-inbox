"""Placeholder for systems without desktop integration yet.

The panel and its tests load, replies from clients that keep records in the
home folder still arrive, and nothing here opens, selects or plays anything.
"""
import getpass
from pathlib import Path

__all__ = [
    "client_data", "data_dir", "user", "app_files", "foreground", "open_uri",
    "select_conversation", "open_antigravity", "maintain_topmost", "play_wave",
    "startup_command", "current_startup", "set_startup",
    "claude_foreground", "codex_foreground", "visible_questions",
    "extract_icon", "hermes_window_icon", "hermes_taskbar_icon",
]


def client_data():
    return Path.home() / ".config"


def data_dir():
    return Path.home() / ".local/share/AgentInbox"


def user():
    return getpass.getuser()


def app_files():
    # One entry per app, in the order of feeds.NAMES.
    return [None] * 7


def foreground(app):
    raise FileNotFoundError()


def open_uri(uri):
    raise OSError("No handler for " + uri.split(":", 1)[0] + " links on this system")


def select_conversation(app, title):
    return False


def open_antigravity(conversation):
    return False


def maintain_topmost(window):
    pass


def play_wave(data):
    pass


def startup_command():
    return ""


def current_startup():
    # The preferences dialog disables its sign-in option on OSError.
    raise OSError("Starting at sign-in is not available on this system")


def set_startup(enabled):
    raise OSError("Starting at sign-in is not available on this system")


def extract_icon(executable):
    raise OSError("Icons cannot be read out of programs on this system")


def hermes_window_icon(path):
    return None


def hermes_taskbar_icon(window, path, restore=False):
    pass


def claude_foreground():
    return None


def codex_foreground():
    return None


def visible_questions(window, candidates):
    return set()
