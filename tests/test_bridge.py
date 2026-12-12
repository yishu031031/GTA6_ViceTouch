"""Comprehensive unit and end-to-end integration tests for GTA6 MatePad Virtual Controller."""

from __future__ import annotations

import asyncio
import base64
import ctypes
import json
import os
import re
import struct
import unittest

from server.app import DEFAULT_CONFIG_PATH, ROOT_DIR, Gta6BridgeApp
from server.keymap import KEY_MAP, is_valid_token, load_and_validate_config
from server.win_input import INPUT, InputStateManager, SimulationBackend
from server.ws_http import OP_CLOSE, OP_PING, OP_PONG, OP_TEXT, compute_ws_accept


class MemoryStreamWriter:
    """In-memory StreamWriter connected directly to a peer asyncio.StreamReader."""

    def __init__(self, peer_reader: asyncio.StreamReader, peername=("127.0.0.1", 55555)) -> None:
        self._peer_reader = peer_reader
        self._peername = peername
        self._closed = False

    def write(self, data: bytes) -> None:
        if not self._closed:
            self._peer_reader.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._peer_reader.feed_eof()

    async def wait_closed(self) -> None:
        await asyncio.sleep(0)

    def get_extra_info(self, name: str, default=None):
        if name == "peername":
            return self._peername
        return default


def open_in_memory_connection(app: Gta6BridgeApp):
    """Spawn a real server client coroutine connected via byte-exact in-memory streams."""
    c2s_reader = asyncio.StreamReader()
    s2c_reader = asyncio.StreamReader()
    client_writer = MemoryStreamWriter(c2s_reader, peername=("127.0.0.1", 60001))
    server_writer = MemoryStreamWriter(s2c_reader, peername=("127.0.0.1", 60001))
    server_task = asyncio.create_task(app.server._handle_client(c2s_reader, server_writer))
    return s2c_reader, client_writer, server_task


def encode_masked_client_frame(opcode: int, payload: bytes) -> bytes:
    """Build a valid RFC 6455 masked client->server WebSocket frame."""
    mask = os.urandom(4)
    header = bytearray([0x80 | (opcode & 0x0F)])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))
    header.extend(mask)
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    return bytes(header) + masked


