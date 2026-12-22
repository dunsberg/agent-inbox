"""The operating system seam. No Windows libraries or settings writes required."""
import ast
import logging
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

import alerts
import feeds
import system
import system_other
import system_windows

ROOT = Path(__file__).resolve().parent
WINDOWS_ONLY = {"psutil", "pythoncom", "win32api", "win32com", "win32con", "win32gui", "win32process",
                "win32file", "winreg", "winsound"}
TRIED = "已尝试打开应用，请按标题查找对话"
MISSING = "未能定位对话，可右键复制标题"


def exported(path):
    for node in ast.parse(path.read_text(encoding="utf8")).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            return set(ast.literal_eval(node.value))
    raise AssertionError(path.name + " must declare __all__")


class SystemSeam(unittest.TestCase):
    def test_every_backend_offers_the_same_names(self):
        backends = sorted(ROOT.glob("system_*.py"))
        self.assertIn("system_windows.py", [p.name for p in backends])
        self.assertGreater(len(backends), 1)
        expected = exported(ROOT / "system_windows.py")
        self.assertTrue(expected)
        for path in backends:
            self.assertEqual(exported(path), expected, path.name)
            defined = runpy.run_path(str(path))
            for name in expected:
                self.assertTrue(callable(defined[name]), f"{path.name}: {name}")

    def test_selected_backend_is_wired_through(self):
        for name in exported(ROOT / "system_windows.py"):
            self.assertTrue(hasattr(system, name), name)
            if sys.platform == "win32":
                self.assertIs(getattr(system, name), getattr(system_windows, name), name)
        # The preferences dialog reaches these through alerts.
        for name in ("current_startup", "set_startup", "startup_command"):
            self.assertIs(getattr(alerts, name), getattr(system, name), name)

    def test_main_script_loads(self):
        ns = runpy.run_path(str(ROOT / "inbox.pyw"))
        for name in ("Panel", "Monitor", "tray_icon", "maintain_topmost", "hermes_taskbar_icon", "paths", "main",
                     "snapshot_icon", "saved_icon", "valid_icon"):
            self.assertTrue(callable(ns[name]), name)
        self.assertEqual(ns["DATA"].parent, ns["DIR"])
        self.assertEqual(ns["PREF"].parent, ns["DIR"])
        self.assertEqual(ns["DIR"].name, "AgentInbox")

    def test_windows_backend_has_no_top_level_windows_imports(self):
        tree = ast.parse((ROOT / "system_windows.py").read_text(encoding="utf8"))
        top = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                top.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                top.add((node.module or "").split(".")[0])
        self.assertFalse(top & WINDOWS_ONLY)

    def test_first_launch_creates_its_data_folder(self):
        class Stop(Exception):
            pass
        ns = runpy.run_path(str(ROOT / "inbox.pyw"))
        root = logging.getLogger()
        before = list(root.handlers)

        def close_log():
            for handler in root.handlers[:]:
                if handler not in before:
                    root.removeHandler(handler)
                    handler.close()
        self.addCleanup(close_log)
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "excepthook", sys.excepthook):
            target = Path(tmp) / "not yet" / "AgentInbox"
            with patch.dict(ns["main"].__globals__, DIR=target, QApplication=Mock(side_effect=Stop)):
                with self.assertRaises(Stop):
                    ns["main"]()
            self.assertTrue(target.is_dir())
            close_log()

    def test_sign_in_uses_installed_exe_and_only_our_value(self):
        registry = MagicMock()
        exe = r"C:\Example Folder\AgentInbox.exe"
        with patch.dict(sys.modules, {"winreg": registry}), patch.object(sys, "frozen", True, create=True), \
                patch.object(sys, "executable", exe):
            system_windows.set_startup(True)
            key = registry.CreateKeyEx.return_value.__enter__.return_value
            registry.CreateKeyEx.assert_called_once_with(registry.HKEY_CURRENT_USER, system_windows.START_KEY,
                                                         0, registry.KEY_SET_VALUE)
            registry.SetValueEx.assert_called_once_with(key, "AgentInbox", 0, registry.REG_SZ, f'"{exe}"')
            system_windows.set_startup(False)
            registry.DeleteValue.assert_called_once_with(key, "AgentInbox")

    def grok_path(self, command, drive=3, exists=True):
        """What the lookup returns for a registered command, and whether it touched the file."""
        registry, files = MagicMock(), MagicMock()
        registry.QueryValueEx.return_value = (command, 1)
        files.GetDriveType.return_value = drive
        with patch.dict(sys.modules, winreg=registry, win32file=files,
                        win32con=Mock(DRIVE_REMOVABLE=2, DRIVE_FIXED=3)), \
                patch.object(Path, "is_file", return_value=exists) as probe:
            return system_windows._grok(), probe.called

    def test_grok_is_found_and_opened_through_its_own_link_handler(self):
        exe = r"C:\Users\Example Name\AppData\Local\Programs\Grok Bot\Grok Bot.exe"
        for command in (f'"{exe}" "%1"', f"{exe} %1"):
            self.assertEqual(self.grok_path(command), (Path(exe), True))
        self.assertEqual(self.grok_path(f'"{exe}" "%1"', exists=False), (None, True))
        registry = MagicMock()
        registry.OpenKey.side_effect = FileNotFoundError()
        with patch.dict(sys.modules, winreg=registry):
            self.assertIsNone(system_windows._grok())
        windows = {name: MagicMock() for name in ("psutil", "win32gui", "win32process")}
        with patch.dict(sys.modules, windows), patch.object(system_windows.os, "startfile", create=True) as start:
            system_windows.foreground(6)
        start.assert_called_once_with("grokbot://app/v1/open")

    def test_windows_looks_for_every_app(self):
        with patch.dict(sys.modules, psutil=Mock(process_iter=Mock(return_value=[]))), \
                patch.multiple(system_windows, _antigravity=Mock(), _installed=Mock(), _grok=Mock(), _packaged=Mock()):
            self.assertEqual(len(system_windows.app_files()), len(feeds.NAMES))

    def test_a_grok_handler_on_the_network_is_never_probed(self):
        for command in (r'"\\server\share\Grok Bot.exe" "%1"', '"//server/share/Grok Bot.exe" "%1"',
                        r'"\\?\UNC\server\share\Grok Bot.exe" "%1"', r'"Grok Bot.exe" "%1"',
                        r'"C:Grok Bot.exe" "%1"', '', '"'):
            self.assertEqual(self.grok_path(command), (None, False), command)
        # A drive letter can stand for a network folder (4) or for nothing (1).
        for drive in (1, 4):
            self.assertEqual(self.grok_path(r'"Z:\Grok Bot.exe" "%1"', drive), (None, False), drive)

    def test_windows_library_errors_reach_the_panel_as_oserror(self):
        class Win32Error(Exception):
            pass
        api, gui, icons = MagicMock(error=Win32Error), MagicMock(error=Win32Error), MagicMock()
        fakes = {"win32api": api, "win32gui": gui, "win32con": MagicMock(), "win32process": MagicMock(),
                 "pythoncom": MagicMock(), "agent_icons": icons}
        with patch.dict(sys.modules, fakes):
            icons.extract.return_value = b"icon"
            self.assertEqual(system_windows.extract_icon(Path("app.exe")), b"icon")
            icons.extract.side_effect = Win32Error("no icon group")
            with self.assertRaises(OSError):
                system_windows.extract_icon(Path("app.exe"))
            icons.extract.side_effect = IndexError()
            with self.assertRaises(IndexError):
                system_windows.extract_icon(Path("app.exe"))
            shown = system_windows.hermes_window_icon(Path("Hermes.ico"))
            gui.EnumWindows.assert_called_once()
            self.assertTrue(callable(shown.sync))
            gui.LoadImage.side_effect = Win32Error("not an icon")
            with self.assertRaises(OSError):
                system_windows.hermes_window_icon(Path("Hermes.ico"))
            gui.LoadImage.side_effect = None
            gui.EnumWindows.side_effect = Win32Error("desktop unavailable")
            with self.assertRaises(OSError):
                system_windows.hermes_window_icon(Path("Hermes.ico"))

    def test_placeholder_backend_knows_every_app_and_declines_icon_work(self):
        self.assertEqual(system_other.app_files(), [None] * len(feeds.NAMES))
        with self.assertRaises(OSError):
            system_other.extract_icon(Path("app"))
        self.assertIsNone(system_other.hermes_window_icon(Path("Hermes.ico")))
        self.assertIsNone(system_other.hermes_taskbar_icon(1, Path("Hermes.ico"), restore=True))


