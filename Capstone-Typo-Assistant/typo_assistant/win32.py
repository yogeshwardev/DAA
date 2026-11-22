"""Thin ctypes wrappers around the Win32 APIs the assistant needs."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
oleacc = ctypes.WinDLL("oleacc")
ole32 = ctypes.WinDLL("ole32")

ULONG_PTR = ctypes.c_size_t
INJECT_TAG = 0x54595041  # "TYPA": marks keystrokes we send ourselves

# ------------------------------------------------------------------ SendInput
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_BACK, VK_CONTROL, VK_LCONTROL, VK_RCONTROL = 0x08, 0x11, 0xA2, 0xA3
VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x12, 0x5B, 0x5C


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT


user32.MapVirtualKeyW.restype = wt.UINT


def _key(vk=0, scan=0, flags=0) -> INPUT:
    if vk and not scan:
        # Chromium/Electron apps (browsers, VS Code, WhatsApp) also look at the
        # hardware scan code; a zero scan code can make them ignore the key.
        scan = user32.MapVirtualKeyW(vk, 0)
    i = INPUT(type=INPUT_KEYBOARD)
    i.ki = KEYBDINPUT(vk, scan, flags, 0, INJECT_TAG)
    return i


def _send(events: list[INPUT]):
    if events:
        arr = (INPUT * len(events))(*events)
        user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def release_modifiers():
    """Release Ctrl/Alt/Win if held so injected text isn't read as shortcuts."""
    ev = [_key(vk, 0, KEYEVENTF_KEYUP)
          for vk in (VK_LCONTROL, VK_RCONTROL, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)
          if key_down(vk)]
    _send(ev)


def send_backspaces(n: int):
    ev = []
    for _ in range(n):
        ev += [_key(VK_BACK), _key(VK_BACK, 0, KEYEVENTF_KEYUP)]
    _send(ev)


def send_text(text: str):
    ev = []
    data = text.encode("utf-16-le")
    for j in range(0, len(data), 2):
        unit = int.from_bytes(data[j:j + 2], "little")
        ev += [_key(0, unit, KEYEVENTF_UNICODE),
               _key(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    _send(ev)


# ------------------------------------------------------------- caret location
class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hwndActive", wt.HWND),
                ("hwndFocus", wt.HWND), ("hwndCapture", wt.HWND),
                ("hwndMenuOwner", wt.HWND), ("hwndMoveSize", wt.HWND),
                ("hwndCaret", wt.HWND), ("rcCaret", wt.RECT)]


class VARIANT(ctypes.Structure):  # just enough for VT_I4 CHILDID_SELF
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                ("r3", ctypes.c_ushort), ("val", ctypes.c_longlong), ("pad", ctypes.c_longlong)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


IID_IAccessible = GUID(0x618736E0, 0x3C3D, 0x11CF,
                       (ctypes.c_ubyte * 8)(0x81, 0x0C, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71))
OBJID_CARET = 0xFFFFFFF8
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ctypes.POINTER(wt.DWORD))
user32.GetGUIThreadInfo.argtypes = (wt.DWORD, ctypes.POINTER(GUITHREADINFO))
user32.ClientToScreen.argtypes = (wt.HWND, ctypes.POINTER(wt.POINT))
oleacc.AccessibleObjectFromWindow.argtypes = (wt.HWND, wt.DWORD, ctypes.POINTER(GUID),
                                              ctypes.POINTER(ctypes.c_void_p))

_com_ready = set()


def _ensure_com():
    import threading
    tid = threading.get_ident()
    if tid not in _com_ready:
        ole32.CoInitialize(None)
        _com_ready.add(tid)


def _msaa_caret(hwnd) -> tuple[int, int, int, int] | None:
    """Caret rectangle via MSAA OBJID_CARET (works in Chrome, Edge, Firefox, Office)."""
    _ensure_com()
    ptr = ctypes.c_void_p()
    if oleacc.AccessibleObjectFromWindow(hwnd, OBJID_CARET, ctypes.byref(IID_IAccessible),
                                         ctypes.byref(ptr)) != 0 or not ptr.value:
        return None
    vtbl = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0],
                       ctypes.POINTER(ctypes.c_void_p))
    LONGP = ctypes.POINTER(ctypes.c_long)
    acc_location = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, LONGP, LONGP, LONGP,
                                      LONGP, VARIANT)(vtbl[22])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    x, y, w, h = ctypes.c_long(), ctypes.c_long(), ctypes.c_long(), ctypes.c_long()
    try:
        acc_location(ptr, ctypes.byref(x), ctypes.byref(y), ctypes.byref(w), ctypes.byref(h),
                     VARIANT(vt=3, val=0))
    except OSError:
        return None
    finally:
        release(ptr)
    if x.value == 0 and y.value == 0 and h.value == 0:
        return None
    return x.value, y.value, max(w.value, 1), max(h.value, 1)


def caret_rect() -> tuple[int, int, int, int] | None:
    """(x, y, w, h) of the text caret in screen coords, or None if unknown."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    gti = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndCaret:
        r = gti.rcCaret
        pt = wt.POINT(r.left, r.top)
        user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt))
        if r.bottom - r.top > 0:
            return pt.x, pt.y, max(r.right - r.left, 1), r.bottom - r.top
    target = gti.hwndFocus or hwnd
    try:
        return _msaa_caret(target) or (_msaa_caret(hwnd) if target != hwnd else None)
    except Exception:
        return None


def cursor_pos() -> tuple[int, int]:
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD)]


user32.MonitorFromPoint.argtypes = (wt.POINT, wt.DWORD)
user32.MonitorFromPoint.restype = wt.HANDLE
user32.GetMonitorInfoW.argtypes = (wt.HANDLE, ctypes.POINTER(MONITORINFO))


def work_area(x: int, y: int) -> tuple[int, int, int, int]:
    mon = user32.MonitorFromPoint(wt.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


# ------------------------------------------------------------- window helpers
def foreground_window() -> int:
    return user32.GetForegroundWindow() or 0


kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                                ctypes.POINTER(wt.DWORD))


def process_name(hwnd: int) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


GWL_EXSTYLE = -20
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x8, 0x80, 0x08000000
HWND_TOPMOST = -1
SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_NOSIZE, SWP_NOMOVE = 0x10, 0x40, 0x1, 0x2
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = (wt.HWND, ctypes.c_int)
user32.SetWindowLongPtrW.argtypes = (wt.HWND, ctypes.c_int, ctypes.c_ssize_t)
user32.SetWindowPos.argtypes = (wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, wt.UINT)
user32.GetAncestor.restype = wt.HWND
user32.GetAncestor.argtypes = (wt.HWND, wt.UINT)


def make_overlay(hwnd: int):
    """Turn a window into a topmost tool window that never takes focus."""
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE,
                             ex | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)


def show_no_activate(hwnd: int, x: int, y: int, w: int, h: int):
    user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)


def hide(hwnd: int):
    user32.ShowWindow(hwnd, 0)


def root_hwnd(child: int) -> int:
    return user32.GetAncestor(child, 2) or child  # GA_ROOT


def set_dpi_aware():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def single_instance(name: str):
    """Return a mutex handle, or None if another instance already holds it."""
    kernel32.CreateMutexW.restype = wt.HANDLE
    h = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return h
