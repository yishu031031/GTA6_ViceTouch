"""A local, opt-in Tailscale device binding. Never trust HTTP forwarding headers."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("gta6.device")


@dataclass(frozen=True)
class Device:
    peer_ip: str
    local_ip: str
    stable_id: str
    user_id: str
    cli: str
    privacy_screen: bool = False
    sleep_displays_on_exit: bool = False

    @classmethod
    def load(cls, path: Path):
        if not path.exists():
            return None
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        item = cls(**cfg)
        net = ipaddress.ip_network("100.64.0.0/10")
        if (type(item.privacy_screen) is not bool or type(item.sleep_displays_on_exit) is not bool
                or (item.sleep_displays_on_exit and not item.privacy_screen)
                or not item.stable_id or not item.user_id or not Path(item.cli).is_absolute()
                or item.peer_ip == item.local_ip
                or any(ipaddress.ip_address(ip) not in net for ip in (item.peer_ip, item.local_ip))):
            raise ValueError("Invalid trusted device configuration")
        return item

    def classify(self, status: dict) -> str:
        host = status.get("Self") or {}
        if (status.get("BackendState") != "Running" or not host.get("Online")
                or self.local_ip not in (host.get("TailscaleIPs") or [])
                or str(host.get("UserID")) != self.user_id):
            return "unknown"
        matches = [p for p in (status.get("Peer") or {}).values()
                   if self.peer_ip in (p.get("TailscaleIPs") or [])]
        if len(matches) != 1:
            return "unknown"
        peer = matches[0]
        if (peer.get("ID") != self.stable_id or str(peer.get("UserID")) != self.user_id
                or not peer.get("Online") or peer.get("Expired")):
            return "unknown"
        if not peer.get("Active"):
            return "pending"
        # Relay names the home DERP even when a direct path is active.
        if peer.get("PeerRelay") or not peer.get("CurAddr"):
            return "relay"
        return "direct"

    def local_status(self) -> str:
        try:
            data = subprocess.run(
                [self.cli, "status", "--json"], capture_output=True, check=True, timeout=1.5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            return self.classify(json.loads(data.stdout))
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            log.warning("Cannot verify tablet route. Controls and media are paused.")
            return "unknown"


class RouteCheck:
    """Share only brief snapshots. No pings or connections to the tablet."""
    def __init__(self, device: Device):
        self.device = device
        self._lock = asyncio.Lock()
        self.route = "unknown"
        self.updated = 0.0

    async def read(self, refresh=False) -> str:
        async with self._lock:
            if refresh or time.monotonic() - self.updated >= 0.25:
                new = await asyncio.to_thread(self.device.local_status)
                if self.route != new:
                    log.info("Tablet network state: %s", new)
                self.route = new
                self.updated = time.monotonic()
            return self.route
