"""KeyboardEvent.code to Windows VK + Hardware ScanCode (Set 1) mapping and config validator."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, Tuple


@dataclass(frozen=True)
class KeySpec:
    vk: int
    scancode: int
    extended: bool = False


# Complete Windows Virtual-Key + Set-1 Hardware ScanCode map for KeyboardEvent.code
KEY_MAP: Dict[str, KeySpec] = {
    # Letters
    "KeyA": KeySpec(0x41, 0x1E),
    "KeyB": KeySpec(0x42, 0x30),
    "KeyC": KeySpec(0x43, 0x2E),
    "KeyD": KeySpec(0x44, 0x20),
    "KeyE": KeySpec(0x45, 0x12),
    "KeyF": KeySpec(0x46, 0x21),
    "KeyG": KeySpec(0x47, 0x22),
    "KeyH": KeySpec(0x48, 0x23),
    "KeyI": KeySpec(0x49, 0x17),
    "KeyJ": KeySpec(0x4A, 0x24),
    "KeyK": KeySpec(0x4B, 0x25),
    "KeyL": KeySpec(0x4C, 0x26),
    "KeyM": KeySpec(0x4D, 0x32),
    "KeyN": KeySpec(0x4E, 0x31),
    "KeyO": KeySpec(0x4F, 0x18),
    "KeyP": KeySpec(0x50, 0x19),
    "KeyQ": KeySpec(0x51, 0x10),
    "KeyR": KeySpec(0x52, 0x13),
    "KeyS": KeySpec(0x53, 0x1F),
    "KeyT": KeySpec(0x54, 0x14),
    "KeyU": KeySpec(0x55, 0x16),
    "KeyV": KeySpec(0x56, 0x2F),
    "KeyW": KeySpec(0x57, 0x11),
    "KeyX": KeySpec(0x58, 0x2D),
    "KeyY": KeySpec(0x59, 0x15),
    "KeyZ": KeySpec(0x5A, 0x2C),
    # Top row digits
    "Digit1": KeySpec(0x31, 0x02),
    "Digit2": KeySpec(0x32, 0x03),
    "Digit3": KeySpec(0x33, 0x04),
    "Digit4": KeySpec(0x34, 0x05),
    "Digit5": KeySpec(0x35, 0x06),
    "Digit6": KeySpec(0x36, 0x07),
    "Digit7": KeySpec(0x37, 0x08),
    "Digit8": KeySpec(0x38, 0x09),
    "Digit9": KeySpec(0x39, 0x0A),
    "Digit0": KeySpec(0x30, 0x0B),
    # Core action & modifier keys
    "Escape": KeySpec(0x1B, 0x01),
    "Backspace": KeySpec(0x08, 0x0E),
    "Tab": KeySpec(0x09, 0x0F),
    "Enter": KeySpec(0x0D, 0x1C),
    "Space": KeySpec(0x20, 0x39),
    "CapsLock": KeySpec(0x14, 0x3A),
    "ShiftLeft": KeySpec(0xA0, 0x2A),
    "ShiftRight": KeySpec(0xA1, 0x36),
    "ControlLeft": KeySpec(0xA2, 0x1D),
    "ControlRight": KeySpec(0xA3, 0x1D, extended=True),
    "AltLeft": KeySpec(0xA4, 0x38),
    "AltRight": KeySpec(0xA5, 0x38, extended=True),
    # Punctuation / Misc
    "Minus": KeySpec(0xBD, 0x0C),
    "Equal": KeySpec(0xBB, 0x0D),
    "BracketLeft": KeySpec(0xDB, 0x1A),
    "BracketRight": KeySpec(0xDD, 0x1B),
    "Backslash": KeySpec(0xDC, 0x2B),
    "Semicolon": KeySpec(0xBA, 0x27),
    "Quote": KeySpec(0xDE, 0x28),
    "Backquote": KeySpec(0xC0, 0x29),
    "Comma": KeySpec(0xBC, 0x33),
    "Period": KeySpec(0xBE, 0x34),
    "Slash": KeySpec(0xBF, 0x35),
    # Function keys
    "F1": KeySpec(0x70, 0x3B),
    "F2": KeySpec(0x71, 0x3C),
    "F3": KeySpec(0x72, 0x3D),
    "F4": KeySpec(0x73, 0x3E),
    "F5": KeySpec(0x74, 0x3F),
    "F6": KeySpec(0x75, 0x40),
    "F7": KeySpec(0x76, 0x41),
    "F8": KeySpec(0x77, 0x42),
    "F9": KeySpec(0x78, 0x43),
    "F10": KeySpec(0x79, 0x44),
    "F11": KeySpec(0x7A, 0x57),
    "F12": KeySpec(0x7B, 0x58),
    # Navigation (extended scan codes)
    "Insert": KeySpec(0x2D, 0x52, extended=True),
    "Delete": KeySpec(0x2E, 0x53, extended=True),
    "Home": KeySpec(0x24, 0x47, extended=True),
    "End": KeySpec(0x23, 0x4F, extended=True),
    "PageUp": KeySpec(0x21, 0x49, extended=True),
    "PageDown": KeySpec(0x22, 0x51, extended=True),
    "ArrowUp": KeySpec(0x26, 0x48, extended=True),
    "ArrowLeft": KeySpec(0x25, 0x4B, extended=True),
    "ArrowDown": KeySpec(0x28, 0x50, extended=True),
    "ArrowRight": KeySpec(0x27, 0x4D, extended=True),
    # Numpad
    "NumLock": KeySpec(0x90, 0x45, extended=True),
    "NumpadDivide": KeySpec(0x6F, 0x35, extended=True),
    "NumpadMultiply": KeySpec(0x6A, 0x37),
    "NumpadSubtract": KeySpec(0x6D, 0x4A),
    "NumpadAdd": KeySpec(0x6B, 0x4E),
    "NumpadEnter": KeySpec(0x0D, 0x1C, extended=True),
    "NumpadDecimal": KeySpec(0x6E, 0x53),
    "Numpad0": KeySpec(0x60, 0x52),
    "Numpad1": KeySpec(0x61, 0x4F),
    "Numpad2": KeySpec(0x62, 0x50),
    "Numpad3": KeySpec(0x63, 0x51),
    "Numpad4": KeySpec(0x64, 0x4B),
    "Numpad5": KeySpec(0x65, 0x4C),
    "Numpad6": KeySpec(0x66, 0x4D),
    "Numpad7": KeySpec(0x67, 0x47),
    "Numpad8": KeySpec(0x68, 0x48),
    "Numpad9": KeySpec(0x69, 0x49),
}

MOUSE_BUTTONS: Set[str] = {
    "mouseLeft",
    "mouseRight",
    "mouseMiddle",
    "mouseBack",
    "mouseForward",
}

MOUSE_SPECIAL: Set[str] = {
    "mouseDelta",
    "wheelUp",
    "wheelDown",
}

ALL_POINTER_TOKENS: Set[str] = MOUSE_BUTTONS | MOUSE_SPECIAL


def is_valid_token(token: str) -> bool:
    return token in KEY_MAP or token in ALL_POINTER_TOKENS


def load_and_validate_config(config_path: Path) -> Tuple[dict, List[str]]:
    """Load GTA6 LarpCity JSON config and validate all input tokens."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    errors: List[str] = []

    modes = data.get("modes", [])
    if not isinstance(modes, list) or not modes:
        errors.append("Missing or empty 'modes' list")
        return data, errors

    for mode in modes:
        mode_id = mode.get("id", "<unknown>")
        for action in mode.get("actions", []):
            act_name = action.get("action", "<unknown>")
            for field in ("inputs", "alternatives"):
                groups = action.get(field, [])
                for group in groups:
                    for token in group:
                        if not is_valid_token(token):
                            errors.append(
                                f"Unmapped token '{token}' in {mode_id}.{act_name}.{field}"
                            )
    return data, errors
