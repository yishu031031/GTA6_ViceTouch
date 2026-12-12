"""Windows foreground game window focus guard (prevents accidental inputs outside GTA6)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

logger = logging.getLogger("gta6.focus")

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9


@dataclass(frozen=True)
class FocusStatus:
    focused: bool
    foreground_exe: str
    foreground_title: str
    guard_enabled: bool


class FocusGuard:
    """Checks whether the target game executable (e.g. larp.exe) owns the foreground window."""

    def __init__(
        self,
        target_exes: Optional[List[str]] = None,
        enabled: bool = True,
        force_simulate: bool = False,
    ) -> None:
        self.target_exes = [exe.lower() for exe in (target_exes or ["larp.exe"])]
        self.enabled = enabled
        self.force_simulate = force_simulate or (sys.platform != "win32")
        self._sim_focused = True
        self._sim_exe = self.target_exes[0] if self.target_exes else "larp.exe"
        self._sim_title = "GTA6 • LarpCity (Simulation)"

        if not self.force_simulate:
            self._user32 = ctypes.windll.user32
            self._kernel32 = ctypes.windll.kernel32
            from ctypes import wintypes as wt
            self._user32.GetForegroundWindow.restype = wt.HWND
            self._user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ctypes.POINTER(wt.DWORD))
            self._user32.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ctypes.c_int)
            self._kernel32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
            self._kernel32.OpenProcess.restype = wt.HANDLE
            self._kernel32.QueryFullProcessImageNameW.argtypes = (
                wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)
            )
            self._kernel32.CloseHandle.argtypes = (wt.HANDLE,)
            for f in (self._user32.IsWindowVisible, self._user32.IsIconic, self._user32.SetForegroundWindow):
                f.argtypes = (wt.HWND,)
            self._user32.ShowWindowAsync.argtypes = (wt.HWND, ctypes.c_int)
            self._user32.GetWindow.argtypes = (wt.HWND, wt.UINT)
            self._user32.GetWindow.restype = wt.HWND
        else:
            self._user32 = None
            self._kernel32 = None

    def set_simulated_focus(self, focused: bool, exe: str = "explorer.exe", title: str = "") -> None:
        self._sim_focused = focused
        self._sim_exe = exe
        self._sim_title = title

    def _query_win32_foreground(self) -> Tuple[str, str]:
        hwnd = self._user32.GetForegroundWindow()
        if not hwnd:
            return "", ""

        # Window title
        title_buf = ctypes.create_unicode_buffer(256)
        self._user32.GetWindowTextW(hwnd, title_buf, 256)
        title = title_buf.value

        # Process executable basename
        pid = ctypes.c_ulong(0)
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return "", title

        exe_name = ""
        hproc = self._kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if hproc:
            try:
                path_buf = ctypes.create_unicode_buffer(512)
                size = ctypes.c_ulong(512)
                if self._kernel32.QueryFullProcessImageNameW(
                    hproc, 0, path_buf, ctypes.byref(size)
                ):
                    exe_name = os.path.basename(path_buf.value).lower()
            finally:
                self._kernel32.CloseHandle(hproc)
        return exe_name, title

    def check(self) -> FocusStatus:
        if not self.enabled:
            return FocusStatus(
                focused=True,
                foreground_exe="",
                foreground_title="",
                guard_enabled=False,
            )
        if self.force_simulate:
            return FocusStatus(
                focused=self._sim_focused,
                foreground_exe=self._sim_exe,
                foreground_title=self._sim_title,
                guard_enabled=True,
            )
        try:
            exe, title = self._query_win32_foreground()
        except Exception as exc:
            logger.warning("Focus check error: %s", exc)
            return FocusStatus(False, "", "", True)

        matched = exe in self.target_exes
        return FocusStatus(
            focused=matched,
            foreground_exe=exe,
            foreground_title=title,
            guard_enabled=True,
        )

    def focus_game_window(self) -> bool:
        """Attempt to bring the target game window (e.g. larp.exe) to foreground."""
        if self.force_simulate:
            self._sim_focused = True
            self._sim_exe = self.target_exes[0] if self.target_exes else "larp.exe"
            return True

        found_hwnd = ctypes.c_void_p(0)
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

        def callback(hwnd, _lparam):
            if not self._user32.IsWindowVisible(hwnd) or self._user32.GetWindow(hwnd, 4):
                return True
            pid = ctypes.c_ulong(0)
            self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True
            hproc = self._kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if not hproc:
                return True
            try:
                path_buf = ctypes.create_unicode_buffer(512)
                size = ctypes.c_ulong(512)
                if self._kernel32.QueryFullProcessImageNameW(
                    hproc, 0, path_buf, ctypes.byref(size)
                ):
                    exe = os.path.basename(path_buf.value).lower()
                    if exe in self.target_exes:
                        found_hwnd.value = hwnd
                        return False
            finally:
                self._kernel32.CloseHandle(hproc)
            return True

        self._user32.EnumWindows(EnumWindowsProc(callback), 0)
        if not found_hwnd.value:
            return False

        try:
            if self.check().focused:
                return True
            if self._user32.IsIconic(found_hwnd.value):
                self._user32.ShowWindowAsync(found_hwnd.value, SW_RESTORE)
            # Activation across desktop threads can complete after the API returns.
            self._user32.SetForegroundWindow(found_hwnd.value)
            for _ in range(25):
                if self.check().focused:
                    return True
                time.sleep(0.03)
            return self.check().focused
        except Exception as exc:
            logger.warning("Failed focusing game window: %s", exc)
            return False