class Jump(unittest.TestCase):
    """Opening a notification tries the most exact route first and never guesses."""
    def setUp(self):
        self.ns = runpy.run_path(str(ROOT / "inbox.pyw"))
        self.id = str(uuid4())

    def jump(self, app, target, title=None, **outcomes):
        steps = Mock()
        for name in ("open_uri", "foreground", "select_conversation", "open_antigravity"):
            getattr(steps, name).return_value = None
        steps.sidebar_title.return_value = title
        for name, outcome in outcomes.items():
            if isinstance(outcome, BaseException):
                getattr(steps, name).side_effect = outcome
            else:
                getattr(steps, name).return_value = outcome
        monitor = self.ns["Monitor"]()
        said = []
        monitor.result.connect(said.append)
        note = self.ns["Note"](app, "key", target, "", "", 0)
        with patch.multiple(system, open_uri=steps.open_uri, foreground=steps.foreground,
                            select_conversation=steps.select_conversation,
                            open_antigravity=steps.open_antigravity), \
                patch.dict(monitor.jump.__globals__, sidebar_title=steps.sidebar_title):
            monitor.jump(note)
        return [(c[0], c[1]) for c in steps.mock_calls if c[0] != "sidebar_title"], said

    def test_links_open_codex_claude_desktop_hermes_and_grok_conversations(self):
        self.assertEqual(self.jump(0, self.id), ([("open_uri", ("codex://threads/"+self.id,))], []))
        local = "local_" + self.id
        self.assertEqual(self.jump(2, local), ([("open_uri", ("claude://claude.ai/epitaxy/"+local,))], []))
        self.assertEqual(self.jump(5, "session_1"), ([("open_uri", ("hermes://open/session_1",))], []))
        self.assertEqual(self.jump(5, "scout/session_1"), ([("foreground", (5,))], [TRIED]))
        self.assertEqual(self.jump(5, "not a session id"), ([("foreground", (5,))], [TRIED]))
        self.assertEqual(self.jump(6, self.id), ([("open_uri", ("grokbot://app/v1/agent?id="+self.id,))], []))
        self.assertEqual(self.jump(6, "bot&id=other"), ([("foreground", (6,))], [TRIED]))

    def test_a_failed_link_falls_back_to_the_app_window(self):
        calls, said = self.jump(0, self.id, open_uri=OSError())
        self.assertEqual(calls, [("open_uri", ("codex://threads/"+self.id,)), ("foreground", (0,))])
        self.assertEqual(said, [TRIED])

    def test_terminal_claude_sessions_and_empty_groups_only_bring_the_app_forward(self):
        self.assertEqual(self.jump(2, self.id), ([("foreground", (2,))], [TRIED]))
        for app in range(len(feeds.NAMES)):
            self.assertEqual(self.jump(app, ""), ([("foreground", (app,))], []))

    def test_zcode_and_kimi_select_a_unique_sidebar_title(self):
        for app, name in ((3, "ZCode"), (4, "Kimi")):
            select = ("select_conversation", (name, "Only one"))
            self.assertEqual(self.jump(app, self.id, title="Only one", select_conversation=True),
                             ([("foreground", (app,)), select], []))
            self.assertEqual(self.jump(app, self.id, title="Only one", select_conversation=False),
                             ([("foreground", (app,)), select], [TRIED]))
            self.assertEqual(self.jump(app, self.id), ([("foreground", (app,))], [TRIED]))

    def test_antigravity_opens_only_a_well_formed_conversation(self):
        opened = ("open_antigravity", (self.id,))
        self.assertEqual(self.jump(1, self.id, open_antigravity=True), ([("foreground", (1,)), opened], []))
        self.assertEqual(self.jump(1, self.id, open_antigravity=False), ([("foreground", (1,)), opened], [TRIED]))
        self.assertEqual(self.jump(1, "not-an-id"), ([("foreground", (1,))], [TRIED]))

    def test_any_failure_is_reported_instead_of_raised(self):
        self.assertEqual(self.jump(3, self.id, foreground=FileNotFoundError()), ([("foreground", (3,))], [MISSING]))
        slow = subprocess.TimeoutExpired("powershell", 10)
        self.assertEqual(self.jump(4, self.id, title="Only one", select_conversation=slow)[1], [MISSING])
        self.assertEqual(self.jump(1, self.id, open_antigravity=slow)[1], [MISSING])


if __name__ == "__main__":
    unittest.main()
