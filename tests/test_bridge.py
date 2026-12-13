"""Comprehensive unit and end-to-end tests for GTA6 ViceTouch Lite."""

from __future__ import annotations

import asyncio
import base64
import ctypes
import json
import os
import re
import struct
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path
from typing import Dict, Optional

from server.app import DEFAULT_CONFIG_PATH, ROOT_DIR, Gta6ViceTouchLiteApp
from server.auth import COOKIE_NAME, PairingAuthManager
from server.keymap import KEY_MAP, is_valid_token, load_and_validate_config
from server.media_pipeline import MediaPipelineConfig, MediaPipelineManager
from server.trusted_device import Device, RouteCheck
from server.win_input import INPUT, InputStateManager, SimulationBackend
from server.ws_http import OP_CLOSE, OP_PING, OP_PONG, OP_TEXT, compute_ws_accept


class MemoryStreamWriter:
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
        if name == "sockname":
            return ("100.72.140.74", 8765)
        if name == "peername":
            return self._peername
        return default


def open_in_memory_connection(app: Gta6ViceTouchLiteApp):
    c2s_reader = asyncio.StreamReader()
    s2c_reader = asyncio.StreamReader()
    client_writer = MemoryStreamWriter(c2s_reader, peername=("100.82.53.40", 60001))
    server_writer = MemoryStreamWriter(s2c_reader, peername=("100.82.53.40", 60001))
    server_task = asyncio.create_task(app.server._handle_client(c2s_reader, server_writer))
    return s2c_reader, client_writer, server_task


def encode_masked_client_frame(opcode: int, payload: bytes) -> bytes:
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


async def http_request(
    app: Gta6ViceTouchLiteApp,
    method: str,
    path: str,
    body: bytes = b"",
    headers: Optional[Dict[str, str]] = None,
):
    reader, writer, server_task = open_in_memory_connection(app)
    hdrs = {"Host": "100.72.140.74:8765", "Connection": "close"}
    if body:
        hdrs["Content-Length"] = str(len(body))
    if headers:
        hdrs.update(headers)
    req_head = f"{method} {path} HTTP/1.1\r\n" + "\r\n".join(f"{k}: {v}" for k, v in hdrs.items()) + "\r\n\r\n"
    writer.write(req_head.encode("ascii") + body)
    await writer.drain()
    raw = await asyncio.wait_for(reader.read(), timeout=3.0)
    writer.close()
    await server_task
    head_bytes, _, resp_body = raw.partition(b"\r\n\r\n")
    lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(lines[0].split(" ")[1])
    resp_headers: Dict[str, str] = {}
    cookies = []
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            lk = k.strip().lower()
            if lk == "set-cookie":
                cookies.append(v.strip())
            else:
                resp_headers[lk] = v.strip()
    return status_code, resp_headers, cookies, resp_body


async def ws_connect(app: Gta6ViceTouchLiteApp, path: str, cookie: str = "", origin: str = ""):
    reader, writer, server_task = open_in_memory_connection(app)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    cookie_line = f"Cookie: {cookie}\r\n" if cookie else ""
    origin_line = f"Origin: {origin}\r\n" if origin else ""
    req = (
        f"GET {path} HTTP/1.1\r\n"
        "Host: 100.72.140.74:8765\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"{cookie_line}"
        f"{origin_line}"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    writer.write(req.encode("ascii"))
    await writer.drain()
    raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3.0)
    head_text = raw_head.decode("iso-8859-1")
    status = int(head_text.split("\r\n")[0].split(" ")[1])
    return status, head_text, key, reader, writer, server_task


