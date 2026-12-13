"""GTA6 ViceTouch Lite: NVENC + gfxcapture + MediaMTX WebRTC + Pairing Auth + Focus Guard."""

from __future__ import annotations

import argparse
import asyncio
import json
import ipaddress
import logging
import signal
import socket
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import parse_qs

from .trusted_device import Device, RouteCheck
from .auth import PairingAuthManager
from .privacy import PrivacyScreen
from .focus_guard import FocusGuard
from .keymap import load_and_validate_config
from .media_pipeline import MediaPipelineConfig, MediaPipelineManager
from .win_input import InputStateManager, create_default_backend
from .ws_http import AsyncWsHttpServer, HttpRequest, HttpResponse, OP_TEXT, WebSocketConnection

logger = logging.getLogger("gta6.app")

ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DEFAULT_CONFIG_PATH = ROOT_DIR / "config" / "GTA6-LarpCity-Classic.json"
DEFAULT_WEB_DIR = ROOT_DIR / "web"
DEFAULT_CONFIG_DIR = ROOT_DIR / "config"


def discover_local_ips() -> List[str]:
    """Return local LAN and Tailscale (100.x) IPv4 addresses sorted with Tailscale first."""
    ips: Set[str] = set()
    # Exclude automatic link-local and fake proxy addresses from ICE candidates.
    allowed = tuple(ipaddress.ip_network(s) for s in (
        "100.64.0.0/10", "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12"
    ))
    try:
        for addr in socket.gethostbyname_ex(socket.gethostname())[2]:
            if any(ipaddress.ip_address(addr) in n for n in allowed):
                ips.add(addr)
    except OSError:
        pass

    # Prefer Tailscale 100.x addresses first, then private LAN
    ordered = sorted(ips, key=lambda ip: (0 if ip.startswith("100.") else 1, ip))
    return ordered or ["127.0.0.1"]


