"""Windows desktop integration. Its libraries load on first use, so tests can import this anywhere."""
import base64
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys

__all__ = [
    "client_data", "data_dir", "user", "app_files", "foreground", "open_uri",
    "select_conversation", "open_antigravity", "maintain_topmost", "play_wave",
    "startup_command", "current_startup", "set_startup",
    "claude_foreground", "codex_foreground", "visible_questions",
    "extract_icon", "hermes_window_icon", "hermes_taskbar_icon",
]

START_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
START_NAME = "AgentInbox"
# Both follow the app order in feeds.NAMES.
PROCESSES = ("chatgpt.exe", "antigravity.exe", "claude.exe", "zcode.exe", "kimi.exe")
AUMIDS = ("OpenAI.Codex_2p2nqsd0c76g0!App", None, "Claude_pzs8sxrjxfjjc!Claude")
HELPERS = Path(__file__).resolve().parent


def client_data():
    """Where the desktop clients keep their per-user records."""
    return Path(os.environ["APPDATA"])


def data_dir():
    """Where this panel keeps its own history, settings and log."""
    return _local() / "AgentInbox"


def user():
    return os.environ["USERNAME"]


def _local():
    return Path(os.environ["LOCALAPPDATA"])


def _powershell():
    return Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def _antigravity():
    return _local() / "Programs/antigravity/Antigravity.exe"


def _desktop_apps():
    programs = Path(os.environ["ProgramFiles"])
    return {
        3: (programs / "ZCode/ZCode.exe", _local() / "Programs/ZCode/ZCode.exe"),
        4: (_local() / "Programs/kimi-desktop/Kimi.exe", programs / "Kimi/Kimi.exe"),
    }


def _installed(app):
    return next((p for p in _desktop_apps()[app] if p.is_file()), None)


def _grok():
    """The executable that Grok Bot registered for its own links."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\grokbot\shell\open\command") as key:
            command = winreg.QueryValueEx(key, "")[0]
    except OSError:
        return None
    path = command[1:].split('"')[0] if command.startswith('"') else command.split(" %")[0]
    return Path(path) if _on_this_computer(path) and Path(path).is_file() else None


def _on_this_computer(path):
    """Whether a path leads to a local drive. Looking for a file on the network could stall the panel."""
    import win32con
    import win32file
    path = PureWindowsPath(path)
    return bool(path.is_absolute() and re.fullmatch("[A-Za-z]:", path.drive)
                and win32file.GetDriveType(path.drive + "\\") in (win32con.DRIVE_FIXED, win32con.DRIVE_REMOVABLE))


def app_files():
    """One executable per app, or None. The panel takes its icons from them."""
    import psutil
    files = [None, _antigravity(), None, _installed(3), _installed(4), None, _grok()]
    for p in psutil.process_iter(["exe", "name"]):
        path = p.info["exe"] or ""
        if "windowsapps" not in path.lower():
            continue
        if "openai.codex_" in path.lower() and path.lower().endswith("chatgpt.exe"):
            files[0] = Path(path)
        if "nousresearchinc.hermesagent_" in path.lower() and path.lower().endswith("hermes agent.exe"):
            files[5] = Path(path)
        if "claude_" in path.lower() and path.lower().endswith("claude.exe"):
            files[2] = Path(path)
    # Keep the icon available even if the Store app hasn't started yet.
    if any(files[i] is None for i in (0, 2, 5)):
        _packaged(files)
    return files


def _packaged(files):
    """Fill missing Store apps from the per-user package list."""
    import winreg
    packages = {0: ("OpenAI.Codex_", "ChatGPT.exe"), 2: ("Claude_", "Claude.exe"),
                5: ("NousResearchInc.HermesAgent_", "Hermes Agent.exe")}
    key = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as root:
            for n in range(winreg.QueryInfoKey(root)[0]):
                name = winreg.EnumKey(root, n)
                for i, (prefix, exe) in packages.items():
                    if files[i] is not None or not name.startswith(prefix):
                        continue
                    try:
                        with winreg.OpenKey(root, name) as package:
                            path = Path(winreg.QueryValueEx(package, "PackageRootFolder")[0]) / "app" / exe
                            if path.is_file():
                                files[i] = path
                    except OSError:
                        continue
    except OSError:
        pass


def foreground(app):
    """Bring the app's largest window forward, or start the app."""
    import psutil
    import win32gui
    import win32process
    if app == 5:
        os.startfile(r"shell:AppsFolder\NousResearchInc.HermesAgent_sznbd6dv1j3v4!HermesBundled")
        return
    if app == 6:
        os.startfile("grokbot://app/v1/open")
        return
    antigravity, desktop = _antigravity(), _desktop_apps()
    found = []

    def enum(h, unused):
        if not win32gui.IsWindowVisible(h) or not win32gui.GetWindowText(h):
            return True
        try:
            p = psutil.Process(win32process.GetWindowThreadProcessId(h)[1])
            if p.name().lower() == PROCESSES[app]:
                if app == 1 and Path(p.exe()) != antigravity:
                    return True
                if app in desktop and Path(p.exe()) not in desktop[app]:
                    return True
                x, y, r, b = win32gui.GetWindowRect(h)
                found.append(((r-x)*(b-y), h))
        except (psutil.Error, OSError):
            pass
        return True

    win32gui.EnumWindows(enum, None)
    if found:
        h = max(found)[1]
        if win32gui.IsIconic(h):
            win32gui.ShowWindow(h, 9)
        try:
            win32gui.SetForegroundWindow(h)
        except Exception:
            win32gui.FlashWindow(h, True)
    elif app in desktop:
        executable = _installed(app)
        if not executable:
            raise FileNotFoundError()
        os.startfile(str(executable))
    elif app == 1:
        os.startfile(str(antigravity))
    else:
        os.startfile("shell:AppsFolder\\" + AUMIDS[app])