class TestCoreAndPipeline(unittest.TestCase):
    def test_45_actions_and_win32_abi(self):
        data, errors = load_and_validate_config(DEFAULT_CONFIG_PATH)
        self.assertEqual(errors, [])
        self.assertEqual(sum(len(m["actions"]) for m in data["modes"]), 45)
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)
        for arrow in ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"):
            self.assertTrue(KEY_MAP[arrow].extended)

    def test_ffmpeg_and_mediamtx_generation(self):
        cfg = MediaPipelineConfig(
            target_exe="larp.exe",
            width=1280,
            height=720,
            capture_max_fps=60,
            output_fps=30,
            bitrate="4M",
            preset="p2",
            tune="ull",
            gop=30,
            webrtc_media_port=8189,
        )
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mgr = MediaPipelineManager(
            root_dir=Path(tmp.name),
            advertise_ips=["100.72.140.74", "192.168.1.50"],
            config=cfg,
            ffmpeg_bin="ffmpeg.exe",
            force_simulate=True,
        )
        cmd = mgr.build_ffmpeg_command("window")
        joined = " ".join(cmd)
        self.assertIn(r"gfxcapture=window_exe=(?i)^larp\\.exe$:max_framerate=60:width=1280:height=720", joined)
        self.assertNotIn("hwdownload", joined)
        self.assertNotIn("monitor_idx", joined)
        with self.assertRaises(ValueError):
            mgr.build_ffmpeg_command("monitor")
        self.assertIn("-filter_complex", cmd)
        self.assertIn("-flush_packets 1", joined)
        self.assertIn("-rc-lookahead 0", joined)
        self.assertIn("-c:v h264_nvenc", joined)
        self.assertIn("-preset p2 -tune ull", joined)
        self.assertIn("-b:v 4M", joined)
        self.assertIn("-bf 0 -g 30 -zerolatency 1", joined)
        self.assertIn("rtsp://127.0.0.1:8554/gta6", joined)

        yml_path = mgr.write_mediamtx_config()
        yml = yml_path.read_text(encoding="utf-8")
        self.assertIn("moq: no", yml)
        self.assertIn("rtspAddress: 127.0.0.1:8554", yml)
        self.assertIn("webrtcAddress: 127.0.0.1:8889", yml)
        self.assertIn("webrtcLocalUDPAddress: :8189", yml)
        self.assertIn("webrtcLocalTCPAddress: :8189", yml)
        self.assertIn("100.72.140.74", yml)

    def test_one_time_pairing_and_replace(self):
        auth = PairingAuthManager()
        old = auth.pairing_code
        ok, _, first = auth.verify_and_issue_session(old, "tablet")
        self.assertTrue(ok)
        self.assertFalse(auth.verify_and_issue_session(old, "tablet")[0])
        first_cookie = {"cookie": f"{COOKIE_NAME}={first}"}
        self.assertTrue(auth.is_authenticated(first_cookie, "tablet"))
        self.assertTrue(auth.verify_and_issue_session(auth.pairing_code, "tablet")[0])
        self.assertFalse(auth.is_authenticated(first_cookie, "tablet"))

    def test_focus_needs_exact_process_name(self):
        from server.focus_guard import FocusGuard
        f = FocusGuard(force_simulate=True)
        f.force_simulate = False
        with patch.object(f, "_query_win32_foreground", return_value=("larp-other.exe", "")):
            self.assertFalse(f.check().focused)

    def test_pairing_rate_limit(self):
        auth = PairingAuthManager(pairing_code="123456", max_attempts_per_min=3)
        for _ in range(3):
            ok, _, tok = auth.verify_and_issue_session("000000", "100.82.53.40")
            self.assertFalse(ok)
            self.assertIsNone(tok)
        ok, msg, _ = auth.verify_and_issue_session("123456", "100.82.53.40")
        self.assertFalse(ok)
        self.assertIn("过多", msg)

    def test_frontend_tokens_valid(self):
        html_text = (ROOT_DIR / "web" / "index.html").read_text(encoding="utf-8")
        for m in re.finditer(r'data-drawer-key="([^"]+)"', html_text):
            self.assertTrue(is_valid_token(m.group(1)))