class Gta6ViceTouchLiteApp:
    def __init__(
        self,
        config_path: Path = DEFAULT_CONFIG_PATH,
        web_dir: Path = DEFAULT_WEB_DIR,
        config_dir: Path = DEFAULT_CONFIG_DIR,
        force_simulate: bool = False,
        pairing_code: Optional[str] = None,
        target_exe: str = "larp.exe",
        disable_focus_guard: bool = False,
        media_config: Optional[MediaPipelineConfig] = None,
        ffmpeg_bin: Optional[str] = None,
        mediamtx_bin: Optional[str] = None,
        watchdog_timeout: float = 2.5,
    ) -> None:
        self.config_path = config_path
        self.web_dir = web_dir.resolve()
        self.config_dir = config_dir.resolve()
        self.config_data, self.config_errors = load_and_validate_config(config_path)

        self.ips = discover_local_ips()
        self.auth = PairingAuthManager(
            pairing_code=pairing_code,
            code_file=ROOT_DIR / "runtime" / "pairing_code.txt",
        )
        self.device = Device.load(ROOT_DIR / "runtime" / "trusted_device.json")
        self.route = RouteCheck(self.device) if self.device else None
        self.privacy = (PrivacyScreen(sleep_on_exit=self.device.sleep_displays_on_exit)
                        if self.device and self.device.privacy_screen
                        and sys.platform == "win32" and not force_simulate else None)
        self._private_video = None
        self.focus_guard = FocusGuard(
            target_exes=[target_exe],
            enabled=not disable_focus_guard,
            force_simulate=force_simulate,
        )
        self.backend = create_default_backend(force_simulate=force_simulate)
        self.input_state = InputStateManager(self.backend)
        self.media = MediaPipelineManager(
            root_dir=ROOT_DIR,
            advertise_ips=self.ips,
            config=media_config or MediaPipelineConfig(target_exe=target_exe),
            ffmpeg_bin=ffmpeg_bin,
            mediamtx_bin=mediamtx_bin,
            force_simulate=force_simulate,
        )

        self.watchdog_timeout = watchdog_timeout
        self.started_at = time.monotonic()
        # Single active controller lease to prevent multi-device conflicts
        self.active_ws: Optional[WebSocketConnection] = None
        self._chord: Optional[asyncio.Task] = None
        self._media_idle_since: Optional[float] = None
        self._allowed_tokens = {
            token for mode in self.config_data["modes"] for action in mode["actions"]
            for field in ("inputs", "alternatives")
            for group in action.get(field, []) for token in group if token != "AltLeft"
        }
        self._accepted = self._blocked = self._failed = 0
        self._last_focus_state: Optional[bool] = None
        self._watchdog_task: Optional[asyncio.Task] = None

        self.server = AsyncWsHttpServer(
            http_handler=self.handle_http,
            ws_routes={"/ws/input": self.handle_input_ws},
            ws_auth_check=self._allow_ws,
        )

    def _tablet(self, ip: str) -> bool:
        return self.device is not None and ip == self.device.peer_ip

    def _tablet_origin(self, local_ip: str, headers: dict, require_origin=True) -> bool:
        host = f"{local_ip}:{self.server.bound_port}"
        return (self.device is not None and local_ip == self.device.local_ip
                and headers.get("host") == host
                and (not require_origin or headers.get("origin") == "http://" + host))

    async def _allow_ws(self, path, headers, peer_ip, local_ip):
        if not self.auth.is_authenticated(headers, peer_ip):
            return False
        if self._tablet(peer_ip):
            if not self._tablet_origin(local_ip, headers) or await self.route.read(True) != "direct":
                return False
        return self.auth.is_authenticated(headers, peer_ip)

    def _leave_video(self, ws, *, restore=False):
        if not self.privacy:
            return
        if restore:
            self.privacy.restore()
            self._private_video = None
        elif self._private_video is ws and ws is not None:
            self.privacy.disconnected()
            self._private_video = None

    def _video_tick(self, ws, playing):
        if (not self.privacy or ws is not self.active_ws or ws is not self._private_video
                or not self._tablet(ws.peer_ip) or ws.closed):
            return
        if (playing is True and self.route.route == "direct"
                and time.monotonic() - self.route.updated <= 2.5
                and self.media.status()["active"]):
            self.privacy.live()
        else:
            self.privacy.disconnected()

    async def _watch_link(self, ws):
        while self.active_ws is ws and not ws.closed:
            await asyncio.sleep(0.65)
            route = await self.route.read(True)
            if self.active_ws is not ws or ws.closed:
                break
            if route != "direct":
                self._release("route_lost")
                self._leave_video(ws)
                self.active_ws = None
                await asyncio.gather(asyncio.to_thread(self.media.stop),
                                     ws.close(4004, route))
                break

    async def start(self, host: str = "0.0.0.0", port: int = 8765) -> None:
        await self.server.start(host, port)
        self._watchdog_task = asyncio.create_task(self._background_monitor())

    async def stop(self) -> None:
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
            self._watchdog_task = None
        self._release("server_shutdown")
        if self.privacy:
            self.privacy.close()
        self.media.stop()
        if self.active_ws is not None:
            await self.active_ws.close(1001, "Server stopping")
            self.active_ws = None
        await self.server.stop()

    def _release(self, reason: str) -> dict:
        if self._chord is not None:
            self._chord.cancel()
            self._chord = None
        return self.input_state.release_all(reason)

    async def _end_session(self, *, tablet_logout=False) -> None:
        ws = self.active_ws
        self.active_ws = None
        self._release("session_changed")
        if tablet_logout and self.privacy:
            self._private_video = None
            self.privacy.finish()
        else:
            self._leave_video(ws)
        if ws is not None:
            await ws.close(4003, "Session ended")
        await asyncio.to_thread(self.media.stop)

    async def _background_monitor(self) -> None:
        """Runs key-stuck watchdog AND monitors foreground game focus transitions."""
        while True:
            await asyncio.sleep(0.1)
            now = time.monotonic()
            ws = self.active_ws
            if self.privacy and self.privacy.interrupted:
                reason = self.privacy.interrupted
                if ws and self._tablet(ws.peer_ip):
                    self.active_ws = self._private_video = None
                    self._release("local_privacy_stop")
                    await asyncio.gather(ws.close(4005, reason), asyncio.to_thread(self.media.stop))
                self.privacy.acknowledge()
                continue
            if (self.privacy and ws is not None and self._private_video is ws
                    and not self.privacy.active and self.input_state.has_active_inputs):
                self._release("privacy_inactive")
            # 1. Watchdog release if idle while keys are held
            if self.input_state.has_active_inputs:
                idle = time.monotonic() - self.input_state.last_activity_ts
                if idle >= self.watchdog_timeout:
                    self._release(f"watchdog_idle_{idle:.1f}s")
                    if ws is not None:
                        try:
                            await ws.send_json({"t": "reset"})
                        except OSError:
                            pass

            if ws is None or ws.closed:
                if self._media_idle_since is None:
                    self._media_idle_since = now
                elif now - self._media_idle_since >= self.media.config.idle_timeout:
                    if self.media.status()["active"]:
                        await asyncio.to_thread(self.media.stop)
                    self._media_idle_since = now
            else:
                self._media_idle_since = None
                if now - self.input_state.last_activity_ts > 8:
                    # The last video heartbeat already started the 30s fail-safe.
                    # Do not add the socket timeout to the reconnection window.
                    if self._private_video is ws:
                        self._private_video = None
                    await ws.close(4000, "Heartbeat overdue")
                    continue

            # 2. Focus Guard check: immediately release held keys if user switched out of GTA6
            if self.active_ws is not None and not self.active_ws.closed:
                fs = self.focus_guard.check()
                if not fs.focused and self.input_state.has_active_inputs:
                    self._release(f"focus_lost_{fs.foreground_exe}")
                if self._last_focus_state != fs.focused:
                    self._last_focus_state = fs.focused
                    try:
                        await self.active_ws.send_json(
                            {
                                "t": "focus",
                                "focused": fs.focused,
                                "fg": fs.foreground_exe,
                                "guard": fs.guard_enabled,
                            }
                        )
                    except Exception:
                        pass

    def _safe_resolve(self, base: Path, rel_path: str) -> Optional[Path]:
        clean = rel_path.lstrip("/")
        candidate = (base / clean).resolve()
        try:
            candidate.relative_to(base)
        except ValueError:
            return None
        return candidate if candidate.is_file() else None

    def _connection_page(self, state: str, status: int = 200) -> HttpResponse:
        # Keep a slow relay to one short response. No controller, scripts or auto-retries.
        labels = {
            "relay": ("当前为中继连接", "这台平板无需配对码。视频和操控已暂停，请换一个网络后再检查直连。"),
            "pending": ("等待平板直连", "请保持 Tailscale 在线。建立直连后，这台平板可免码进入。"),
            "unknown": ("暂时无法验证直连", "请检查平板上的 Tailscale 连接。视频和操控已暂停。"),
            "missing": ("地址不存在", "请从首页进入 ViceTouch。"),
            "login": ("请从首页连接", "平板会在首页检查直连并自动验证设备。"),
        }
        title, hint = labels[state]
        action = "返回首页" if status != 200 else "重新检查直连"
        template = (self.web_dir / "connection.html").read_text(encoding="utf-8")
        html = template.replace("{{title}}", title).replace("{{hint}}", hint).replace("{{action}}", action)
        return HttpResponse(status=status, reason={200: "OK", 401: "Unauthorized", 404: "Not Found"}[status],
                            content_type="text/html; charset=utf-8", body=html.encode("utf-8"))

    async def handle_http(self, req: HttpRequest) -> HttpResponse:
        path = req.path

        tablet = self._tablet(req.peer_ip)
        valid = self.auth.is_authenticated(req.headers, req.peer_ip)
        # Browser requests must target the server's actual Tailscale address.
        if tablet and not self._tablet_origin(
            req.local_ip, req.headers, req.method not in ("GET", "HEAD")
        ):
            return HttpResponse.json({"error": "请使用电脑的 Tailscale 地址"}, 403)
        if path in ("/api/auth/status", "/api/auth/status/") and req.method == "GET":
            result = {"authenticated": valid, "app": "GTA6 ViceTouch Lite"}
            if tablet:
                result["deviceRoute"] = await self.route.read()
                result["authenticated"] = valid and result["deviceRoute"] == "direct"
                logger.info("Tablet auth status: %s", result["deviceRoute"])
            return HttpResponse.json(result)

        if path == "/api/auth/device" and req.method == "POST":
            if not tablet:
                return HttpResponse.unauthorized("请使用配对码")
            if req.headers.get("x-vicetouch") != "device":
                return HttpResponse.unauthorized("请从首页 / 重新连接平板")
            route = await self.route.read(True)
            if route != "direct":
                return HttpResponse.json({"ok": False, "deviceRoute": route}, 403)
            if self.auth.is_authenticated(req.headers, req.peer_ip):
                return HttpResponse.json({"ok": True})
            token = self.auth.issue_session(req.peer_ip)
            if self.active_ws is not None or self.media.status()["active"]:
                await self._end_session()
            logger.info("Verified tablet signed in via Tailscale")
            return HttpResponse.json({"ok": True}, cookies=[self.auth.make_set_cookie(token)])

        if path == "/api/auth/pair" and req.method == "POST":
            if tablet:
                return HttpResponse.json({"error": "请刷新页面，使用设备免码连接"}, 403)
            try:
                payload = json.loads(req.body.decode("utf-8"))
                code = str(payload.get("code", ""))
            except Exception:
                return HttpResponse.json({"ok": False, "error": "无效请求"}, status=400)
            ok, msg, token = self.auth.verify_and_issue_session(code, req.peer_ip)
            if not ok or not token:
                status = 429 if "过多" in msg else 401
                return HttpResponse.json({"ok": False, "error": msg}, status=status)
            if self.active_ws is not None or self.media.status()["active"]:
                await self._end_session()
            return HttpResponse.json(
                {"ok": True, "message": msg},
                status=200,
                cookies=[self.auth.make_set_cookie(token)],
            )

        if path == "/api/auth/logout" and req.method == "POST":
            if valid:
                self.auth.revoke_session(req.headers)
                await self._end_session(tablet_logout=tablet)
            return HttpResponse.json(
                {"ok": True},
                status=200,
                cookies=[self.auth.make_clear_cookie()],
            )

        # --- Public static PWA shell (cannot stream video or control PC until paired) ---
        if path in ("/", "", "/index.html") and req.method in ("GET", "HEAD"):
            if tablet:
                route = await self.route.read(True)
                logger.info("Tablet homepage: %s (%s)", route, "controller" if route == "direct" else "waiting")
                if route != "direct":
                    return self._connection_page(route)
            idx = self.web_dir / "index.html"
            page = HttpResponse.file(idx) if idx.is_file() else HttpResponse.not_found()
            page.headers["Cache-Control"] = "no-store"
            return page

        if req.method in ("GET", "HEAD") and path in (
            "/app.js",
            "/styles.css",
            "/manifest.webmanifest",
            "/icon.svg",
        ):
            target = self._safe_resolve(self.web_dir, path)
            return HttpResponse.file(target) if target else HttpResponse.not_found()

        # A mistyped page is not a failed pairing. Keep all API and config data private.
        if not path.startswith(("/api/", "/config/")):
            if tablet and req.method == "GET" and "text/html" in req.headers.get("accept", ""):
                logger.info("Tablet requested an unknown page")
            return self._connection_page("missing", 404)

        # --- Everything below requires authenticated session cookie ---
        if not valid:
            if tablet:
                if req.method == "GET" and "text/html" in req.headers.get("accept", ""):
                    logger.info("Tablet opened a protected URL before signing in")
                    return self._connection_page("login", 401)
                return HttpResponse.unauthorized("请从首页 / 重新连接平板")
            return HttpResponse.unauthorized("请先输入 6 位配对码完成认证")

        if path == "/api/info" and req.method == "GET":
            fs = self.focus_guard.check()
            return HttpResponse.json(
                {
                    "app": "GTA6 ViceTouch Lite",
                    "platform": sys.platform,
                    "inputBackend": self.backend.name,
                    "media": self.media.status(),
                    "focus": {
                        "focused": fs.focused,
                        "foregroundExe": fs.foreground_exe,
                        "guardEnabled": fs.guard_enabled,
                    },
                    "ips": self.ips,
                    "port": self.server.bound_port,
                    "uptimeSec": round(time.monotonic() - self.started_at, 1),
                    "hasActiveController": self.active_ws is not None,
                    "configErrors": self.config_errors,
                }
            )

        if path == "/api/keymap" and req.method == "GET":
            return HttpResponse.json(self.config_data)

        if path.startswith("/config/") and req.method in ("GET", "HEAD"):
            target = self._safe_resolve(self.config_dir, path[len("/config/") :])
            return HttpResponse.file(target) if target else HttpResponse.not_found()

        if path == "/api/webrtc/whep" and req.method == "POST":
            owner = self.active_ws
            if tablet:
                route = await self.route.read(True)
                if route != "direct":
                    return HttpResponse.json({"deviceRoute": route}, 403)
                if (not owner or self.active_ws is not owner or owner.closed
                        or owner.peer_ip != req.peer_ip
                        or not self.auth.is_authenticated(req.headers, req.peer_ip)):
                    return HttpResponse.json({"error": "请先连接控制通道"}, 409)
            loop = asyncio.get_running_loop()
            status, body, out_hdrs = await loop.run_in_executor(
                None, self.media.proxy_whep_offer, req.body
            )
            if tablet and (owner is not self.active_ws or owner.closed or self.route.route != "direct"):
                if self.active_ws is None:
                    await asyncio.to_thread(self.media.stop)
                return HttpResponse.json({"error": "控制连接已暂停"}, 409)
            if self.privacy and tablet and status in (200, 201):
                self._private_video = owner
            ctype = "application/sdp" if status in (200, 201) else "text/plain; charset=utf-8"
            return HttpResponse(
                status=status,
                reason="Created" if status == 201 else ("OK" if status == 200 else "Error"),
                body=body,
                content_type=ctype,
                headers=out_hdrs,
            )

        if path == "/api/webrtc/whep" and req.method == "DELETE":
            qs = parse_qs(req.query)
            sid = qs.get("sid", [""])[0]
            loop = asyncio.get_running_loop()
            status, body = await loop.run_in_executor(None, self.media.proxy_whep_delete, sid)
            return HttpResponse(status=status, reason="OK", body=body)

        if path == "/api/media/stop" and req.method == "POST":
            if tablet:
                self._leave_video(self.active_ws, restore=True)
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self.media.stop)
            return HttpResponse.json({"ok": True, "media": self.media.status()})

        return HttpResponse.not_found(f"Not Found: {path}")

    async def handle_input_ws(self, ws: WebSocketConnection) -> None:
        # Single active controller lease: cleanly replace any previous controller
        prev = self.active_ws
        if prev is not None and prev is not ws:
            self._release("controller_takeover")
            self._leave_video(prev)
            try:
                await prev.send_json({"t": "replaced", "reason": "另一设备已接管控制权"})
                await prev.close(4001, "Replaced by newer controller")
            except Exception:
                pass

        if self.privacy and not self._tablet(ws.peer_ip):
            self.privacy.restore()
        self.active_ws = ws
        watch = asyncio.create_task(self._watch_link(ws)) if self._tablet(ws.peer_ip) else None
        self._accepted = self._blocked = self._failed = 0
        self.input_state.last_activity_ts = time.monotonic()
        self._media_idle_since = None
        self._last_focus_state = None
        logger.info("Authenticated controller connected: %s", ws.peer)
        try:
            fs = self.focus_guard.check()
            self._last_focus_state = fs.focused
            logger.info("Controller ready. Game in foreground=%s", fs.focused)
            await ws.send_json(
                {
                    "t": "hello",
                    "privacyEnabled": bool(watch and self.privacy),
                    "sleepDisplaysOnExit": bool(watch and self.privacy and self.privacy.sleep_on_exit),
                    "inputBackend": self.backend.name,
                    "media": self.media.status(),
                    "focus": {
                        "focused": fs.focused,
                        "fg": fs.foreground_exe,
                        "guard": fs.guard_enabled,
                    },
                }
            )
            while True:
                msg = await ws.recv()
                if msg is None:
                    break
                opcode, payload = msg
                if opcode != OP_TEXT:
                    continue
                try:
                    data = json.loads(payload.decode("utf-8"))
                except Exception:
                    continue
                if self.active_ws is not ws or not self.auth.is_authenticated(ws.headers, ws.peer_ip):
                    break
                if watch and (watch.done() or self.route.route != "direct"
                              or time.monotonic() - self.route.updated > 2.5):
                    await ws.close(4004, "Direct connection required")
                    break
                if isinstance(data, dict):
                    await self._dispatch_input_message(ws, data)
        finally:
            if watch:
                if self.active_ws is ws:
                    watch.cancel()
                await asyncio.gather(watch, return_exceptions=True)
            if self.active_ws is ws:
                self.active_ws = None
                self._release(f"client_disconnect_{ws.peer}")
                self._leave_video(ws)
                if watch:
                    await asyncio.to_thread(self.media.stop)
            logger.info("Control totals: sent=%d unfocused=%d failed=%d",
                        self._accepted, self._blocked, self._failed)
            logger.info("Controller disconnected: %s", ws.peer)

    async def _dispatch_input_message(self, ws: WebSocketConnection, data: Dict) -> None:
        mtype = data.get("t")
        if mtype in ("ping", "video_live"):
            if mtype == "ping":
                self.input_state.last_activity_ts = time.monotonic()
            self._video_tick(ws, data.get("playing"))
            private = bool(self.privacy and self.privacy.active and self._tablet(ws.peer_ip))
            if mtype == "ping":
                await ws.send_json({"t": "pong", "ts": data.get("ts", 0), "private": private})
            return

        if mtype == "ra":
            released = self._release(str(data.get("r", "client_request")))
            await ws.send_json({"t": "released", **released})
            return

        if self.privacy and self._tablet(ws.peer_ip) and (self.privacy.interrupted
                or (self._private_video is ws and not self.privacy.active)):
            if self.input_state.has_active_inputs:
                self._release("privacy_pending")
            return

        if mtype == "focus_game":
            self._release("refocus")
            await asyncio.to_thread(self.focus_guard.focus_game_window)
            if ws is not self.active_ws or ws.closed:
                return
            fs = self.focus_guard.check()
            ok = fs.focused
            logger.info("Game focus request: %s", ok)
            self._last_focus_state = fs.focused
            await ws.send_json(
                {
                    "t": "focus",
                    "focused": fs.focused,
                    "fg": fs.foreground_exe,
                    "guard": fs.guard_enabled,
                    "actionOk": ok,
                }
            )
            return

        # Enforce Focus Guard on all input injection events
        fs = self.focus_guard.check()
        if not fs.focused:
            self._blocked += 1
            if self._blocked == 1:
                logger.info("Controller input paused because game is not in foreground")
            if self.input_state.has_active_inputs:
                self._release(f"focus_blocked_{fs.foreground_exe}")
            if self._last_focus_state is not False:
                self._last_focus_state = False
                await ws.send_json(
                    {
                        "t": "focus",
                        "focused": False,
                        "fg": fs.foreground_exe,
                        "guard": fs.guard_enabled,
                    }
                )
            return

        ok = None
        if mtype in ("kd", "ku", "md", "mu"):
            code = data.get("c" if mtype[0] == "k" else "b")
            if not isinstance(code, str) or code not in self._allowed_tokens:
                return
            handler = {"kd": self.input_state.key_down, "ku": self.input_state.key_up,
                       "md": self.input_state.mouse_down, "mu": self.input_state.mouse_up}
            ok = handler[mtype](code)
        elif mtype == "mm":
            dx, dy = data.get("dx", 0), data.get("dy", 0)
            if all(type(v) in (int, float) and -100000 <= v <= 100000 for v in (dx, dy)):
                self.input_state.mouse_delta(dx, dy)
        elif mtype == "wh":
            if type(data.get("d")) is int:
                ok = self.input_state.wheel(data["d"])
        elif mtype == "ch":
            keys = data.get("k")
            if (keys in (["Tab", "KeyQ"], ["Tab", "mouseMiddle"], ["AltLeft", "Enter"])
                    and (self._chord is None or self._chord.done())):
                self._chord = asyncio.create_task(self.input_state.chord(
                    keys, allowed=lambda: self.active_ws is ws and not ws.closed
                    and self.focus_guard.check().focused
                ))
        elif mtype == "cap":
            ok = self.input_state.click_center()
            if ok:
                await ws.send_json({"t": "captured"})
        if ok is True:
            self._accepted += 1
            if self._accepted == 1:
                logger.info("First button or wheel event accepted by input backend")
                await ws.send_json({"t": "input_ok"})
        elif ok is False:
            self._failed += 1
            if self._failed == 1 or self._failed % 20 == 0:
                logger.warning("Windows input was not accepted (%s)", mtype)
                await ws.send_json({"t": "input_failed", "capture": mtype == "cap"})


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GTA6 ViceTouch Lite (NVENC + gfxcapture + MediaMTX WebRTC + SendInput)"
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP & WS port (default: 8765)")
    parser.add_argument("--target-exe", default="larp.exe", help="Game executable for gfxcapture & focus guard")
    parser.add_argument("--width", type=int, default=1280, help="Stream width (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Stream height (default: 720)")
    parser.add_argument("--fps", type=int, default=30, help="Output stream FPS (default: 30)")
    parser.add_argument("--capture-fps", type=int, default=60, help="gfxcapture max FPS (default: 60)")
    parser.add_argument("--bitrate", default="4M", help="NVENC bitrate (default: 4M)")
    parser.add_argument("--webrtc-port", type=int, default=8189, help="MediaMTX WebRTC ICE UDP/TCP port (default: 8189)")
    parser.add_argument("--capture-mode", choices=["window"], default="window")
    parser.add_argument("--compat-video", action="store_true", help="Use system-memory conversion for older GPUs")
    parser.add_argument("--pairing-code", default=None, help="Optional fixed 6-digit pairing code")
    parser.add_argument("--no-focus-guard", action="store_true", help="Disable foreground game window guard")
    parser.add_argument("--ffmpeg", default=None, help="Explicit FFmpeg binary path")
    parser.add_argument("--mediamtx", default=None, help="Explicit MediaMTX binary path")
    parser.add_argument("--simulate", action="store_true", help="Force dry-run simulation mode")
    return parser.parse_args(argv)