def open_uri(uri):
    os.startfile(uri)


def select_conversation(app, title):
    """Select the unique sidebar entry with this title in ZCode or Kimi."""
    result = subprocess.run([str(_powershell()), "-NoProfile", "-NonInteractive", "-File",
                             str(HELPERS / "sidebar.ps1"), "-App", app], timeout=10,
                            input=base64.b64encode(title.encode("utf8")) + b"\n",
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode == 0


def open_antigravity(conversation):
    result = subprocess.run([str(_powershell()), "-NoProfile", "-NonInteractive", "-File",
                             str(HELPERS / "antigravity.ps1"), "-Id", conversation], timeout=10,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode == 0


def maintain_topmost(hwnd):
    """A player entering fullscreen can move above an already topmost tool."""
    import win32con
    import win32gui
    import win32process
    try:
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if style & win32con.WS_EX_TOPMOST:
            # Sample inside the painted panel, away from its transparent corners.
            x, y, r, b = win32gui.GetWindowRect(hwnd)
            for point in [((x+r)//2, (y+b)//2), ((x+r)//2, y+20), ((x+r)//2, b-20)]:
                hit = win32gui.WindowFromPoint(point)
                if not hit or hit == hwnd:
                    continue
                root = win32gui.GetAncestor(hit, win32con.GA_ROOT)
                if not root or win32process.GetWindowThreadProcessId(root)[1] == os.getpid():
                    continue
                if win32gui.GetClassName(root) in ("#32768", "tooltips_class32", "Shell_TrayWnd",
                                                   "Shell_SecondaryTrayWnd", "Progman", "WorkerW"):
                    continue
                if root == win32gui.GetForegroundWindow() or (
                        win32gui.GetWindowLong(root, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST):
                    break
            else:
                return
        flags = (win32con.SWP_NOACTIVATE | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                 win32con.SWP_NOOWNERZORDER)
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
    except win32gui.error:
        pass  # The covering window can disappear between calls.


def extract_icon(executable):
    """The program's first icon group as .ico bytes. OSError when Windows cannot read it."""
    import win32api
    import agent_icons
    try:
        return agent_icons.extract(executable)
    except win32api.error as error:
        raise OSError(str(error)) from error


def hermes_window_icon(path):
    """Put a local icon on Hermes windows now; call sync() on the result to keep it there."""
    import win32gui
    try:
        icon = HermesWindowIcon(path)
        icon.sync()
    except win32gui.error as error:
        raise OSError(str(error)) from error
    return icon


def hermes_taskbar_icon(hwnd, path, restore=False):
    """Explorer groups Store apps by identity, independently of WM_SETICON."""
    import pythoncom
    from win32com.propsys import propsys, pscon
    store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
    command = r'"{}" shell:AppsFolder\NousResearchInc.HermesAgent_sznbd6dv1j3v4!HermesBundled'.format(
        Path(os.environ["SystemRoot"]) / "explorer.exe")
    # Set the ID last so the shell sees the relaunch metadata when it regroups.
    values = [
        (pscon.PKEY_AppUserModel_RelaunchIconResource, str(path) + ",0"),
        (pscon.PKEY_AppUserModel_RelaunchCommand, command),
        (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, "Hermes Agent"),
        (pscon.PKEY_AppUserModel_ID, "AgentInbox.Hermes.CustomIcon"),
    ]
    current = [store.GetValue(key).GetValue() for key, _ in values]
    empty = propsys.PROPVARIANTType(None, pythoncom.VT_EMPTY)
    if restore:
        if current[-1] == values[-1][1]:
            for (key, value), actual in reversed(list(zip(values, current))):
                if actual == value:
                    store.SetValue(key, empty)
        return
    # Do not replace another program's explicit window identity or relaunch data.
    if any(v is not None for v in current) or store.GetValue(pscon.PKEY_AppUserModel_PreventPinning).GetValue():
        return
    written = []
    try:
        for key, value in values:
            store.SetValue(key, propsys.PROPVARIANTType(value))
            written.append(key)
    except pythoncom.com_error:
        for key in reversed(written):
            store.SetValue(key, empty)
        raise


class HermesWindowIcon:
    """Use an optional local icon on Hermes windows without modifying the package."""
    def __init__(self, path):
        import win32con
        import win32gui
        self.path = path
        self.handles = {kind: win32gui.LoadImage(0, str(path), win32con.IMAGE_ICON, size, size,
                                                 win32con.LR_LOADFROMFILE)
                        for kind, size in ((win32con.ICON_SMALL, 16), (win32con.ICON_BIG, 48))}
        self.original = {}

    def sync(self, restore=False):
        import psutil
        import pythoncom
        import win32con
        import win32gui
        import win32process
        live = {}

        def visit(hwnd, _):
            try:
                if win32gui.GetClassName(hwnd) != "Chrome_WidgetWin_1":
                    return True
                pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                if not restore and not win32gui.IsWindowVisible(hwnd):
                    if (pid, hwnd) in self.original:
                        live[pid, hwnd] = self.original[pid, hwnd]
                    return True
                if restore and (pid, hwnd) not in self.original:
                    return True
                exe = psutil.Process(pid).exe().lower()
                if "\\windowsapps\\nousresearchinc.hermesagent_" not in exe or not exe.endswith("\\app\\hermes agent.exe"):
                    return True
                old = live[pid, hwnd] = self.original.get((pid, hwnd), {})
                for kind, icon in self.handles.items():
                    current = win32gui.SendMessageTimeout(hwnd, win32con.WM_GETICON, kind, 0,
                                                          win32con.SMTO_ABORTIFHUNG, 150)[1]
                    if restore:
                        if current != icon or kind not in old:
                            continue
                        icon = old[kind]
                    elif current == icon:
                        continue
                    else:
                        old[kind] = current
                    win32gui.SendMessageTimeout(hwnd, win32con.WM_SETICON, kind, icon,
                                                win32con.SMTO_ABORTIFHUNG, 150)
                if not win32gui.GetWindow(hwnd, win32con.GW_OWNER):
                    hermes_taskbar_icon(hwnd, self.path, restore)
            except (OSError, psutil.Error, win32gui.error, pythoncom.com_error):
                pass
            return True

        win32gui.EnumWindows(visit, None)
        self.original = live


def play_wave(data):
    import winsound
    winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)


def startup_command():
    # Use the persistent executable, never the one-file bundle's temp folder.
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" -B "{Path(__file__).with_name("inbox.pyw").resolve()}"'


def current_startup():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, START_KEY) as key:
            return winreg.QueryValueEx(key, START_NAME)[0]
    except FileNotFoundError:
        return ""


def set_startup(enabled):
    import winreg
    command = startup_command()
    if enabled and len(command) > 259:
        raise ValueError("请将程序放到较短的路径后重试。")
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, START_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, START_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, START_NAME)
            except FileNotFoundError:
                pass


def claude_foreground():
    """Get the exact desktop conversation caption, never a terminal title."""
    import psutil
    import win32gui
    import win32process
    try:
        window = win32gui.GetForegroundWindow()
        if not window or win32gui.IsIconic(window) or not win32gui.IsWindowVisible(window):
            return None
        pid = win32process.GetWindowThreadProcessId(window)[1]
        exe = psutil.Process(pid).exe().lower()
        if "\\windowsapps\\claude_" not in exe or not exe.endswith("\\app\\claude.exe"):
            return None
        caption = win32gui.GetWindowText(window)
        suffix = " — Claude"
        if caption.endswith(suffix) and win32gui.GetForegroundWindow() == window:
            return window, caption.removesuffix(suffix)
    except (OSError, psutil.Error, win32gui.error):
        pass
    return None


def codex_foreground():
    import psutil
    import win32gui
    import win32process
    try:
        window = win32gui.GetForegroundWindow()
        if window:
            pid = win32process.GetWindowThreadProcessId(window)[1]
            exe = psutil.Process(pid).exe().lower()
            if "\\windowsapps\\openai.codex_" in exe and exe.endswith("\\app\\chatgpt.exe"):
                return window
    except (OSError, psutil.Error, win32gui.error):
        pass
    return None


def visible_questions(window, candidates):
    """Check exact visible labels in the foreground client, without clicking."""
    helper = Path(__file__).with_name("question_view.ps1")
    payload = base64.b64encode(json.dumps(list(candidates.values())).encode())
    try:
        result = subprocess.run([str(_powershell()), "-NoProfile", "-NonInteractive", "-File",
                                 str(helper), "-Window", str(window)],
                                input=payload+b"\n", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=3, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0 and codex_foreground() == window:
            matches = set(result.stdout.split())
            return {key for i, key in enumerate(candidates) if str(i).encode() in matches}
    except (OSError, subprocess.TimeoutExpired):
        pass
    return set()
