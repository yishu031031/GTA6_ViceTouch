import asyncio
import json
import time
import unittest
from unittest.mock import patch

from server.privacy import PrivacyScreen
from server.trusted_device import Device, RouteCheck
from server.ws_http import OP_CLOSE, OP_TEXT
from test_bridge import (TestLiteEndToEnd as _Base, encode_masked_client_frame, http_request,
                         read_server_frame, ws_connect)


class Cover:
    def __init__(self):
        self.starts = self.stops = 0
        self.hotkey = False
        self.fail = False

    def show(self):
        self.starts += 1
        if self.fail:
            raise OSError("shortcut busy")

    def poll(self):
        return not self.hotkey

    def close(self):
        self.stops += 1


def wait_for(condition):
    deadline = time.monotonic() + 1
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not condition():
        raise AssertionError("Privacy worker failed to reach expected state")


class TestPrivacy(unittest.TestCase):
    def setUp(self):
        self.fake = Cover()
        self.now = 100
        self.screen = PrivacyScreen(lambda: self.fake, lambda: self.now)
        self.addCleanup(self.screen.close)

    def test_grace_period_rejoin_and_expire(self):
        self.screen.live()
        wait_for(lambda: self.screen.active)
        self.now += 1
        self.screen.disconnected()
        self.now += 29.9
        self.screen.disconnected()
        time.sleep(0.08)
        self.assertTrue(self.screen.active)
        self.screen.live()
        self.now += 1
        time.sleep(0.08)
        self.assertEqual(self.fake.starts, 1)
        self.assertEqual(self.fake.stops, 0)
        self.screen.disconnected()
        self.now += 29.99
        self.screen.disconnected()
        time.sleep(0.08)
        self.assertTrue(self.screen.active)
        self.now += 0.02
        wait_for(lambda: self.fake.stops == 1)
        self.assertFalse(self.screen.active)

    def test_shortcut_and_manual_restore(self):
        self.screen.live()
        wait_for(lambda: self.screen.active)
        self.screen.restore()
        wait_for(lambda: self.fake.stops == 1)
        self.screen.live()
        wait_for(lambda: self.screen.active)
        self.fake.hotkey = True
        wait_for(lambda: self.fake.stops == 2)
        self.assertEqual(self.screen.interrupted, "hotkey")
        self.screen.live()
        time.sleep(0.08)
        self.assertFalse(self.screen.active)

    def test_cover_failure_and_shutdown(self):
        self.fake.fail = True
        with self.assertLogs("gta6.privacy", level="ERROR"):
            self.screen.live()
            wait_for(lambda: self.fake.stops == 1)
        self.assertFalse(self.screen.active)
        self.assertEqual(self.screen.interrupted, "error")
        self.screen.acknowledge()
        self.fake.fail = False
        self.screen.live()
        wait_for(lambda: self.screen.active)
        self.screen.close()
        self.assertFalse(self.screen.active)
        self.assertEqual(self.fake.stops, 2)

    def test_missing_heartbeats_restore_even_without_close(self):
        self.screen.live()
        wait_for(lambda: self.screen.active)
        self.now += 30.1
        wait_for(lambda: not self.screen.active)