async def read_server_frame(reader: asyncio.StreamReader):
    head = await asyncio.wait_for(reader.readexactly(2), timeout=3.0)
    opcode = head[0] & 0x0F
    length = head[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    payload = await reader.readexactly(length) if length else b""
    return opcode, payload


async def http_get(app: Gta6BridgeApp, path: str):
    reader, writer, server_task = open_in_memory_connection(app)
    req = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nConnection: close\r\n\r\n"
    writer.write(req.encode("ascii"))
    await writer.drain()
    raw = await asyncio.wait_for(reader.read(), timeout=3.0)
    writer.close()
    await server_task
    head_bytes, _, body = raw.partition(b"\r\n\r\n")
    status_line = head_bytes.decode("iso-8859-1").split("\r\n")[0]
    status_code = int(status_line.split(" ")[1])
    return status_code, body


async def ws_connect(app: Gta6BridgeApp, path: str):
    reader, writer, server_task = open_in_memory_connection(app)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = (
        f"GET {path} HTTP/1.1\r\n"
        "Host: 127.0.0.1:8765\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    writer.write(req.encode("ascii"))
    await writer.drain()
    raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3.0)
    head_text = raw_head.decode("iso-8859-1")
    assert "101 Switching Protocols" in head_text, head_text
    expected_accept = compute_ws_accept(key)
    assert f"Sec-WebSocket-Accept: {expected_accept}" in head_text
    return reader, writer, server_task


class TestKeymapAndInput(unittest.TestCase):
    def test_45_actions_all_mapped(self):
        data, errors = load_and_validate_config(DEFAULT_CONFIG_PATH)
        self.assertEqual(errors, [], f"Unmapped tokens found: {errors}")
        total_actions = sum(len(m["actions"]) for m in data["modes"])
        self.assertEqual(total_actions, 45)
        self.assertEqual([m["id"] for m in data["modes"]], ["onFoot", "vehicle", "common", "flight"])

    def test_extended_scan_codes(self):
        for arrow in ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"):
            self.assertTrue(KEY_MAP[arrow].extended, f"{arrow} must be extended scan code")
        self.assertFalse(KEY_MAP["KeyW"].extended)
        self.assertFalse(KEY_MAP["ShiftLeft"].extended)

    def test_win32_input_struct_size(self):
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)

    def test_frontend_tokens_are_valid(self):
        js_text = (ROOT_DIR / "web" / "app.js").read_text(encoding="utf-8")
        html_text = (ROOT_DIR / "web" / "index.html").read_text(encoding="utf-8")

        tokens = set()
        for m in re.finditer(r'token:\s*"([^"]+)"', js_text):
            tokens.add(m.group(1))
        for m in re.finditer(r'(?:up|down|left|right):\s*"([^"]+)"', js_text):
            tokens.add(m.group(1))
        for m in re.finditer(r'chord:\s*\[([^\]]+)\]', js_text):
            for t in re.findall(r'"([^"]+)"', m.group(1)):
                tokens.add(t)
        for m in re.finditer(r'data-(?:quick|drawer)-key="([^"]+)"', html_text):
            tokens.add(m.group(1))
        for m in re.finditer(r'data-drawer-chord="([^"]+)"', html_text):
            for t in m.group(1).split(","):
                tokens.add(t.strip())

        self.assertGreaterEqual(len(tokens), 28)
        for tok in tokens:
            self.assertTrue(is_valid_token(tok), f"Frontend uses invalid token: {tok}")

    def test_state_manager_and_subpixel_mouse(self):
        backend = SimulationBackend()
        mgr = InputStateManager(backend)

        # Sub-pixel mouse accumulation
        self.assertEqual(mgr.mouse_delta(0.4, -0.4), (0, 0))
        self.assertEqual(mgr.mouse_delta(0.4, -0.4), (0, 0))
        self.assertEqual(mgr.mouse_delta(0.4, -0.4), (1, -1))

        # Idempotent press & safety release
        mgr.key_down("KeyW")
        mgr.key_down("KeyW")
        mgr.mouse_down("mouseRight")
        mgr.mouse_down("mouseBack")
        self.assertEqual(mgr.pressed_keys, {"KeyW"})
        self.assertEqual(mgr.pressed_mouse, {"mouseRight", "mouseBack"})

        released = mgr.release_all("unit_test")
        self.assertEqual(released["keys"], ["KeyW"])
        self.assertEqual(released["mouse"], ["mouseBack", "mouseRight"])
        self.assertFalse(mgr.has_active_inputs)


