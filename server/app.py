"""Main GTA6 LarpCity MatePad Virtual Controller + Low-Latency Stream Server."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import socket
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from .keymap import load_and_validate_config
from .video_stream import ScreenCaptureStreamer, StreamConfig
from .win_input import InputStateManager, create_default_backend
from .ws_http import AsyncWsHttpServer, HttpRequest, HttpResponse, OP_TEXT, WebSocketConnection

logger = logging.getLogger("gta6.app")

ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DEFAULT_CONFIG_PATH = ROOT_DIR / "config" / "GTA6-LarpCity-Classic.json"
DEFAULT_WEB_DIR = ROOT_DIR / "web"
DEFAULT_CONFIG_DIR = ROOT_DIR / "config"


def discover_local_ips() -> List[str]:
    """Return local LAN and Tailscale/ZeroTier IPv4 addresses for quick MatePad connection."""
    ips: Set[str] = set()
    # Primary outbound interface IP
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    # Hostname addresses
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = info[4][0]
            if not addr.startswith("127."):
                ips.add(addr)
    except OSError:
        pass
    return sorted(ips) or ["127.0.0.1"]


class Gta6BridgeApp:
    def __init__(
        self,
        config_path: Path = DEFAULT_CONFIG_PATH,
        web_dir: Path = DEFAULT_WEB_DIR,
        config_dir: Path = DEFAULT_CONFIG_DIR,
        force_simulate: bool = False,
        stream_config: Optional[StreamConfig] = None,
        watchdog_timeout: float = 2.5,
    ) -> None:
        self.config_path = config_path
        self.web_dir = web_dir.resolve()
        self.config_dir = config_dir.resolve()
        self.config_data, self.config_errors = load_and_validate_config(config_path)
        if self.config_errors:
            logger.warning("Config validation warnings: %s", self.config_errors)

        self.backend = create_default_backend(force_simulate=force_simulate)
        self.input_state = InputStateManager(self.backend)
        self.streamer = ScreenCaptureStreamer(
            config=stream_config or StreamConfig(),
            force_demo=force_simulate,
        )
        self.watchdog_timeout = watchdog_timeout
        self.started_at = time.monotonic()
        self.input_clients: Set[WebSocketConnection] = set()
        self.video_clients: Set[WebSocketConnection] = set()
        self.server = AsyncWsHttpServer(
            http_handler=self.handle_http,
            ws_routes={
                "/ws/input": self.handle_input_ws,
                "/ws/video": self.handle_video_ws,
            },
        )
        self._watchdog_task: Optional[asyncio.Task] = None

    async def start(self, host: str = "0.0.0.0", port: int = 8765) -> None:
        await self.server.start(host, port)
        self._watchdog_task = asyncio.create_task(self._safety_watchdog())

    async def stop(self) -> None:
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
            self._watchdog_task = None
        self.input_state.release_all("server_shutdown")
        self.streamer.shutdown()
        for ws in list(self.input_clients | self.video_clients):
            await ws.close(1001, "Server stopping")
        await self.server.stop()

    async def _safety_watchdog(self) -> None:
        """Releases any held keys if the tablet freezes or loses Wi-Fi mid-press."""
        while True:
            await asyncio.sleep(0.4)
            if not self.input_state.has_active_inputs:
                continue
            idle = time.monotonic() - self.input_state.last_activity_ts
            if idle >= self.watchdog_timeout:
                self.input_state.release_all(f"watchdog_idle_{idle:.1f}s")

    def _safe_resolve(self, base: Path, rel_path: str) -> Optional[Path]:
        clean = rel_path.lstrip("/")
        candidate = (base / clean).resolve()
        try:
            candidate.relative_to(base)
        except ValueError:
            return None
        if candidate.is_file():
            return candidate
        return None

    async def handle_http(self, req: HttpRequest) -> HttpResponse:
        path = req.path
        if path == "/api/info":
            return HttpResponse.json(
                {
                    "app": "GTA6 LarpCity MatePad Bridge",
                    "platform": sys.platform,
                    "inputBackend": self.backend.name,
                    "video": self.streamer.status(),
                    "ips": discover_local_ips(),
                    "port": self.server.bound_port,
                    "uptimeSec": round(time.monotonic() - self.started_at, 1),
                    "inputClients": len(self.input_clients),
                    "videoClients": len(self.video_clients),
                    "activeKeys": sorted(self.input_state.pressed_keys),
                    "activeMouse": sorted(self.input_state.pressed_mouse),
                    "totalInputEvents": self.input_state.total_events,
                    "configErrors": self.config_errors,
                }
            )

        if path == "/api/keymap":
            return HttpResponse.json(self.config_data)

        if path.startswith("/config/"):
            target = self._safe_resolve(self.config_dir, path[len("/config/") :])
            if target:
                return HttpResponse.file(target)
            return HttpResponse.not_found("Config file not found")

        if path == "/" or path == "":
            index_file = self.web_dir / "index.html"
            if index_file.is_file():
                return HttpResponse.file(index_file)
            return HttpResponse.not_found("web/index.html missing")

        static_file = self._safe_resolve(self.web_dir, path)
        if static_file:
            return HttpResponse.file(static_file)
        return HttpResponse.not_found(f"Not Found: {path}")

    async def handle_input_ws(self, ws: WebSocketConnection) -> None:
        self.input_clients.add(ws)
        logger.info("Input client connected: %s", ws.peer)
        try:
            await ws.send_json(
                {
                    "t": "hello",
                    "inputBackend": self.backend.name,
                    "video": self.streamer.status(),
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
                await self._dispatch_input_message(ws, data)
        finally:
            self.input_clients.discard(ws)
            self.input_state.release_all(f"client_disconnect_{ws.peer}")
            logger.info("Input client disconnected: %s", ws.peer)

    async def _dispatch_input_message(self, ws: WebSocketConnection, data: Dict) -> None:
        mtype = data.get("t")
        if mtype == "kd":
            self.input_state.key_down(str(data.get("c", "")))
        elif mtype == "ku":
            self.input_state.key_up(str(data.get("c", "")))
        elif mtype == "md":
            self.input_state.mouse_down(str(data.get("b", "")))
        elif mtype == "mu":
            self.input_state.mouse_up(str(data.get("b", "")))
        elif mtype == "mm":
            self.input_state.mouse_delta(data.get("dx", 0), data.get("dy", 0))
        elif mtype == "wh":
            self.input_state.wheel(data.get("d", 0))
        elif mtype == "ch":
            keys = data.get("k")
            if isinstance(keys, list):
                hold_ms = int(data.get("ms", 35))
                asyncio.create_task(self.input_state.chord([str(k) for k in keys], hold_ms))
        elif mtype == "cap":
            self.input_state.click_center()
        elif mtype == "ra":
            released = self.input_state.release_all(str(data.get("r", "client_request")))
            await ws.send_json({"t": "released", **released})
        elif mtype == "ping":
            self.input_state.last_activity_ts = time.monotonic()
            await ws.send_json({"t": "pong", "ts": data.get("ts", 0)})
        elif mtype == "batch":
            items = data.get("items")
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        await self._dispatch_input_message(ws, item)

    async def handle_video_ws(self, ws: WebSocketConnection) -> None:
        self.video_clients.add(ws)
        enabled = True
        subscribed = False
        ack_event = asyncio.Event()
        ack_event.set()  # Allow first frame immediately

        def set_enabled(flag: bool) -> None:
            nonlocal enabled, subscribed
            enabled = flag
            if enabled and not subscribed:
                self.streamer.subscribe()
                subscribed = True
            elif not enabled and subscribed:
                self.streamer.unsubscribe()
                subscribed = False

        set_enabled(True)
        logger.info("Video client connected: %s", ws.peer)

        async def recv_control_loop() -> None:
            while not ws.closed:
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
                mtype = data.get("t")
                if mtype == "ack":
                    ack_event.set()
                elif mtype == "cfg":
                    if "enabled" in data:
                        set_enabled(bool(data["enabled"]))
                    status = self.streamer.update_config(
                        width=data.get("width"),
                        fps=data.get("fps"),
                        quality=data.get("quality"),
                    )
                    await ws.send_json({"t": "vstatus", **status, "enabled": enabled})

        recv_task = asyncio.create_task(recv_control_loop())
        last_frame_id = 0
        try:
            await ws.send_json({"t": "vstatus", **self.streamer.status(), "enabled": enabled})
            loop = asyncio.get_running_loop()
            while not ws.closed:
                if not enabled:
                    await asyncio.sleep(0.2)
                    continue
                try:
                    await asyncio.wait_for(ack_event.wait(), timeout=0.6)
                except asyncio.TimeoutError:
                    pass
                if ws.closed or not enabled:
                    continue
                fid, frame_bytes = await loop.run_in_executor(
                    None, self.streamer.get_frame_after, last_frame_id, 0.35
                )
                if frame_bytes is not None and fid != last_frame_id:
                    last_frame_id = fid
                    ack_event.clear()
                    await ws.send_binary(frame_bytes)
                else:
                    await asyncio.sleep(0.05)
        finally:
            recv_task.cancel()
            try:
                await recv_task
            except asyncio.CancelledError:
                pass
            set_enabled(False)
            self.video_clients.discard(ws)
            logger.info("Video client disconnected: %s", ws.peer)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GTA6 LarpCity MatePad Virtual Keyboard/Mouse + Screen Stream Server"
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP & WebSocket port (default: 8765)")
    parser.add_argument("--width", type=int, default=1280, help="Stream width px (default: 1280)")
    parser.add_argument("--fps", type=int, default=30, help="Target stream FPS (default: 30)")
    parser.add_argument("--quality", type=int, default=65, help="JPEG quality 30-90 (default: 65)")
    parser.add_argument("--monitor", type=int, default=1, help="Monitor index for mss (default: 1)")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Force simulation mode (dry-run inputs + demo stream)",
    )
    return parser.parse_args(argv)


async def run_server_forever(args: argparse.Namespace) -> None:
    app = Gta6BridgeApp(
        force_simulate=args.simulate,
        stream_config=StreamConfig(
            width=args.width,
            fps=args.fps,
            quality=args.quality,
            monitor=args.monitor,
        ),
    )
    await app.start(args.host, args.port)
    ips = discover_local_ips()
    print("\n" + "=" * 64)
    print("  GTA6 · LarpCity MatePad 虚拟键鼠 & 画面直连服务已启动")
    print("=" * 64)
    print(f"  输入引擎 : {app.backend.name}")
    print(f"  画面采集 : {app.streamer.backend_name} ({args.width}px @ {args.fps}fps, Q={args.quality})")
    print("  在华为 MatePad 浏览器打开以下任意直连地址：")
    for ip in ips:
        print(f"    -> http://{ip}:{app.server.bound_port}")
    print("  提示：全屏游玩点击顶部【全屏】；若改用 ToDesk 分屏，可一键关闭画面流。")
    print("  按 Ctrl+C 停止服务（会自动释放全部虚拟按键）。")
    print("=" * 64 + "\n", flush=True)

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
