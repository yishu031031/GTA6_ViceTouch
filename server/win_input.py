"""Windows SendInput backend (hardware scan codes + relative mouse) and safe state manager."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Dict, List, Optional, Set, Tuple

from .keymap import KEY_MAP, MOUSE_BUTTONS, KeySpec

logger = logging.getLogger("gta6.input")


class InputBackend:
    name: str = "abstract"

    def send_key(self, code: str, down: bool) -> bool:
        raise NotImplementedError

    def send_mouse_button(self, button: str, down: bool) -> bool:
        raise NotImplementedError

    def send_mouse_delta(self, dx: float, dy: float) -> Tuple[int, int]:
        raise NotImplementedError

    def send_wheel(self, steps: int) -> bool:
        raise NotImplementedError

    def click_screen_center(self) -> bool:
        raise NotImplementedError


@dataclass
class SimEvent:
    ts: float
    kind: str
    detail: dict


class SimulationBackend(InputBackend):
    """Cross-platform dry-run backend for macOS/Linux preview and automated testing."""

    name = "simulation"

    def __init__(self, max_events: int = 500) -> None:
        self.events: Deque[SimEvent] = deque(maxlen=max_events)
        self._rem_x = 0.0
        self._rem_y = 0.0

    def send_key(self, code: str, down: bool) -> bool:
        spec = KEY_MAP.get(code)
        if spec is None:
            return False
        self.events.append(
            SimEvent(
                time.monotonic(),
                "key",
                {
                    "code": code,
                    "down": down,
                    "vk": spec.vk,
                    "scancode": spec.scancode,
                    "extended": spec.extended,
                },
            )
        )
        return True

    def send_mouse_button(self, button: str, down: bool) -> bool:
        if button not in MOUSE_BUTTONS:
            return False
        self.events.append(
            SimEvent(time.monotonic(), "mouse_button", {"button": button, "down": down})
        )
        return True

    def send_mouse_delta(self, dx: float, dy: float) -> Tuple[int, int]:
        self._rem_x += dx
        self._rem_y += dy
        ix = int(self._rem_x)
        iy = int(self._rem_y)
        self._rem_x -= ix
        self._rem_y -= iy
        if ix != 0 or iy != 0:
            self.events.append(
                SimEvent(time.monotonic(), "mouse_delta", {"dx": ix, "dy": iy})
            )
        return ix, iy

    def send_wheel(self, steps: int) -> bool:
        if steps == 0:
            return False
        self.events.append(SimEvent(time.monotonic(), "wheel", {"steps": steps}))
        return True

    def click_screen_center(self) -> bool:
        self.events.append(SimEvent(time.monotonic(), "click_center", {}))
        return True


# ---------------------------------------------------------------------------
# Win32 SendInput implementation (64-bit & 32-bit safe)
# ---------------------------------------------------------------------------

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000

XBUTTON1 = 0x0001
XBUTTON2 = 0x0002
WHEEL_DELTA = 120

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint32),
        ("wParamL", ctypes.c_uint16),
        ("wParamH", ctypes.c_uint16),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("u", _INPUT_UNION),
    ]


class Win32SendInputBackend(InputBackend):
    """Native Windows SendInput injector using hardware scan codes and relative mouse."""

    name = "win32_sendinput"

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32SendInputBackend requires Windows")
        self._user32 = ctypes.windll.user32
        self._user32.SendInput.argtypes = (
            ctypes.c_uint,
            ctypes.POINTER(INPUT),
            ctypes.c_int,
        )
        self._user32.SendInput.restype = ctypes.c_uint
        # Make process DPI-aware so center clicks match physical pixels
        try:
            self._user32.SetProcessDPIAware()
        except Exception:
            pass
        self._rem_x = 0.0
        self._rem_y = 0.0
        self._lock = threading.Lock()

    def _dispatch(self, inp: INPUT) -> bool:
        with self._lock:
            sent = self._user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        return sent == 1

    def send_key(self, code: str, down: bool) -> bool:
        spec: Optional[KeySpec] = KEY_MAP.get(code)
        if spec is None:
            return False
        flags = KEYEVENTF_SCANCODE
        if spec.extended:
            flags |= KEYEVENTF_EXTENDEDKEY
        if not down:
            flags |= KEYEVENTF_KEYUP
        inp = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(
                wVk=0,
                wScan=spec.scancode,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            ),
        )
        return self._dispatch(inp)

    def send_mouse_button(self, button: str, down: bool) -> bool:
        flag_map = {
            "mouseLeft": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 0),
            "mouseRight": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, 0),
            "mouseMiddle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, 0),
            "mouseBack": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON1),
            "mouseForward": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON2),
        }
        entry = flag_map.get(button)
        if entry is None:
            return False
        down_flag, up_flag, mouse_data = entry
        inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=mouse_data,
                dwFlags=down_flag if down else up_flag,
                time=0,
                dwExtraInfo=0,
            ),
        )
        return self._dispatch(inp)

    def send_mouse_delta(self, dx: float, dy: float) -> Tuple[int, int]:
        self._rem_x += dx
        self._rem_y += dy
        ix = int(self._rem_x)
        iy = int(self._rem_y)
        self._rem_x -= ix
        self._rem_y -= iy
        if ix == 0 and iy == 0:
            return 0, 0
        inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=ix,
                dy=iy,
                mouseData=0,
                dwFlags=MOUSEEVENTF_MOVE,
                time=0,
                dwExtraInfo=0,
            ),
        )
        self._dispatch(inp)
        return ix, iy

    def send_wheel(self, steps: int) -> bool:
        if steps == 0:
            return False
        delta = int(steps * WHEEL_DELTA)
        # Convert signed 32-bit int to unsigned ulong for Win32 mouseData
        mouse_data = delta & 0xFFFFFFFF
        inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=mouse_data,
                dwFlags=MOUSEEVENTF_WHEEL,
                time=0,
                dwExtraInfo=0,
            ),
        )
        return self._dispatch(inp)

    def click_screen_center(self) -> bool:
        """Move cursor to center of primary screen and left-click to capture mouse in LarpCity."""
        move_inp = INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=32767,
                dy=32767,
                mouseData=0,
                dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE,
                time=0,
                dwExtraInfo=0,
            ),
        )
        # Send the entire click in one call; never sleep on the input event loop.
        from ctypes import wintypes as wt
        self._user32.WindowFromPoint.argtypes = (wt.POINT,)
        self._user32.WindowFromPoint.restype = wt.HWND
        center = wt.POINT(self._user32.GetSystemMetrics(0) // 2, self._user32.GetSystemMetrics(1) // 2)
        if self._user32.WindowFromPoint(center) != self._user32.GetForegroundWindow():
            return False
        inputs = (INPUT * 3)(
            move_inp, INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=MOUSEEVENTF_LEFTDOWN)),
            INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=MOUSEEVENTF_LEFTUP))
        )
        count = self._user32.SendInput(3, inputs, ctypes.sizeof(INPUT))
        if count == 2:
            self.send_mouse_button("mouseLeft", False)
        return count == 3


def create_default_backend(force_simulate: bool = False) -> InputBackend:
    if not force_simulate and sys.platform == "win32":
        return Win32SendInputBackend()
    return SimulationBackend()


class InputStateManager:
    """Tracks every pressed key & mouse button and guarantees clean safety release."""

    def __init__(self, backend: InputBackend) -> None:
        self.backend = backend
        self.pressed_keys: Set[str] = set()
        self.pressed_mouse: Set[str] = set()
        self.total_events: int = 0
        self.last_activity_ts: float = time.monotonic()
        self._generation = 0

    @property
    def has_active_inputs(self) -> bool:
        return bool(self.pressed_keys or self.pressed_mouse)

    def _touch(self) -> None:
        self.total_events += 1
        self.last_activity_ts = time.monotonic()

    def key_down(self, code: str) -> bool:
        if code not in KEY_MAP:
            return False
        self._touch()
        if code in self.pressed_keys:
            return True
        ok = self.backend.send_key(code, True)
        if ok:
            self.pressed_keys.add(code)
        return ok

    def key_up(self, code: str) -> bool:
        if code not in KEY_MAP:
            return False
        self._touch()
        if code not in self.pressed_keys:
            return True
        if not self.backend.send_key(code, False):
            return False
        self.pressed_keys.discard(code)
        return True

    def mouse_down(self, button: str) -> bool:
        if button not in MOUSE_BUTTONS:
            return False
        self._touch()
        if button in self.pressed_mouse:
            return True
        ok = self.backend.send_mouse_button(button, True)
        if ok:
            self.pressed_mouse.add(button)
        return ok

    def mouse_up(self, button: str) -> bool:
        if button not in MOUSE_BUTTONS:
            return False
        self._touch()
        if button not in self.pressed_mouse:
            return True
        if not self.backend.send_mouse_button(button, False):
            return False
        self.pressed_mouse.discard(button)
        return True

    def token_down(self, token: str) -> bool:
        if token in MOUSE_BUTTONS:
            return self.mouse_down(token)
        if token in KEY_MAP:
            return self.key_down(token)
        return False

    def token_up(self, token: str) -> bool:
        if token in MOUSE_BUTTONS:
            return self.mouse_up(token)
        if token in KEY_MAP:
            return self.key_up(token)
        return False

    def mouse_delta(self, dx: float, dy: float) -> Tuple[int, int]:
        # Clamp pathological spikes
        dx = max(-2000.0, min(2000.0, float(dx)))
        dy = max(-2000.0, min(2000.0, float(dy)))
        self._touch()
        return self.backend.send_mouse_delta(dx, dy)

    def wheel(self, steps: int) -> bool:
        steps = max(-10, min(10, int(steps)))
        if steps == 0:
            return False
        self._touch()
        return self.backend.send_wheel(steps)

    async def chord(self, tokens: List[str], hold_ms: int = 35,
                    allowed: Callable[[], bool] = lambda: True) -> bool:
        """Only release tokens acquired by this chord in this input generation."""
        gen = self._generation
        held: List[str] = []
        if not tokens or not all(t in KEY_MAP or t in MOUSE_BUTTONS for t in tokens):
            return False
        try:
            for index, tok in enumerate(tokens):
                if gen != self._generation or not allowed():
                    return False
                if tok not in self.pressed_keys and tok not in self.pressed_mouse:
                    if not self.token_down(tok):
                        return False
                    held.append(tok)
                if index < len(tokens) - 1:
                    await asyncio.sleep(0.018)
            await asyncio.sleep(max(0.01, min(0.25, hold_ms / 1000.0)))
            return gen == self._generation
        finally:
            if gen == self._generation:
                for tok in reversed(held):
                    self.token_up(tok)

    def click_center(self) -> bool:
        self._touch()
        return self.backend.click_screen_center()

    def release_all(self, reason: str = "manual") -> Dict[str, List[str]]:
        self._generation += 1
        released_keys = []
        released_mouse = []
        for code in sorted(self.pressed_keys):
            try:
                if self.backend.send_key(code, False):
                    self.pressed_keys.discard(code)
                    released_keys.append(code)
            except Exception as exc:
                logger.warning("Failed releasing key %s: %s", code, exc)
        for btn in sorted(self.pressed_mouse):
            try:
                if self.backend.send_mouse_button(btn, False):
                    self.pressed_mouse.discard(btn)
                    released_mouse.append(btn)
            except Exception as exc:
                logger.warning("Failed releasing mouse %s: %s", btn, exc)
        if released_keys or released_mouse:
            logger.info(
                "Safety release (%s): keys=%s mouse=%s",
                reason,
                released_keys,
                released_mouse,
            )
        return {"keys": released_keys, "mouse": released_mouse}
