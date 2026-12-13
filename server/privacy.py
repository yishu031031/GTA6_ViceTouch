"""Short-lived desktop privacy session, independent of the asyncio/network loop."""
from __future__ import annotations

import logging
import threading
import time

from .win_curtain import WinCurtain

log = logging.getLogger("gta6.privacy")
GRACE_SECONDS = 30.0


class PrivacyScreen:
    def __init__(self, factory=WinCurtain, clock=time.monotonic):
        self._clock, self._factory = clock, factory
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._deadline = 0.0
        self._waiting = False
        self._thread = None
        self._closing = False
        self.active = False
        self.interrupted = None

    def live(self):
        """Only renew on recent frames from an authenticated tablet."""
        with self._lock:
            if self._closing or self.interrupted:
                return
            self._deadline = self._clock() + GRACE_SECONDS
            self._waiting = False
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="privacy-screen")
                self._thread.start()
            self._wake.set()

    def disconnected(self):
        """Start the grace period once, even if a reconnect attempt fails repeatedly."""
        with self._lock:
            if self._deadline and not self._waiting:
                self._deadline = self._clock() + GRACE_SECONDS
                self._waiting = True
                self._wake.set()

    def restore(self):
        with self._lock:
            self._deadline = 0.0
            self._waiting = False
            self._wake.set()

    def acknowledge(self):
        with self._lock:
            self.interrupted = None

    def close(self):
        with self._lock:
            self._closing = True
            self._wake.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self):
        screen = None
        try:
            while True:
                self._wake.clear()
                with self._lock:
                    if self._closing:
                        return
                    if self._deadline and self._clock() >= self._deadline:
                        self._deadline = 0.0
                    wanted = bool(self._deadline)
                failure = None
                try:
                    if wanted:
                        if screen is None:
                            screen = self._factory()
                            screen.show()
                            self.active = True
                            log.info("Privacy covers active")
                        if not screen.poll():
                            failure = "hotkey"
                except Exception:
                    log.exception("Cannot establish desktop privacy")
                    failure = "error"
                if failure:
                    with self._lock:
                        self.interrupted = failure
                        self._deadline = 0.0
                    wanted = False
                if not wanted and screen is not None:
                    self.active = False
                    screen.close()
                    screen = None
                    log.info("Desktop restored")
                self._wake.wait(0.04 if screen is not None else None)
        finally:
            self.active = False
            if screen is not None:
                screen.close()