async def run_server_forever(args: argparse.Namespace) -> None:
    media_cfg = MediaPipelineConfig(
        target_exe=args.target_exe,
        width=args.width,
        height=args.height,
        capture_max_fps=args.capture_fps,
        output_fps=args.fps,
        bitrate=args.bitrate,
        webrtc_media_port=args.webrtc_port,
        use_d3d11_direct=not args.compat_video,
    )
    app = Gta6ViceTouchLiteApp(
        force_simulate=args.simulate,
        pairing_code=args.pairing_code,
        target_exe=args.target_exe,
        disable_focus_guard=args.no_focus_guard,
        media_config=media_cfg,
        ffmpeg_bin=args.ffmpeg,
        mediamtx_bin=args.mediamtx,
    )
    await app.start(args.host, args.port)

    print("\n" + "=" * 66)
    print("  GTA6 · ViceTouch Lite (NVENC + gfxcapture + MediaMTX WebRTC)")
    print("=" * 66)
    print(f"  输入引擎   : {app.backend.name}  (焦点保护: {'开启 -> ' + args.target_exe if not args.no_focus_guard else '关闭'})")
    print(f"  FFmpeg     : {app.media.ffmpeg_bin or '未找到'}")
    print(f"  MediaMTX   : {app.media.mediamtx_bin or '未找到 (请放 bin/mediamtx.exe)'}")
    print(f"  推流参数   : {args.width}x{args.height} @ {args.fps}fps (采集上限 {args.capture_fps}fps) / {args.bitrate} NVENC P2 ULL")
    print(f"  WebRTC端口 : UDP/TCP {args.webrtc_port}  (HTTP/RTSP 仅绑定 127.0.0.1)")
    print("-" * 66)
    if sys.stdout.isatty():
        print(f"  本次配对码  {app.auth.pairing_code}")
    print(f"  下一次配对请查看 {app.auth.code_file}，每次成功后自动更换。")
    if app.device:
        print("  已启用 Tailscale 设备免码，仅允许已核实的直连。其他设备需要配对码。")
    if app.privacy:
        print("  自动隐私屏已启用，断线保留 30 秒。本机 Ctrl + Alt + Shift + F11 恢复显示。")
        if app.privacy.sleep_on_exit:
            print("  平板结束游玩或断线超时后仅关闭显示器，电脑继续运行。")
    print("  在平板浏览器打开以下地址")
    for ip in app.ips:
        tag = " (Tailscale)" if ip.startswith("100.") else " (局域网)"
        print(f"    -> http://{ip}:{app.server.bound_port}{tag}")
    print("=" * 66 + "\n", flush=True)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass

    try:
        await stop_event.wait()
    except KeyboardInterrupt:
        pass
    finally:
        await app.stop()


def main(argv: Optional[List[str]] = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    args = parse_args(argv)
    try:
        asyncio.run(run_server_forever(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
