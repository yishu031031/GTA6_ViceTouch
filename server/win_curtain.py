"""User-visible desktop privacy covers. All window operations run on one thread."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import time
import logging
from uuid import UUID

WS_POPUP = 0x80000000
EX_STYLE = 0x08000000 | 0x80000 | 0x80 | 0x20  # NOACTIVATE | LAYERED | TOOLWINDOW | TRANSPARENT
SWP_SHOWWINDOW, SWP_NOACTIVATE = 0x40, 0x10
WM_HOTKEY, HOTKEY_ID = 0x0312, 0x5631
CTRL_ALT_SHIFT_NOREPEAT, VK_F11 = 0x4007, 0x7A
BLACK_BRUSH = 4
WM_SYSCOMMAND, SC_MONITORPOWER, DISPLAY_OFF = 0x0112, 0xF170, 2
WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE = 0x0218, 0x8013
DISPLAY_STATUS = UUID("2b84c20e-ad23-4ddf-93db-05ffbd7efca5").bytes_le
log = logging.getLogger("gta6.privacy")


class _LastInput(c.Structure):
    _fields_ = [("size", w.UINT), ("tick", w.DWORD)]


class _WindowClass(c.Structure):
    _fields_ = [
        ("style", w.UINT), ("proc", c.c_void_p), ("class_extra", c.c_int),
        ("window_extra", c.c_int), ("instance", w.HINSTANCE), ("icon", w.HANDLE),
        ("cursor", w.HANDLE), ("background", w.HBRUSH),
        ("menu", w.LPCWSTR), ("name", w.LPCWSTR),
    ]


class _Message(w.MSG):
    _fields_ = [("private", w.DWORD)]


def _api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


def _check(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


class WinCurtain:
    """A click-through black surface per physical desktop rectangle, never activated."""

    def __init__(self):
        self.windows = {}
        self._registered = self._hotkey = False
        self._next_check = 0.0
        self._notify = None
        self._off_seen = False
        self._input_at_exit = None
        self._off_time = None
        self.name = "ViceTouchPrivacy_%x" % id(self)
        self.u = u = c.WinDLL("user32", use_last_error=True)
        k = c.WinDLL("kernel32", use_last_error=True)
        g = c.WinDLL("gdi32", use_last_error=True)
        self._instance = _api(k, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)(None)
        self._black = _api(g, "GetStockObject", w.HBRUSH, c.c_int)(BLACK_BRUSH)
        self._monitor_cb = c.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, c.POINTER(w.RECT), w.LPARAM)
        self._wndproc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)(self._on_message)
        _api(u, "DefWindowProcW", c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        _api(u, "RegisterPowerSettingNotification", w.HANDLE, w.HANDLE, c.c_void_p, w.DWORD)
        _api(u, "UnregisterPowerSettingNotification", w.BOOL, w.HANDLE)
        _api(u, "GetLastInputInfo", w.BOOL, c.POINTER(_LastInput))
        _api(u, "EnumDisplayMonitors", w.BOOL, w.HDC, c.c_void_p, self._monitor_cb, w.LPARAM)
        _api(u, "SetThreadDpiAwarenessContext", c.c_void_p, c.c_void_p)
        _api(u, "RegisterHotKey", w.BOOL, w.HWND, c.c_int, w.UINT, w.UINT)
        _api(u, "UnregisterHotKey", w.BOOL, w.HWND, c.c_int)
        _api(u, "RegisterClassW", w.ATOM, c.POINTER(_WindowClass))
        _api(u, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)
        _api(u, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
             c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p)
        _api(u, "SetLayeredWindowAttributes", w.BOOL, w.HWND, w.DWORD, c.c_ubyte, w.DWORD)
        _api(u, "SetWindowPos", w.BOOL, w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT)
        for fn in ("DestroyWindow", "UpdateWindow", "IsWindowVisible"):
            _api(u, fn, w.BOOL, w.HWND)
        _api(u, "PeekMessageW", w.BOOL, c.POINTER(_Message), w.HWND, w.UINT, w.UINT, w.UINT)
        _api(u, "DispatchMessageW", c.c_ssize_t, c.POINTER(_Message))

    def _on_message(self, hwnd, message, wp, lp):
        if message == WM_POWERBROADCAST and wp == PBT_POWERSETTINGCHANGE and lp:
            # POWERBROADCAST_SETTING starts with GUID, DWORD DataLength, DWORD Data.
            if (c.string_at(lp, 16) == DISPLAY_STATUS and c.c_uint32.from_address(lp + 16).value == 4
                    and c.c_uint32.from_address(lp + 20).value == 0):
                self._off_seen = True
            return 1
        return self.u.DefWindowProcW(hwnd, message, wp, lp)

    def _last_input(self):
        value = _LastInput(c.sizeof(_LastInput), 0)
        return value.tick if self.u.GetLastInputInfo(c.byref(value)) else None

    def request_display_off(self):
        """One system display-power request on our own window, never a PC sleep command."""
        hwnd = next(iter(self.windows.values()))
        self._input_at_exit = self._last_input()
        self._off_seen = False
        self._off_time = time.monotonic()
        guid = c.create_string_buffer(DISPLAY_STATUS)
        self._notify = self.u.RegisterPowerSettingNotification(hwnd, guid, 0)
        # DefWindowProc processes SC_MONITORPOWER for all monitors. Its return
        # value alone does not confirm the display state, so wait under cover.
        self.u.DefWindowProcW(hwnd, WM_SYSCOMMAND, SC_MONITORPOWER, DISPLAY_OFF)
        log.info("Requested display power off; awaiting Windows confirmation")

    def display_off_or_woken(self):
        if self._off_seen:
            log.info("Windows confirmed display off")
            return True
        current = self._last_input()
        if current is not None and self._input_at_exit is not None and current != self._input_at_exit:
            log.info("Input resumed after display power request")
            return True
        if self._off_time is not None and time.monotonic() - self._off_time > 4:
            log.warning("Display off not confirmed; retaining covers until input or emergency shortcut")
            self._off_time = None
        return False

    def cancel_power_watch(self):
        if self._notify:
            self.u.UnregisterPowerSettingNotification(self._notify)
            self._notify = None

    def rectangles(self):
        rects = set()

        @self._monitor_cb
        def collect(_monitor, _dc, rect, _data):
            r = rect.contents
            rects.add((r.left, r.top, r.right - r.left, r.bottom - r.top))
            return True

        _check(self.u.EnumDisplayMonitors(None, None, collect, 0))
        if not rects:
            raise RuntimeError("No active monitor")
        return rects

    def show(self):
        u = self.u
        _check(u.SetThreadDpiAwarenessContext(-4))  # Per-monitor DPI aware v2
        # If the emergency key is taken, leave the desktop visible and abort the session.
        _check(u.RegisterHotKey(None, HOTKEY_ID, CTRL_ALT_SHIFT_NOREPEAT, VK_F11))
        self._hotkey = True
        wc = _WindowClass(proc=c.cast(self._wndproc, c.c_void_p), instance=self._instance,
                          background=self._black, name=self.name)
        _check(u.RegisterClassW(c.byref(wc)))
        self._registered = True
        self._sync()

    def _sync(self):
        u = self.u
        rects = self.rectangles()
        for rect in rects:
            if rect not in self.windows:
                hwnd = _check(u.CreateWindowExW(EX_STYLE, self.name, "ViceTouch Privacy",
                                                WS_POPUP, *rect, None, None, self._instance, None))
                self.windows[rect] = hwnd
                _check(u.SetLayeredWindowAttributes(hwnd, 0, 255, 2))  # LWA_ALPHA
            hwnd = self.windows[rect]
            _check(u.SetWindowPos(hwnd, -1, *rect, SWP_SHOWWINDOW | SWP_NOACTIVATE))
            u.UpdateWindow(hwnd)
            _check(u.IsWindowVisible(hwnd))
        for rect in self.windows.keys() - rects:
            u.DestroyWindow(self.windows.pop(rect))
        self._next_check = time.monotonic() + 0.5

    def poll(self):
        msg = _Message()
        while self.u.PeekMessageW(c.byref(msg), None, 0, 0, 1):
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                return False
            self.u.DispatchMessageW(c.byref(msg))
        if time.monotonic() >= self._next_check:
            self._sync()
        return True

    def close(self):
        self.cancel_power_watch()
        for hwnd in self.windows.values():
            self.u.DestroyWindow(hwnd)
        self.windows.clear()
        if self._registered:
            self.u.UnregisterClassW(self.name, self._instance)
            self._registered = False
        if self._hotkey:
            self.u.UnregisterHotKey(None, HOTKEY_ID)
            self._hotkey = False
