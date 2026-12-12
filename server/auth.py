"""Session cookie authentication with 6-digit one-time pairing code and rate limiting."""

from __future__ import annotations

import hmac
import secrets
import time
from collections import deque
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Deque, Dict, Optional, Set, Tuple

COOKIE_NAME = "vt_session"


class PairingAuthManager:
    """Protects both WebRTC signaling and WebSocket input with HttpOnly session cookies."""

    def __init__(
        self,
        pairing_code: Optional[str] = None,
        code_file: Optional[Path] = None,
        max_attempts_per_min: int = 8,
    ) -> None:
        self.pairing_code = pairing_code or f"{secrets.randbelow(1_000_000):06d}"
        self.code_file = code_file
        self.max_attempts_per_min = max_attempts_per_min
        self._sessions: Dict[str, str] = {}
        self._used_codes: Set[str] = set()
        self._failed_attempts: Dict[str, Deque[float]] = {}
        self._write_code()

    def _write_code(self) -> None:
        if self.code_file is not None:
            self.code_file.parent.mkdir(parents=True, exist_ok=True)
            self.code_file.write_text(self.pairing_code + "\n", encoding="utf-8")

    def extract_session_token(self, headers: Dict[str, str]) -> Optional[str]:
        cookie_hdr = headers.get("cookie", "")
        if not cookie_hdr:
            return None
        jar = SimpleCookie()
        try:
            jar.load(cookie_hdr)
        except Exception:
            return None
        morsel = jar.get(COOKIE_NAME)
        return morsel.value if morsel else None

    def is_authenticated(self, headers: Dict[str, str], client_ip: str) -> bool:
        token = self.extract_session_token(headers)
        if not token or not token.isascii():
            return False
        for valid in self._sessions:
            if hmac.compare_digest(token, valid) and self._sessions[valid] == client_ip:
                return True
        return False

    def verify_and_issue_session(self, code: str, client_ip: str) -> Tuple[bool, str, Optional[str]]:
        """Validate 6-digit pairing code with per-IP rate limiting; returns (ok, message, token)."""
        now = time.monotonic()
        bucket = self._failed_attempts.setdefault(client_ip, deque())
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= self.max_attempts_per_min:
            return False, "尝试次数过多，请 1 分钟后再试", None

        cleaned = "".join(ch for ch in str(code) if ch in "0123456789")
        if len(cleaned) != len(self.pairing_code) or not hmac.compare_digest(
            cleaned, self.pairing_code
        ):
            bucket.append(now)
            remaining = max(0, self.max_attempts_per_min - len(bucket))
            return False, f"配对码错误（剩余 {remaining} 次机会）", None

        bucket.clear()
        self._used_codes.add(self.pairing_code)
        while self.pairing_code in self._used_codes:
            self.pairing_code = f"{secrets.randbelow(1_000_000):06d}"
        self._write_code()
        return True, "配对成功", self.issue_session(client_ip)

    def issue_session(self, client_ip: str) -> str:
        # Only the latest paired tablet can use the keyboard and video.
        self._sessions.clear()
        token = secrets.token_urlsafe(32)
        self._sessions[token] = client_ip
        return token

    def revoke_session(self, headers: Dict[str, str]) -> None:
        token = self.extract_session_token(headers)
        if token:
            self._sessions.pop(token, None)

    def make_set_cookie(self, token: str, max_age: int = 86400 * 7) -> str:
        return f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}"

    def make_clear_cookie(self) -> str:
        return f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