class TestLiteEndToEnd(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = patch("server.app.ROOT_DIR", Path(self.tmp.name))
        root.start()
        self.addCleanup(root.stop)
        self.app = Gta6ViceTouchLiteApp(
            force_simulate=True,
            pairing_code="654321",
            watchdog_timeout=0.7,
        )
        self.app._watchdog_task = asyncio.create_task(self.app._background_monitor())

    async def asyncTearDown(self):
        await self.app.stop()

    async def _pair_cookie(self) -> str:
        code, _, cookies, body = await http_request(
            self.app,
            "POST",
            "/api/auth/pair",
            json.dumps({"code": "654321"}).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(code, 200, body)
        self.assertTrue(cookies)
        self.assertIn("HttpOnly", cookies[0])
        return cookies[0].split(";", 1)[0]

    def _set_tablet(self):
        self.app.server.bound_port = 8765
        self.app.device = Device("100.82.53.40", "100.72.140.74", "test-id", "31", "mock")
        self.app.route = RouteCheck(self.app.device)
        self.tablet_headers = {"Origin": "http://100.72.140.74:8765", "X-ViceTouch": "device"}

    def test_tablet_identity_and_route(self):
        self._set_tablet()
        p = {"UserID": 31, "ID": "test-id", "TailscaleIPs": ["100.82.53.40"],
             "Online": True, "Active": True, "CurAddr": "192.0.2.33:12345", "Relay": "region"}
        status = {"BackendState": "Running", "Self": {"UserID": 31, "Online": True,
                  "TailscaleIPs": ["100.72.140.74"]}, "Peer": {"abc": p}}
        classify = self.app.device.classify
        self.assertEqual(classify(status), "direct")
        for delta in ({"ID":"lookalike"}, {"UserID":32}, {"Online":False},
                      {"Expired":True}, {"TailscaleIPs":["100.82.53.41"]},
                      {"Active":False}, {"CurAddr":""}, {"PeerRelay":"relay"}):
            with self.subTest(delta=delta):
                self.assertNotEqual(classify({**status, "Peer":{"abc":{**p, **delta}}}), "direct")

    async def test_tablet_status_trailing_slash_is_public_but_not_a_login(self):
        self._set_tablet()
        with patch.object(Device, "local_status", return_value="relay"):
            code, _, cookies, body = await http_request(self.app, "GET", "/api/auth/status/")
            self.assertEqual((code, cookies), (200, []))
            self.assertEqual(json.loads(body)["deviceRoute"], "relay")
            self.assertFalse(json.loads(body)["authenticated"])

    async def test_tablet_waits_without_loading_controller_until_direct(self):
        self._set_tablet()
        with patch.object(Device, "local_status", return_value="relay") as read:
            for path in ("/?v=2", "/index.html", "/"):
                with self.subTest(path=path):
                    code, headers, cookies, body = await http_request(self.app, "GET", path)
                    self.assertEqual((code, cookies), (200, []))
                    self.assertEqual(headers["cache-control"], "no-store")
                    self.assertIn("中继", body.decode())
                    self.assertIn(b'href="/"', body)
                    self.assertNotIn(b"/app.js", body)
                    self.assertNotIn(b"pinCard", body)
            self.assertFalse(self.app.media.status()["active"])
            read.return_value = "direct"
            code, _, cookies, body = await http_request(self.app, "GET", "/")
            self.assertEqual((code, cookies), (200, []))
            self.assertIn(b"/app.js", body)

    async def test_tablet_browser_can_retry_from_protected_or_unknown_link(self):
        self._set_tablet()
        for path, expected in (("/api/info", 401), ("/%EF%BC%9Fv=2", 404)):
            code, headers, cookies, body = await http_request(
                self.app, "GET", path, headers={"Accept": "text/html,application/xhtml+xml"})
            self.assertEqual((code, cookies), (expected, []))
            self.assertTrue(headers["content-type"].startswith("text/html"))
            self.assertIn(b'href="/"', body)
            self.assertNotIn("配对码", body.decode())
        with patch.object(Device, "local_status", return_value="pending"):
            code, _, cookies, body = await http_request(self.app, "HEAD", "/?v=2")
            self.assertEqual((code, cookies, body), (200, [], b""))

    async def test_only_tablet_gets_wait_page_on_relay(self):
        self._set_tablet()
        self.app.device = Device("100.82.53.41", "100.72.140.74", "other", "31", "mock")
        code, _, cookies, body = await http_request(
            self.app, "GET", "/?v=2", headers={"X-Forwarded-For":"100.82.53.41"})
        self.assertEqual((code, cookies), (200, []))
        self.assertIn(b"/app.js", body)
        code, _, _, body = await http_request(self.app, "GET", "/api/auth/status")
        self.assertNotIn("deviceRoute", json.loads(body))
        self.assertFalse(json.loads(body)["authenticated"])

    async def test_tablet_bad_link_and_protected_resources_do_not_request_pin(self):
        self._set_tablet()
        for path, expected in (("/missing", 404), ("/api/info", 401), ("/api/keymap", 401),
                               ("/config/GTA6-LarpCity-Classic.json", 401)):
            with self.subTest(path=path):
                code, _, cookies, body = await http_request(self.app, "GET", path)
                self.assertEqual((code, cookies), (expected, []))
                self.assertNotIn("配对码", body.decode())
                self.assertIn("/", body.decode())
        code, _, _, _ = await http_request(self.app, "GET", "/", headers={"Host":"other.invalid"})
        self.assertEqual(code, 403)

    async def test_tablet_reject_forwarding_relay_wrong_origin_and_cookie_reuse(self):
        self._set_tablet()
        hdrs = self.tablet_headers
        with patch.object(Device, "local_status", return_value="relay"):
            status, _, _, body = await http_request(self.app, "GET", "/api/auth/status")
            self.assertEqual(json.loads(body)["deviceRoute"], "relay")
            for path in ("/api/auth/device", "/api/auth/pair"):
                status, _, cookies, _ = await http_request(self.app, "POST", path,
                                                           b'{"code":"654321"}', hdrs)
                self.assertEqual((status,cookies), (403,[]))
            self.assertFalse(self.app.media.status()["active"])
        with patch.object(Device, "local_status", return_value="direct"):
            for headers in ({}, {"Origin":hdrs["Origin"]}, {**hdrs,"Origin":"http://other.invalid"},
                            {**hdrs,"Host":"other.invalid","Origin":"http://other.invalid"}):
                code, *_ = await http_request(self.app, "POST", "/api/auth/device", headers=headers)
                self.assertGreaterEqual(code,400)
            self.app.device = Device("100.82.53.41", "100.72.140.74", "abc", "31", "mock")
            code, _, cookies, _ = await http_request(self.app, "POST", "/api/auth/device",
                headers={**hdrs,"X-Forwarded-For":"100.82.53.41"})
            self.assertEqual((code,cookies),(401,[]))

    async def test_tablet_auto_session_wheel_and_relay_cutoff(self):
        self._set_tablet()
        hdrs = self.tablet_headers
        with patch.object(Device, "local_status", return_value="direct") as read:
            code, _, cookies, _ = await http_request(self.app, "POST", "/api/auth/device", headers=hdrs)
            self.assertEqual(code,200)
            cookie = cookies[0].split(";",1)[0]
            self.assertFalse(self.app.auth.is_authenticated({"cookie":cookie}, "100.82.53.41"))
            self.assertEqual(self.app.auth.pairing_code,"654321")
            status, _, _, r, w, task = await ws_connect(self.app, "/ws/input", cookie, hdrs["Origin"])
            self.assertEqual(status,101)
            await read_server_frame(r)
            for data in (b'{"t":"wh","d":-1}', b'{"t":"kd","c":"KeyW"}'):
                w.write(encode_masked_client_frame(OP_TEXT, data))
            _, ack = await read_server_frame(r)
            self.assertEqual(json.loads(ack)["t"], "input_ok")
            await asyncio.sleep(0.05)
            self.assertTrue(self.app.input_state.has_active_inputs)
            self.assertTrue(any(e.kind == "wheel" and e.detail["steps"] == -1
                                for e in self.app.backend.events))
            self.app.media._active = True
            read.return_value = "relay"
            op, close = await read_server_frame(r)
            self.assertEqual((op,int.from_bytes(close[:2],"big")), (OP_CLOSE,4004))
            w.close()
            await asyncio.wait_for(task, 2)
            self.assertIsNone(self.app.active_ws)
            self.assertFalse(self.app.input_state.has_active_inputs)
            self.assertFalse(self.app.media.status()["active"])
            status, *_ = await http_request(self.app,"POST","/api/webrtc/whep",
                                            b"test", {**hdrs, "Cookie":cookie})
            self.assertEqual(status,403)
            status, _, _, _, w, task = await ws_connect(self.app,"/ws/input",cookie,hdrs["Origin"])
            self.assertEqual(status,401)
            w.close()
            await task

    async def test_auth_protects_api_whep_and_ws(self):
        # Unauthenticated requests must be rejected
        for method, path in [
            ("GET", "/api/info"),
            ("GET", "/api/keymap"),
            ("POST", "/api/webrtc/whep"),
            ("GET", "/config/GTA6-LarpCity-Classic.json"),
        ]:
            code, _, _, _ = await http_request(self.app, method, path)
            self.assertEqual(code, 401, f"{method} {path} should require auth")

        # Unauthenticated WebSocket upgrade must be rejected with 401
        status, _, _, _, writer, task = await ws_connect(self.app, "/ws/input")
        self.assertEqual(status, 401)
        writer.close()
        await task

        # Pair with 6-digit PIN -> cookie unlocks everything
        cookie = await self._pair_cookie()
        code, _, _, body = await http_request(self.app, "GET", "/api/info", headers={"Cookie": cookie})
        self.assertEqual(code, 200)
        info = json.loads(body.decode("utf-8"))
        self.assertEqual(info["app"], "GTA6 ViceTouch Lite")
        self.assertTrue(info["focus"]["guardEnabled"])

        # Path traversal still blocked even when authenticated
        code, _, _, _ = await http_request(
            self.app, "GET", "/config/../server/app.py", headers={"Cookie": cookie}
        )
        self.assertEqual(code, 404)

    async def test_focus_guard_blocks_and_releases_keys(self):
        cookie = await self._pair_cookie()
        status, head, key, reader, writer, task = await ws_connect(self.app, "/ws/input", cookie=cookie)
        self.assertEqual(status, 101)
        self.assertIn(f"Sec-WebSocket-Accept: {compute_ws_accept(key)}", head)

        op, raw = await read_server_frame(reader)
        self.assertEqual(op, OP_TEXT)
        self.assertEqual(json.loads(raw.decode("utf-8"))["t"], "hello")

        # Focused on larp.exe -> key press works
        writer.write(encode_masked_client_frame(OP_TEXT, json.dumps({"t": "kd", "c": "KeyW"}).encode("utf-8")))
        await writer.drain()
        await asyncio.sleep(0.06)
        self.assertEqual(self.app.input_state.pressed_keys, {"KeyW"})

        _, raw = await read_server_frame(reader)
        self.assertEqual(json.loads(raw)["t"], "input_ok")

        # Simulate alt-tabbing to explorer.exe -> Focus Guard must release KeyW and notify client!
        self.app.focus_guard.set_simulated_focus(False, "explorer.exe", "Desktop")
        op, raw = await read_server_frame(reader)
        focus_msg = json.loads(raw.decode("utf-8"))
        self.assertEqual(focus_msg["t"], "focus")
        self.assertFalse(focus_msg["focused"])
        self.assertFalse(self.app.input_state.has_active_inputs)

        # Further inputs while unfocused must be ignored
        writer.write(encode_masked_client_frame(OP_TEXT, json.dumps({"t": "kd", "c": "KeyF"}).encode("utf-8")))
        await writer.drain()
        await asyncio.sleep(0.06)
        self.assertFalse(self.app.input_state.has_active_inputs)

        # Request focus_game -> refocuses larp.exe
        writer.write(encode_masked_client_frame(OP_TEXT, json.dumps({"t": "focus_game"}).encode("utf-8")))
        await writer.drain()
        op, raw = await read_server_frame(reader)
        refocus_msg = json.loads(raw.decode("utf-8"))
        self.assertTrue(refocus_msg["focused"])

        writer.close()
        await task

    async def test_cancel_chord_before_trigger(self):
        b = SimulationBackend()
        state = InputStateManager(b)
        task = asyncio.create_task(state.chord(["Tab", "KeyQ"]))
        await asyncio.sleep(0)
        self.assertEqual(state.pressed_keys, {"Tab"})
        state.release_all("interruption")
        await task
        self.assertFalse(state.has_active_inputs)
        self.assertNotIn("KeyQ", [ev.detail["code"] for ev in b.events])

    async def test_control_disconnect_cancels_scheduled_input(self):
        cookie = await self._pair_cookie()
        _, _, _, reader, writer, task = await ws_connect(self.app, "/ws/input", cookie)
        await read_server_frame(reader)
        writer.write(encode_masked_client_frame(OP_TEXT, b'{"t":"ch","k":["Tab","KeyQ"]}'))
        writer.close()
        await task
        await asyncio.sleep(0.06)
        self.assertFalse(self.app.input_state.has_active_inputs)
        self.assertFalse(any(e.detail.get("code") == "KeyQ" for e in self.app.backend.events))

    async def test_origin_mismatch(self):
        code, *_ = await http_request(self.app, "POST", "/api/auth/pair", b"{}",
                                      headers={"Origin": "https://invalid.example"})
        self.assertEqual(code, 403)

    async def test_single_controller_lease_and_watchdog(self):
        cookie = await self._pair_cookie()
        st1, _, _, r1, w1, t1 = await ws_connect(self.app, "/ws/input", cookie=cookie)
        self.assertEqual(st1, 101)
        await read_server_frame(r1)  # hello

        w1.write(encode_masked_client_frame(OP_TEXT, json.dumps({"t": "kd", "c": "KeyW"}).encode("utf-8")))
        await w1.drain()
        await asyncio.sleep(0.05)
        self.assertEqual(self.app.input_state.pressed_keys, {"KeyW"})

        # Second client takes over -> releases old client's KeyW cleanly
        st2, _, _, r2, w2, t2 = await ws_connect(self.app, "/ws/input", cookie=cookie)
        self.assertEqual(st2, 101)
        await read_server_frame(r2)  # hello
        self.assertFalse(self.app.input_state.has_active_inputs)
        w1.close()
        await t1

        # Hold KeyD on client 2 and let watchdog expire
        w2.write(encode_masked_client_frame(OP_TEXT, json.dumps({"t": "kd", "c": "KeyD"}).encode("utf-8")))
        await w2.drain()
        await asyncio.sleep(0.05)
        self.assertEqual(self.app.input_state.pressed_keys, {"KeyD"})
        await asyncio.sleep(1.1)
        self.assertFalse(self.app.input_state.has_active_inputs)

        w2.write(encode_masked_client_frame(OP_CLOSE, b""))
        await w2.drain()
        w2.close()
        await t2


if __name__ == "__main__":
    unittest.main(verbosity=2)