class TestPrivacyProtocol(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = _Base.asyncSetUp
    asyncTearDown = _Base.asyncTearDown
    _pair_cookie = _Base._pair_cookie

    async def connect_tablet(self):
        self.fake = Cover()
        self.app.privacy = PrivacyScreen(lambda: self.fake)
        self.app.server.bound_port = 8765
        self.app.device = Device("100.82.53.40", "100.72.140.74", "peer", "13", "test", True)
        self.app.route = RouteCheck(self.app.device)
        status = patch.object(Device, "local_status", return_value="direct")
        self.read = status.start()
        self.addCleanup(status.stop)
        h = {"Origin": "http://100.72.140.74:8765", "X-ViceTouch": "device"}
        _, _, cookies, _ = await http_request(self.app, "POST", "/api/auth/device", headers=h)
        self.headers = {**h, "Cookie": cookies[0].split(";", 1)[0]}
        st, _, _, self.r, self.w, self.task = await ws_connect(
            self.app, "/ws/input", self.headers["Cookie"], h["Origin"])
        self.assertEqual(st, 101)
        _, raw = await read_server_frame(self.r)
        self.assertTrue(json.loads(raw)["privacyEnabled"])
        self.assertEqual(self.fake.starts, 0)

    async def tick(self, live=True):
        msg = json.dumps({"t": "ping", "playing": live}).encode()
        self.w.write(encode_masked_client_frame(OP_TEXT, msg))
        _, body = await read_server_frame(self.r)
        return json.loads(body)

    async def offer(self):
        self.app.media._active = True
        with patch.object(self.app.media, "proxy_whep_offer", return_value=(201, b"sdp", {})):
            status, *_ = await http_request(self.app, "POST", "/api/webrtc/whep", b"sdp", self.headers)
            self.assertEqual(status, 201)

    async def test_video_required_and_explicit_exit(self):
        await self.connect_tablet()
        await self.tick()
        await self.offer()
        await self.tick(False)
        self.assertEqual(self.fake.starts, 0)
        await self.tick()
        await asyncio.to_thread(wait_for, lambda: self.app.privacy.active)
        self.assertTrue((await self.tick())["private"])
        await http_request(self.app, "POST", "/api/media/stop", headers=self.headers)
        await asyncio.to_thread(wait_for, lambda: self.fake.stops == 1)
        await self.tick()
        self.assertEqual(self.fake.starts, 1)
        await self.offer()
        await self.tick()
        await asyncio.to_thread(wait_for, lambda: self.app.privacy.active)
        await http_request(self.app, "POST", "/api/auth/logout", headers=self.headers)
        await asyncio.to_thread(wait_for, lambda: self.fake.stops == 2)
        self.w.close()
        await self.task

    async def test_local_stop_revokes_control_and_stops_video(self):
        await self.connect_tablet()
        await self.offer()
        await self.tick()
        await asyncio.to_thread(wait_for, lambda: self.app.privacy.active)
        self.w.write(encode_masked_client_frame(OP_TEXT, b'{"t":"kd","c":"KeyW"}'))
        await read_server_frame(self.r)
        self.assertTrue(self.app.input_state.has_active_inputs)
        self.fake.hotkey = True
        op, body = await read_server_frame(self.r)
        self.assertEqual((op, int.from_bytes(body[:2], "big")), (OP_CLOSE, 4005))
        self.w.close()
        await self.task
        self.assertFalse(self.app.privacy.active)
        self.assertFalse(self.app.input_state.has_active_inputs)
        self.assertFalse(self.app.media.status()["active"])

    async def test_relay_keeps_cover_but_stops_stream(self):
        await self.connect_tablet()
        await self.offer()
        await self.tick()
        await asyncio.to_thread(wait_for, lambda: self.app.privacy.active)
        self.read.return_value = "relay"
        op, body = await read_server_frame(self.r)
        self.assertEqual((op, int.from_bytes(body[:2], "big")), (OP_CLOSE, 4004))
        self.w.close()
        await self.task
        self.assertTrue(self.app.privacy.active)
        self.assertFalse(self.app.media.status()["active"])

    async def test_pin_controller_cannot_black_out_displays(self):
        fake = Cover()
        self.app.privacy = PrivacyScreen(lambda: fake)
        cookie = await self._pair_cookie()
        _, _, _, self.r, self.w, self.task = await ws_connect(self.app, "/ws/input", cookie)
        _, hello = await read_server_frame(self.r)
        self.assertFalse(json.loads(hello)["privacyEnabled"])
        self.app.media._active = True
        self.assertFalse((await self.tick())["private"])
        self.assertEqual(fake.starts, 0)
        self.w.close()
        await self.task


del _Base
