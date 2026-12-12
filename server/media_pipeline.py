"""NVENC + gfxcapture FFmpeg publisher + MediaMTX localhost-bound WebRTC pipeline & WHEP proxy."""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("gta6.media")

KNOWN_IMAGEIO_FFMPEG_PATHS = [
    Path(
        r"C:\Users\Administrator\miniconda3\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
    ),
]


def discover_ffmpeg_binary(explicit: Optional[str] = None) -> Optional[str]:
    """Prefer imageio_ffmpeg's bundled FFmpeg 9.0.2, then PATH ffmpeg."""
    if explicit and Path(explicit).is_file():
        return str(Path(explicit))

    try:
        import imageio_ffmpeg  # type: ignore

        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and Path(p).is_file():
            return p
    except Exception:
        pass

    for candidate in KNOWN_IMAGEIO_FFMPEG_PATHS:
        if candidate.is_file():
            return str(candidate)

    found = shutil.which("ffmpeg")
    return found


def discover_mediamtx_binary(root_dir: Path, explicit: Optional[str] = None) -> Optional[str]:
    if explicit and Path(explicit).is_file():
        return str(Path(explicit))
    for name in ("mediamtx.exe", "mediamtx"):
        local = root_dir / "bin" / name
        if local.is_file():
            return str(local)
    return shutil.which("mediamtx")


@dataclass
class MediaPipelineConfig:
    target_exe: str = "larp.exe"
    width: int = 1280
    height: int = 720
    capture_max_fps: int = 60
    output_fps: int = 30
    bitrate: str = "4M"
    preset: str = "p2"
    tune: str = "ull"
    gop: int = 30
    rtsp_port: int = 8554
    webrtc_http_port: int = 8889
    webrtc_media_port: int = 8189
    stream_path: str = "gta6"
    capture_mode: str = "window"  # "window" (gfxcapture window_exe) or "monitor"
    use_d3d11_direct: bool = False  # hwdownload->nv12 is safest; direct d3d11 optional