class TestEndToEndServer(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = Gta6BridgeApp(force_simulate=True, watchdog_timeout=0.7)
        self.app._watchdog_task = asyncio.create_task(self.app._safety_watchdog())

    async def asyncTearDown(self):
        await self.app.stop()

    async def test_http_routes_and_security(self):
        code, body = await http_get(self.app, "/")
        self.assertEqual(code, 200)
        self.assertIn(b"GTA6 MatePad", body)

        code, body = await http_get(self.app, "/api/info")
        self.assertEqual(code, 200)
        info = json.loads(body.decode("utf-8"))
        self.assertEqual(info["inputBackend"], "simulation")
        self.assertEqual(info["configErrors"], [])

        code, body = await http_get(self.app, "/config/GTA6-LarpCity-Classic.json")
        self.assertEqual(code, 200)
        self.assertIn(b"LarpCity v1.3.1-rc.4", body)

        # Path traversal must be blocked
        code, _ = await http_get(self.app, "/config/../server/app.py")
        self.assertEqual(code, 404)

    async def test_ws_input_multitouch_and_disconnect_safety(self):
        reader, writer, server_task = await ws_connect(self.app, "/ws/input")

        op, raw = await read_server_frame(reader)
        self.assertEqual(op, OP_TEXT)
        hello = json.loads(raw.decode("utf-8"))
        self.assertEqual(hello["t"], "hello")

        messages = [
            {"t": "kd", "c": "KeyW"},
            {"t": "kd", "c": "KeyD"},
            {"t": "kd", "c": "ShiftLeft"},
            {"t": "md", "b": "mouseRight"},
            {"t": "mm", "dx": 14.5, "dy": -6.2},
            {"t": "wh", "d": 1},
            {"t": "ch", "k": ["Tab", "KeyQ"], "ms": 15},
            {"t": "ping", "ts": 1234.5},
        ]
        for msg in messages:
            writer.write(encode_masked_client_frame(OP_TEXT, json.dumps(msg).encode("utf-8")))
        await writer.drain()

        op, raw = await read_server_frame(reader)
        self.assertEqual(op, OP_TEXT)
        pong = json.loads(raw.decode("utf-8"))
        self.assertEqual(pong, {"t": "pong", "ts": 1234.5})

        await asyncio.sleep(0.08)
        self.assertEqual(self.app.input_state.pressed_keys, {"KeyW", "KeyD", "ShiftLeft"})
        self.assertEqual(self.app.input_state.pressed_mouse, {"mouseRight"})

        # Ping control frame must get Pong reply
        writer.write(encode_masked_client_frame(OP_PING, b"hi"))
        await writer.drain()
        op, payload = await read_server_frame(reader)
        self.assertEqual(op, OP_PONG)
        self.assertEqual(payload, b"hi")

        # Abruptly close socket while keys are STILL held -> safety release must fire!
        writer.close()
        await server_task
        self.assertFalse(self.app.input_state.has_active_inputs)

    async def test_watchdog_releases_stuck_keys(self):
        reader, writer, server_task = await ws_connect(self.app, "/ws/input")
        await read_server_frame(reader)  # hello

        writer.write(
            encode_masked_client_frame(OP_TEXT, json.dumps({"t": "kd", "c": "KeyW"}).encode("utf-8"))
        )
        await writer.drain()
        await asyncio.sleep(0.05)
        self.assertEqual(self.app.input_state.pressed_keys, {"KeyW"})

        # Wait past watchdog_timeout (0.7s) without activity
        await asyncio.sleep(1.15)
        self.assertFalse(self.app.input_state.has_active_inputs)

        writer.write(encode_masked_client_frame(OP_CLOSE, b""))
        await writer.drain()
        writer.close()
        await server_task

    async def test_ws_video_toggle_pure_controller_mode(self):
        reader, writer, server_task = await ws_connect(self.app, "/ws/video")
        op, raw = await read_server_frame(reader)
        self.assertEqual(op, OP_TEXT)
        st1 = json.loads(raw.decode("utf-8"))
        self.assertEqual(st1["t"], "vstatus")
        self.assertTrue(st1["enabled"])
        self.assertEqual(self.app.streamer.status()["subscribers"], 1)

        # Switch to Pure Controller Mode (disable video -> 0 capture overhead)
        cfg_msg = {"t": "cfg", "enabled": False, "fps": 45, "width": 1024, "quality": 60}
        writer.write(encode_masked_client_frame(OP_TEXT, json.dumps(cfg_msg).encode("utf-8")))
        await writer.drain()

        op, raw = await read_server_frame(reader)
        st2 = json.loads(raw.decode("utf-8"))
        self.assertEqual(st2["t"], "vstatus")
        self.assertFalse(st2["enabled"])
        self.assertEqual(st2["subscribers"], 0)
        self.assertEqual(st2["fps"], 45)
        self.assertEqual(st2["width"], 1024)

        writer.close()
        await server_task


if __name__ == "__main__":
    unittest.main(verbosity=2)
