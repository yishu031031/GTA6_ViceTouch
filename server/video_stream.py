"""Low-latency on-demand screen capture engine (DXGI dxcam -> mss -> demo fallback)."""

from __future__ import annotations

import io
import logging
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger("gta6.video")

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

try:
    import mss  # type: ignore
except ImportError:
    mss = None  # type: ignore

try:
    import dxcam  # type: ignore
except ImportError:
    dxcam = None  # type: ignore


@dataclass
class StreamConfig:
    width: int = 1280
    fps: int = 30
    quality: int = 65
    monitor: int = 1


class ScreenCaptureStreamer:
    """Captures the Windows desktop/game screen on demand with zero-queue latest-frame delivery."""

    def __init__(self, config: Optional[StreamConfig] = None, force_demo: bool = False) -> None:
        self.config = config or StreamConfig()
        self.force_demo = force_demo
        self.backend_name = self._detect_backend()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._subscribers = 0
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._latest_frame: Optional[bytes] = None
        self._frame_id: int = 0
        self._capture_ms: float = 0.0
        self._actual_fps: float = 0.0

    def _detect_backend(self) -> str:
        if self.force_demo:
            return "demo"
        if sys.platform == "win32" and dxcam is not None and Image is not None:
            return "dxcam"
        if mss is not None and Image is not None:
            return "mss"
        return "demo"

    def status(self) -> dict:
        return {
            "backend": self.backend_name,
            "active": self._running,
            "subscribers": self._subscribers,
            "width": self.config.width,
            "fps": self.config.fps,
            "quality": self.config.quality,
            "captureMs": round(self._capture_ms, 1),
            "actualFps": round(self._actual_fps, 1),
            "hasPillow": Image is not None,
            "hasMss": mss is not None,
            "hasDxcam": dxcam is not None,
        }

    def update_config(
        self,
        width: Optional[int] = None,
        fps: Optional[int] = None,
        quality: Optional[int] = None,
    ) -> dict:
        with self._lock:
            if width is not None:
                self.config.width = max(480, min(1920, int(width)))
            if fps is not None:
                self.config.fps = max(10, min(60, int(fps)))
            if quality is not None:
                self.config.quality = max(30, min(90, int(quality)))
        return self.status()

    def subscribe(self) -> None:
        with self._lock:
            self._subscribers += 1
            if not self._running:
                self._running = True
                self._thread = threading.Thread(
                    target=self._capture_loop, name="screen-capture", daemon=True
                )
                self._thread.start()
                logger.info("Video capture started (backend=%s)", self.backend_name)

    def unsubscribe(self) -> None:
        with self._lock:
            self._subscribers = max(0, self._subscribers - 1)
            if self._subscribers == 0 and self._running:
                self._running = False
                self._cond.notify_all()
                logger.info("Video capture stopped (0 active viewers -> 0% overhead)")

    def shutdown(self) -> None:
        with self._lock:
            self._subscribers = 0
            self._running = False
            self._cond.notify_all()

    def get_frame_after(self, last_id: int, timeout: float = 0.5) -> Tuple[int, Optional[bytes]]:
        with self._cond:
            if self._frame_id == last_id and self._running:
                self._cond.wait(timeout=timeout)
            if self._frame_id != last_id and self._latest_frame is not None:
                return self._frame_id, self._latest_frame
            return last_id, None

    def _encode_pil_jpeg(self, img: "Image.Image", width: int, quality: int) -> bytes:
        if img.width > width:
            target_h = max(2, int(img.height * (width / img.width)))
            img = img.resize((width, target_h), Image.BILINEAR)
        if img.mode != "RGB":
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=False, subsampling="4:2:0")
        return buf.getvalue()

    def _capture_loop(self) -> None:
        camera = None
        sct = None
        frame_counter = 0
        fps_window_start = time.monotonic()
        fps_window_frames = 0

        try:
            if self.backend_name == "dxcam":
                try:
                    camera = dxcam.create(output_color="RGB")
                except Exception as exc:
                    logger.warning("dxcam init failed (%s), falling back to mss/demo", exc)
                    self.backend_name = "mss" if (mss is not None and Image is not None) else "demo"

            if self.backend_name == "mss":
                sct = mss.mss()

            while True:
                with self._lock:
                    if not self._running:
                        break
                    cfg_w = self.config.width
                    cfg_fps = self.config.fps
                    cfg_q = self.config.quality
                    cfg_mon = self.config.monitor

                t0 = time.monotonic()
                jpeg_bytes: Optional[bytes] = None

                if self.backend_name == "dxcam" and camera is not None and Image is not None:
                    arr = camera.grab()
                    if arr is not None:
                        img = Image.fromarray(arr)
                        jpeg_bytes = self._encode_pil_jpeg(img, cfg_w, cfg_q)
                elif self.backend_name == "mss" and sct is not None and Image is not None:
                    monitors = sct.monitors
                    mon_idx = cfg_mon if cfg_mon < len(monitors) else 1
                    raw = sct.grab(monitors[mon_idx])
                    img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                    jpeg_bytes = self._encode_pil_jpeg(img, cfg_w, cfg_q)
                else:
                    jpeg_bytes = self._render_demo_frame(frame_counter, cfg_w, cfg_q)

                elapsed = time.monotonic() - t0
                if jpeg_bytes is not None:
                    frame_counter += 1
                    fps_window_frames += 1
                    now = time.monotonic()
                    if now - fps_window_start >= 1.0:
                        self._actual_fps = fps_window_frames / (now - fps_window_start)
                        fps_window_frames = 0
                        fps_window_start = now
                    with self._cond:
                        self._latest_frame = jpeg_bytes
                        self._frame_id += 1
                        self._capture_ms = elapsed * 1000.0
                        self._cond.notify_all()

                sleep_time = max(0.002, (1.0 / cfg_fps) - elapsed)
                time.sleep(sleep_time)
        except Exception as exc:
            logger.exception("Screen capture loop error: %s", exc)
        finally:
            if sct is not None:
                try:
                    sct.close()
                except Exception:
                    pass
            if camera is not None:
                try:
                    del camera
                except Exception:
                    pass

    def _render_demo_frame(self, idx: int, width: int, quality: int) -> Optional[bytes]:
        """Generates a lightweight demo frame when running without capture deps (e.g. macOS preview)."""
        if Image is not None and ImageDraw is not None:
            w = min(width, 960)
            h = int(w * 9 / 16)
            img = Image.new("RGB", (w, h), (16, 22, 34))
            draw = ImageDraw.Draw(img)
            cx = int((w * 0.5) + (idx % 120 - 60) * 2)
            cy = int(h * 0.48)
            draw.rectangle([24, 24, w - 24, h - 24], outline=(46, 204, 173), width=2)
            draw.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], outline=(245, 166, 35), width=3)
            draw.text((48, 48), f"GTA6 LarpCity Preview Stream  |  Frame #{idx}", fill=(220, 240, 250))
            draw.text((48, 76), "Install mss + Pillow on Windows PC for live game capture", fill=(140, 175, 195))
            return self._encode_pil_jpeg(img, w, quality)
        # If Pillow is not installed (e.g. bare stdlib preview), return None so UI shows preview canvas
        return None
