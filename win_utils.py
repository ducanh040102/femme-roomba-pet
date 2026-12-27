"""Pure-ctypes Win32 helpers: multi-monitor bounds, window perching, click-through, and tray icon."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import sys
import threading
from typing import Callable, Dict, List, Set, Tuple
import winreg

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32
dwmapi = ctypes.windll.dwmapi
winmm = ctypes.windll.winmm

# Win32 constants
SPI_GETWORKAREA = 0x0030
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
SM_CMONITORS = 80

# Tray & global hotkey constants
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_HOTKEY = 0x0312
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_USER_SYNC_HOTKEYS = WM_USER + 21
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "FemmeSouleRoombaPet"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040
TPM_RIGHTBUTTON = 0x0002
TPM_NONOTIFY = 0x0080
TPM_RETURNCMD = 0x0100
MF_STRING = 0x00000000
MF_CHECKED = 0x00000008
MF_SEPARATOR = 0x00000800

SKIP_CLASSES = {
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Progman",
    "WorkerW",
    "Windows.UI.Core.CoreWindow",
    "ApplicationFrameInputSinkWindow",
    "DV2ControlHost",
    "EdgeUiInputTopWndClass",
    "EdgeUiInputWndClass",
}

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


# Configure 64-bit safe argtypes/restypes where pointers are passed
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wintypes.LONG
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
user32.SetWindowLongW.restype = wintypes.LONG
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.LoadImageW.restype = wintypes.HANDLE
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def is_autostart_enabled(value_name: str = AUTOSTART_VALUE_NAME) -> bool:
    """Return True if the HKCU Run entry for auto-start with Windows exists."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return bool(val)
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_autostart_enabled(
    enabled: bool,
    script_path: str,
    value_name: str = AUTOSTART_VALUE_NAME,
) -> bool:
    """Create or remove the HKCU Run registry entry for Windows auto-start."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{os.path.abspath(sys.executable)}"'
                else:
                    exe = sys.executable
                    if exe.lower().endswith("python.exe"):
                        cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
                        if os.path.isfile(cand):
                            exe = cand
                    cmd = f'"{exe}" "{os.path.abspath(script_path)}"'
                winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, value_name)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False

_timer_lock = threading.Lock()
_high_res_timer_refs = 0


def begin_high_res_timer() -> None:
    """Request 1ms Windows multimedia timer resolution (refcounted) for smooth animation."""
    global _high_res_timer_refs
    with _timer_lock:
        if _high_res_timer_refs == 0:
            try:
                winmm.timeBeginPeriod(1)
            except Exception:
                pass
        _high_res_timer_refs += 1


def end_high_res_timer() -> None:
    """Release a 1ms timer resolution reference."""
    global _high_res_timer_refs
    with _timer_lock:
        if _high_res_timer_refs <= 0:
            return
        _high_res_timer_refs -= 1
        if _high_res_timer_refs == 0:
            try:
                winmm.timeEndPeriod(1)
            except Exception:
                pass


def move_window_fast(hwnd: int, x: int, y: int) -> bool:
    """Reposition a top-level HWND directly without resize/layout overhead."""
    if not hwnd:
        return False
    try:
        return bool(
            user32.SetWindowPos(
                hwnd,
                0,
                int(x),
                int(y),
                0,
                0,
                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
            )
        )
    except Exception:
        return False


def ensure_topmost(hwnd: int, force: bool = False) -> bool:
    """Ensure a top-level HWND has WS_EX_TOPMOST and sits in the topmost Z-order band without stealing focus."""
    if not hwnd:
        return False
    try:
        if not force:
            exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if exstyle & WS_EX_TOPMOST:
                return True
        return bool(
            user32.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
        )
    except Exception:
        return False


def get_cursor_pos() -> Tuple[int, int] | None:
    """Read current Windows mouse cursor screen coordinates via GetCursorPos."""
    try:
        pt = wintypes.POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            return (int(pt.x), int(pt.y))
    except Exception:
        pass
    return None


def set_cursor_pos(x: int, y: int) -> bool:
    """Move the Windows mouse cursor to screen coordinates (x, y)."""
    try:
        return bool(user32.SetCursorPos(int(x), int(y)))
    except Exception:
        return False


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def get_monitor_count() -> int:
    try:
        return max(1, int(user32.GetSystemMetrics(SM_CMONITORS)))
    except Exception:
        return 1


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_idle_seconds() -> float:
    """Return seconds elapsed since the last keyboard/mouse input on Windows."""
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick = int(kernel32.GetTickCount()) & 0xFFFFFFFF
        diff = (tick - int(lii.dwTime)) & 0xFFFFFFFF
        return diff / 1000.0
    except Exception:
        return 0.0


# Standard typing virtual-key codes (letters, digits, space, enter, backspace, tab, punctuation)
_TYPING_VKS: Tuple[int, ...] = (
    tuple(range(0x41, 0x5B))  # A-Z
    + tuple(range(0x30, 0x3A))  # 0-9
    + (0x20, 0x08, 0x0D, 0x09)  # Space, Backspace, Enter, Tab
    + tuple(range(0xBA, 0xC1))  # ; = , - . / `
    + tuple(range(0xDB, 0xE0))  # [ \ ] '
)


class KeyActivityPoller:
    """Privacy-safe typing cadence counter using GetAsyncKeyState edge detection.

    Counts key-down transitions for typing keys without installing a global keyboard
    hook and without storing or inspecting which characters were typed.
    """

    def __init__(self, interval_sec: float = 0.035) -> None:
        self._interval = max(0.02, interval_sec)
        self._lock = threading.Lock()
        self._count = 0
        self._active = True
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(
            target=self._run, name="TypingCheerPoller", daemon=True
        )
        self._thread.start()

    def set_active(self, active: bool) -> None:
        with self._lock:
            self._active = bool(active)
            if not self._active:
                self._count = 0

    def consume_count(self) -> int:
        with self._lock:
            n = self._count
            self._count = 0
            return n

    def stop(self) -> None:
        self._stop_evt.set()

    def _run(self) -> None:
        prev_down = [False] * len(_TYPING_VKS)
        was_active = False
        while not self._stop_evt.is_set():
            if not self._active:
                if was_active:
                    prev_down = [False] * len(_TYPING_VKS)
                    was_active = False
                self._stop_evt.wait(0.25)
                continue
            was_active = True
            pressed = 0
            try:
                for i, vk in enumerate(_TYPING_VKS):
                    down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                    if down and not prev_down[i]:
                        pressed += 1
                    prev_down[i] = down
            except Exception:
                pass
            if pressed:
                with self._lock:
                    if self._active:
                        self._count += pressed
            self._stop_evt.wait(self._interval)


def get_primary_work_area() -> Tuple[int, int, int, int]:
    """Return (left, top, right, bottom) of the primary monitor work area."""
    rect = wintypes.RECT()
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, user32.GetSystemMetrics(0), max(100, user32.GetSystemMetrics(1) - 48)


def get_all_monitor_work_areas() -> List[Tuple[int, int, int, int]]:
    areas: List[Tuple[int, int, int, int]] = []

    def _cb(hmon: wintypes.HMONITOR, _hdc: wintypes.HDC, _lprect, _lparam) -> bool:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcWork
            areas.append((r.left, r.top, r.right, r.bottom))
        return True

    cb = MONITORENUMPROC(_cb)
    user32.EnumDisplayMonitors(None, None, cb, 0)
    return areas or [get_primary_work_area()]


def get_work_bounds(multi_monitor: bool = False) -> Tuple[int, int, int, int]:
    """Return (left, top, right, bottom) for primary monitor or combined virtual monitors."""
    if not multi_monitor:
        return get_primary_work_area()
    areas = get_all_monitor_work_areas()
    left = min(a[0] for a in areas)
    top = min(a[1] for a in areas)
    right = max(a[2] for a in areas)
    bottom = max(a[3] for a in areas)
    return left, top, right, bottom


def get_monitor_y_bounds_at(
    cx: float, areas: List[Tuple[int, int, int, int]]
) -> Tuple[int, int]:
    """Return the visible (top, bottom) bounds of the monitor containing horizontal coordinate cx.
    If cx falls outside all monitors horizontally, pick the nearest monitor."""
    if not areas:
        _l, t, _r, b = get_primary_work_area()
        return t, b
    for l, t, r, b in areas:
        if l <= cx <= r:
            return t, b
    nearest = min(
        areas,
        key=lambda a: min(abs(cx - a[0]), abs(cx - a[2])),
    )
    return nearest[1], nearest[3]


def get_tk_hwnd(widget) -> int:
    """Return the outer top-level Win32 HWND for a Tk/Toplevel window."""
    try:
        widget.update_idletasks()
        inner = int(widget.winfo_id())
        parent = int(user32.GetParent(inner) or 0)
        return parent if parent else inner
    except Exception:
        return 0


def set_click_through(hwnd: int, enabled: bool) -> None:
    """Toggle Win32 click-through (WS_EX_TRANSPARENT) while preserving layered alpha."""
    if not hwnd:
        return
    try:
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED
        if enabled:
            style |= WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


def get_window_rect(hwnd: int) -> Tuple[int, int, int, int] | None:
    """Return accurate visible window rect (DWM extended frame bounds)."""
    rect = wintypes.RECT()
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        DWMWA_EXTENDED_FRAME_BOUNDS,
        ctypes.byref(rect),
        ctypes.sizeof(rect),
    )
    if hr != 0:
        if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            return None
    return rect.left, rect.top, rect.right, rect.bottom


def is_window_cloaked(hwnd: int) -> bool:
    cloaked = ctypes.c_int(0)
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        DWMWA_CLOAKED,
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return hr == 0 and cloaked.value != 0


def list_perch_windows(
    exclude_hwnds: Set[int], multi_monitor: bool = False
) -> List[Dict]:
    """Return visible normal app windows suitable for perching (ordered top-most first)."""
    bounds_l, bounds_t, bounds_r, bounds_b = get_work_bounds(multi_monitor)
    windows: List[Dict] = []

    def _cb(hwnd: int, _lparam: int) -> bool:
        if not hwnd or hwnd in exclude_hwnds:
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        if is_window_cloaked(hwnd):
            return True
        # Skip maximized windows (no room above their top border)
        if user32.IsZoomed(hwnd):
            return True

        exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if exstyle & WS_EX_TOOLWINDOW:
            return True

        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value in SKIP_CLASSES:
            return True

        title_len = user32.GetWindowTextLengthW(hwnd)
        if title_len <= 0:
            return True

        rect = get_window_rect(hwnd)
        if not rect:
            return True
        l, t, r, b = rect
        w = r - l
        h = b - t
        # Must be reasonably sized and have visible space above top edge to stand on
        if w < 180 or h < 100:
            return True
        if t < bounds_t + 36 or t > bounds_b - 20:
            return True
        if r <= bounds_l + 60 or l >= bounds_r - 60:
            return True

        windows.append({"hwnd": hwnd, "left": l, "top": t, "right": r, "bottom": b})
        return True

    cb = WNDENUMPROC(_cb)
    user32.EnumWindows(cb, 0)
    return windows


def is_fullscreen_app_active(exclude_hwnds: Set[int]) -> bool:
    """Return True if the foreground window covers the entire primary monitor (game/video fullscreen)."""
    try:
        fg = int(user32.GetForegroundWindow() or 0)
        if not fg or fg in exclude_hwnds:
            return False
        if not user32.IsWindowVisible(fg) or user32.IsIconic(fg):
            return False
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(fg, cls_buf, 128)
        if cls_buf.value in SKIP_CLASSES:
            return False

        # Compare against the full monitor rect (not rcWork, which excludes taskbar)
        hmon = user32.MonitorFromWindow(wintypes.HWND(fg), 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        rect = get_window_rect(fg)
        if not rect:
            return False
        l, t, r, b = rect
        return l <= m.left + 1 and t <= m.top + 1 and r >= m.right - 1 and b >= m.bottom - 1
    except Exception:
        return False


def get_foreground_window_info(exclude_hwnds: Set[int]) -> Tuple[str, str]:
    """Return (window_title, exe_basename_lower) for the active foreground window."""
    try:
        fg = int(user32.GetForegroundWindow() or 0)
        if not fg or fg in exclude_hwnds:
            return "", ""
        if not user32.IsWindowVisible(fg) or user32.IsIconic(fg):
            return "", ""
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(fg, cls_buf, 128)
        if cls_buf.value in SKIP_CLASSES:
            return "", ""

        tlen = user32.GetWindowTextLengthW(fg)
        title = ""
        if tlen > 0:
            tbuf = ctypes.create_unicode_buffer(min(tlen + 1, 512))
            user32.GetWindowTextW(fg, tbuf, len(tbuf))
            title = tbuf.value

        exe_name = ""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(wintypes.HWND(fg), ctypes.byref(pid))
        if pid.value:
            hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if hproc:
                try:
                    pbuf = ctypes.create_unicode_buffer(512)
                    sz = wintypes.DWORD(len(pbuf))
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(sz)):
                        exe_name = os.path.basename(pbuf.value).lower()
                finally:
                    kernel32.CloseHandle(hproc)
        return title, exe_name
    except Exception:
        return "", ""


def classify_foreground_context(title: str, exe_name: str) -> str | None:
    """Map active window title/process to a high-level context category."""
    low_t = (title or "").lower()
    low_e = (exe_name or "").lower()
    if not low_t and not low_e:
        return None
    if (
        low_e in ("code.exe", "cursor.exe", "pycharm64.exe", "devenv.exe", "rider64.exe", "windowsterminal.exe", "wt.exe", "powershell.exe", "cmd.exe")
        or any(k in low_t for k in ("visual studio code", "cursor", "pycharm", "github", "stackoverflow", "unity"))
    ):
        return "ctx_coding"
    if (
        low_e in ("spotify.exe", "musicbee.exe", "foobar2000.exe", "aimp.exe")
        or any(k in low_t for k in ("spotify", "soundcloud", "youtube music", "apple music"))
    ):
        return "ctx_music"
    if (
        low_e in ("vlc.exe", "mpv.exe", "potplayermini64.exe")
        or any(k in low_t for k in ("youtube", "netflix", "twitch", "bilibili", "anime"))
    ):
        return "ctx_video"
    if (
        low_e in ("discord.exe", "telegram.exe", "zalo.exe", "slack.exe", "messenger.exe")
        or any(k in low_t for k in ("discord", "telegram", "messenger", "zalo", "slack"))
    ):
        return "ctx_chat"
    if (
        low_e in ("steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "riotclientservices.exe")
        or any(k in low_t for k in ("steam", "valorant", "league of legends", "genshin", "minecraft"))
    ):
        return "ctx_gaming"
    return None


class TrayIcon:
    """Lightweight pure-ctypes Windows System Tray icon with native popup menu."""

    def __init__(
        self,
        icon_path: str | None,
        tooltip: str,
        menu_provider: Callable[[], List[Tuple[int, str, bool, bool]]],
        on_command: Callable[[int], None],
        on_left_click: Callable[[], None],
        hotkeys: List[Tuple[int, int, int]] | None = None,
        hotkeys_enabled: bool = True,
    ) -> None:
        """
        menu_provider returns list of (cmd_id, label, checked, is_separator).
        hotkeys is an optional list of (cmd_id, modifiers, vk_code).
        """
        self.icon_path = icon_path
        self.tooltip = tooltip[:120]
        self.menu_provider = menu_provider
        self.on_command = on_command
        self.on_left_click = on_left_click
        self.hotkeys: List[Tuple[int, int, int]] = list(hotkeys or [])
        self._hotkeys_enabled = bool(hotkeys_enabled)
        self._registered_hotkey_ids: Set[int] = set()
        self.hwnd = 0
        self.hicon = 0
        self._thread: threading.Thread | None = None
        self._wndproc_ref = None
        self._class_name = f"FemmeRoombaTray_{id(self)}"
        self._started = threading.Event()
        self._stopped = False

    def set_hotkeys_enabled(self, enabled: bool) -> None:
        self._hotkeys_enabled = bool(enabled)
        if self.hwnd and not self._stopped:
            try:
                user32.PostMessageW(self.hwnd, WM_USER_SYNC_HOTKEYS, 0, 0)
            except Exception:
                pass

    def _sync_hotkeys_on_thread(self, hwnd: int) -> None:
        for hid in list(self._registered_hotkey_ids):
            try:
                user32.UnregisterHotKey(hwnd, hid)
            except Exception:
                pass
        self._registered_hotkey_ids.clear()
        if not self._hotkeys_enabled:
            return
        for hid, mods, vk in self.hotkeys:
            try:
                if user32.RegisterHotKey(hwnd, hid, mods, vk):
                    self._registered_hotkey_ids.add(hid)
            except Exception:
                pass

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._started.wait(timeout=2.0)

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        if self.hwnd:
            try:
                user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass

    def show_balloon(self, title: str, message: str) -> None:
        if not self.hwnd:
            return
        try:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = NIF_INFO | NIF_TIP
            nid.szTip = self.tooltip
            nid.szInfoTitle = title[:60]
            nid.szInfo = message[:250]
            nid.dwInfoFlags = NIIF_INFO
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    def set_tooltip(self, tooltip: str) -> None:
        self.tooltip = tooltip[:120]
        if not self.hwnd:
            return
        try:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = NIF_TIP
            nid.szTip = self.tooltip
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            pass

    def _show_popup_menu(self) -> None:
        hmenu = user32.CreatePopupMenu()
        if not hmenu:
            return
        try:
            for cmd_id, label, checked, is_sep in self.menu_provider():
                if is_sep:
                    user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                else:
                    flags = MF_STRING | (MF_CHECKED if checked else 0)
                    user32.AppendMenuW(hmenu, flags, cmd_id, label)

            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            cmd = user32.TrackPopupMenu(
                hmenu,
                TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                pt.x,
                pt.y,
                0,
                self.hwnd,
                None,
            )
            user32.PostMessageW(self.hwnd, 0, 0, 0)
            if cmd:
                self.on_command(int(cmd))
        finally:
            user32.DestroyMenu(hmenu)

    def _run_loop(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)

        def _wndproc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_TRAYICON:
                event = lparam & 0xFFFF
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.on_left_click()
                    return 0
                if event == WM_RBUTTONUP:
                    self._show_popup_menu()
                    return 0
            elif msg == WM_HOTKEY:
                self.on_command(int(wparam))
                return 0
            elif msg == WM_USER_SYNC_HOTKEYS:
                self._sync_hotkeys_on_thread(hwnd)
                return 0
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                for hid in list(self._registered_hotkey_ids):
                    try:
                        user32.UnregisterHotKey(hwnd, hid)
                    except Exception:
                        pass
                self._registered_hotkey_ids.clear()
                nid = NOTIFYICONDATAW()
                nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
                nid.hWnd = hwnd
                nid.uID = 1
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                user32.PostQuitMessage(0)
                return 0
            return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

        self._wndproc_ref = WNDPROC(_wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = self._class_name
        user32.RegisterClassW(ctypes.byref(wc))

        self.hwnd = user32.CreateWindowExW(
            0, self._class_name, self._class_name, WS_POPUP,
            0, 0, 0, 0, None, None, hinst, None,
        )

        # Load custom icon or fall back to standard app icon
        hicon = 0
        if self.icon_path:
            hicon = user32.LoadImageW(
                None, self.icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE
            )
        if not hicon:
            hicon = user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION
        self.hicon = hicon

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self.hicon
        nid.szTip = self.tooltip
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._sync_hotkeys_on_thread(self.hwnd)
        self._started.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