class MediaPipelineManager:
    """Manages local-only MediaMTX + FFmpeg gfxcapture NVENC publisher and proxies WHEP."""

    def __init__(
        self,
        root_dir: Path,
        advertise_ips: List[str],
        config: Optional[MediaPipelineConfig] = None,
        ffmpeg_bin: Optional[str] = None,
        mediamtx_bin: Optional[str] = None,
        force_simulate: bool = False,
    ) -> None:
        self.root_dir = root_dir
        self.runtime_dir = root_dir / "runtime"
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.advertise_ips = advertise_ips
        self.config = config or MediaPipelineConfig()
        self.force_simulate = force_simulate or (sys.platform != "win32")
        self.ffmpeg_bin = discover_ffmpeg_binary(ffmpeg_bin)
        self.mediamtx_bin = discover_mediamtx_binary(root_dir, mediamtx_bin)

        self._lock = threading.Lock()
        self._mtx_proc: Optional[subprocess.Popen] = None
        self._ff_proc: Optional[subprocess.Popen] = None
        self._active = False
        self._last_error: str = ""
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._whep_resources: Dict[str, str] = {}

    @property
    def mediamtx_config_path(self) -> Path:
        return self.runtime_dir / "mediamtx.yml"

    def write_mediamtx_config(self) -> Path:
        """Write locked-down MediaMTX config: RTSP & HTTP on 127.0.0.1 only, ICE on 8189."""
        hosts_yaml = "\n".join(f"  - {ip}" for ip in self.advertise_ips if ip and ip != "127.0.0.1")
        if not hosts_yaml:
            hosts_yaml = "  - 127.0.0.1"

        yml = f"""logLevel: warn
logDestinations: [stdout]

rtsp: yes
rtspAddress: 127.0.0.1:{self.config.rtsp_port}
rtspTransports: [tcp]

rtmp: no
hls: no
srt: no
api: no
metrics: no
pprof: no

webrtc: yes
webrtcAddress: 127.0.0.1:{self.config.webrtc_http_port}
webrtcAllowOrigins: ['*']
webrtcLocalUDPAddress: :{self.config.webrtc_media_port}
webrtcLocalTCPAddress: :{self.config.webrtc_media_port}
webrtcAdditionalHosts:
{hosts_yaml}

paths:
  {self.config.stream_path}:
    source: publisher
"""
        self.mediamtx_config_path.write_text(yml, encoding="utf-8")
        return self.mediamtx_config_path

    def build_ffmpeg_command(self, capture_mode: Optional[str] = None) -> List[str]:
        """Build exact FFmpeg 9.0.2 gfxcapture + h264_nvenc low-latency RTSP push command."""
        mode = capture_mode or self.config.capture_mode
        cfg = self.config
        exe_pattern = cfg.target_exe.replace(".", r"\.")
        if mode == "monitor":
            gfx = (
                f"gfxcapture=monitor_idx=0:max_framerate={cfg.capture_max_fps}"
                f":width={cfg.width}:height={cfg.height}"
                f":resize_mode=scale_aspect:scale_mode=bilinear"
                f":capture_cursor=true:display_border=false"
            )
        else:
            gfx = (
                f"gfxcapture=window_exe=(?i)^{exe_pattern}$:max_framerate={cfg.capture_max_fps}"
                f":width={cfg.width}:height={cfg.height}"
                f":resize_mode=scale_aspect:scale_mode=bilinear"
                f":capture_cursor=true:display_border=false"
            )

        if cfg.use_d3d11_direct:
            vf = f"{gfx}"
            pix_args: List[str] = []
        else:
            vf = f"{gfx},hwdownload,format=bgra,format=nv12"
            pix_args = ["-pix_fmt", "yuv420p"]

        rtsp_url = f"rtsp://127.0.0.1:{cfg.rtsp_port}/{cfg.stream_path}"
        return [
            self.ffmpeg_bin or "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "lavfi",
            "-i",
            vf,
            "-r",
            str(cfg.output_fps),
            "-c:v",
            "h264_nvenc",
            "-preset",
            cfg.preset,
            "-tune",
            cfg.tune,
            "-rc",
            "cbr",
            "-b:v",
            cfg.bitrate,
            "-maxrate",
            cfg.bitrate,
            "-bufsize",
            "2M",
            "-bf",
            "0",
            "-g",
            str(cfg.gop),
            "-zerolatency",
            "1",
            "-forced-idr",
            "1",
            "-profile:v",
            "baseline",
            *pix_args,
            "-an",
            "-f",
            "rtsp",
            "-rtsp_transport",
            "tcp",
            rtsp_url,
        ]

    def _port_open(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            return False

    def start(self) -> Tuple[bool, str]:
        with self._lock:
            if self._active:
                return True, "already_running"
            if self.force_simulate:
                self._active = True
                self._last_error = ""
                return True, "simulation_active"
            if not self.ffmpeg_bin:
                self._last_error = "未找到 FFmpeg 9.0.2"
                return False, self._last_error
            if not self.mediamtx_bin:
                self._last_error = "未找到 MediaMTX (bin/mediamtx.exe)"
                return False, self._last_error

            cfg_path = self.write_mediamtx_config()
            self._stop_event.clear()

            # 1. Launch MediaMTX bound strictly to 127.0.0.1 for HTTP/RTSP
            mtx_log = open(self.runtime_dir / "mediamtx.log", "wb")
            self._mtx_proc = subprocess.Popen(
                [self.mediamtx_bin, str(cfg_path)],
                stdout=mtx_log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            # Wait up to 3s for RTSP + WebRTC HTTP ports to listen
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                if self._mtx_proc.poll() is not None:
                    self._last_error = "MediaMTX 启动退出，请检查 runtime/mediamtx.log"
                    self._terminate_unlocked()
                    return False, self._last_error
                if self._port_open(self.config.rtsp_port) and self._port_open(
                    self.config.webrtc_http_port
                ):
                    break
                time.sleep(0.1)

            # 2. Launch FFmpeg gfxcapture -> h264_nvenc publisher
            ok, msg = self._start_ffmpeg_unlocked()
            if not ok:
                self._last_error = msg
                self._terminate_unlocked()
                return False, msg

            self._active = True
            self._last_error = ""
            self._monitor_thread = threading.Thread(
                target=self._watchdog_loop, name="media-watchdog", daemon=True
            )
            self._monitor_thread.start()
            return True, "started"

    def _start_ffmpeg_unlocked(self) -> Tuple[bool, str]:
        ff_log = open(self.runtime_dir / "ffmpeg.log", "wb")
        cmd = self.build_ffmpeg_command(self.config.capture_mode)
        logger.info("Starting FFmpeg NVENC pipeline: %s", " ".join(cmd))
        self._ff_proc = subprocess.Popen(
            cmd,
            stdout=ff_log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        time.sleep(0.8)
        if self._ff_proc.poll() is not None and self.config.capture_mode == "window":
            # If LarpCity window isn't open yet, gracefully fall back to monitor capture
            logger.warning("gfxcapture window mode exited; trying monitor fallback")
            cmd_mon = self.build_ffmpeg_command("monitor")
            self._ff_proc = subprocess.Popen(
                cmd_mon,
                stdout=ff_log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            time.sleep(0.6)
            if self._ff_proc.poll() is not None:
                return False, "FFmpeg gfxcapture/NVENC 启动失败，请查看 runtime/ffmpeg.log"
        return True, "ffmpeg_running"

    def _watchdog_loop(self) -> None:
        while not self._stop_event.wait(2.0):
            with self._lock:
                if not self._active:
                    return
                if self._ff_proc is not None and self._ff_proc.poll() is not None:
                    logger.warning("FFmpeg publisher exited; restarting...")
                    self._start_ffmpeg_unlocked()

    def stop(self) -> None:
        with self._lock:
            self._terminate_unlocked()

    def _terminate_unlocked(self) -> None:
        self._active = False
        self._stop_event.set()
        for proc_attr in ("_ff_proc", "_mtx_proc"):
            proc = getattr(self, proc_attr)
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                setattr(self, proc_attr, None)

    def status(self) -> dict:
        ff_alive = self._ff_proc is not None and self._ff_proc.poll() is None
        mtx_alive = self._mtx_proc is not None and self._mtx_proc.poll() is None
        return {
            "mode": "simulation" if self.force_simulate else "nvenc_webrtc",
            "active": self._active,
            "ffmpegPath": self.ffmpeg_bin or "",
            "mediamtxPath": self.mediamtx_bin or "",
            "ffmpegRunning": ff_alive,
            "mediamtxRunning": mtx_alive,
            "resolution": f"{self.config.width}x{self.config.height}",
            "outputFps": self.config.output_fps,
            "captureMaxFps": self.config.capture_max_fps,
            "bitrate": self.config.bitrate,
            "webrtcMediaPort": self.config.webrtc_media_port,
            "targetExe": self.config.target_exe,
            "lastError": self._last_error,
        }

    def proxy_whep_offer(self, sdp_offer: bytes) -> Tuple[int, bytes, Dict[str, str]]:
        """Forward authenticated WHEP SDP offer to localhost-only MediaMTX."""
        if self.force_simulate:
            return 503, b"WebRTC pipeline unavailable in simulation mode", {}

        ok, msg = self.start()
        if not ok:
            return 503, msg.encode("utf-8"), {}

        url = f"http://127.0.0.1:{self.config.webrtc_http_port}/{self.config.stream_path}/whep"
        # Retry briefly in case FFmpeg just pushed its first IDR keyframe
        last_err = b"MediaMTX WHEP not ready"
        for attempt in range(6):
            req = urllib.request.Request(
                url,
                data=sdp_offer,
                method="POST",
                headers={"Content-Type": "application/sdp"},
            )
            try:
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    answer = resp.read()
                    loc = resp.headers.get("Location", "")
                    out_headers: Dict[str, str] = {}
                    if loc:
                        sid = loc.rstrip("/").split("/")[-1]
                        self._whep_resources[sid] = loc
                        out_headers["X-WHEP-Session"] = sid
                    return resp.status, answer, out_headers
            except urllib.error.HTTPError as err:
                last_err = err.read() or str(err).encode("utf-8")
                if err.code in (404, 503) and attempt < 5:
                    time.sleep(0.45)
                    continue
                return err.code, last_err, {}
            except Exception as exc:
                last_err = str(exc).encode("utf-8")
                if attempt < 5:
                    time.sleep(0.4)
                    continue
                return 502, last_err, {}
        return 503, last_err, {}

    def proxy_whep_delete(self, session_id: str) -> Tuple[int, bytes]:
        if self.force_simulate or not session_id:
            return 200, b""
        loc = self._whep_resources.pop(session_id, "")
        if not loc:
            return 200, b""
        if loc.startswith("/"):
            url = f"http://127.0.0.1:{self.config.webrtc_http_port}{loc}"
        else:
            url = loc
        req = urllib.request.Request(url, method="DELETE")
        try:
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                return resp.status, resp.read()
        except Exception:
            return 200, b""
