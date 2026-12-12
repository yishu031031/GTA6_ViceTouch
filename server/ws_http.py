"""Minimal, zero-dependency asyncio HTTP/1.1 + RFC 6455 WebSocket server with TCP_NODELAY."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import mimetypes
import socket
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

logger = logging.getLogger("gta6.ws_http")

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OP_CONT = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA

EXTRA_MIME_TYPES = {
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def compute_ws_accept(ws_key: str) -> str:
    digest = hashlib.sha1((ws_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_ws_frame(opcode: int, payload: bytes) -> bytes:
    """Encode an unmasked server->client RFC 6455 WebSocket frame."""
    header = bytearray([0x80 | (opcode & 0x0F)])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + payload


class WebSocketConnection:
    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        path: str,
        query: str,
        headers: Dict[str, str],
        peer: str,
    ) -> None:
        self.reader = reader
        self.writer = writer
        self.path = path
        self.query = query
        self.headers = headers
        self.peer = peer
        self.peer_ip = peer.rsplit(":", 1)[0]
        self.closed = False
        self._write_lock = asyncio.Lock()

    async def send_text(self, text: str) -> None:
        await self._send_frame(OP_TEXT, text.encode("utf-8"))

    async def send_json(self, obj: dict) -> None:
        await self.send_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))

    async def send_binary(self, data: bytes) -> None:
        await self._send_frame(OP_BINARY, data)

    async def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self.closed:
            return
        frame = encode_ws_frame(opcode, payload)
        async with self._write_lock:
            if self.closed:
                return
            self.writer.write(frame)
            await self.writer.drain()

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed:
            return
        try:
            payload = struct.pack("!H", code) + reason.encode("utf-8")[:120]
            await self._send_frame(OP_CLOSE, payload)
        except Exception:
            pass
        self.closed = True
        try:
            self.writer.close()
            await self.writer.wait_closed()
        except Exception:
            pass

    async def recv(self, max_size: int = 8192) -> Optional[Tuple[int, bytes]]:
        """Read next complete text/binary message; returns None on close."""
        frag_opcode: Optional[int] = None
        frag_chunks = bytearray()

        while not self.closed:
            try:
                head = await self.reader.readexactly(2)
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                self.closed = True
                return None

            b0, b1 = head[0], head[1]
            fin = (b0 & 0x80) != 0
            opcode = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            length = b1 & 0x7F
            if not masked or b0 & 0x70 or (opcode >= 8 and (not fin or length > 125)):
                await self.close(1002, "Invalid frame")
                return None

            try:
                if length == 126:
                    length = struct.unpack("!H", await self.reader.readexactly(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", await self.reader.readexactly(8))[0]

                if length > max_size:
                    await self.close(1009, "Message too big")
                    return None

                mask_key = await self.reader.readexactly(4) if masked else b""
                raw = await self.reader.readexactly(length) if length else b""
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                self.closed = True
                return None

            if masked and raw:
                payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(raw))
            else:
                payload = raw

            if opcode == OP_CLOSE:
                await self.close(1000)
                return None
            if opcode == OP_PING:
                try:
                    await self._send_frame(OP_PONG, payload)
                except Exception:
                    self.closed = True
                    return None
                continue
            if opcode == OP_PONG:
                continue

            if opcode in (OP_TEXT, OP_BINARY):
                if fin and frag_opcode is None:
                    return opcode, payload
                frag_opcode = opcode
                frag_chunks = bytearray(payload)
            elif opcode == OP_CONT:
                if frag_opcode is None:
                    await self.close(1002, "Unexpected continuation frame")
                    return None
                frag_chunks.extend(payload)
                if len(frag_chunks) > max_size:
                    await self.close(1009, "Fragmented message too big")
                    return None
                if fin:
                    out_op = frag_opcode
                    out_data = bytes(frag_chunks)
                    frag_opcode = None
                    frag_chunks.clear()
                    return out_op, out_data
            else:
                await self.close(1002, "Unsupported opcode")
                return None

        return None


@dataclass
class HttpRequest:
    method: str
    path: str
    query: str
    headers: Dict[str, str]
    body: bytes
    peer: str
    peer_ip: str
    local_ip: str = ""


@dataclass
class HttpResponse:
    status: int = 200
    reason: str = "OK"
    body: bytes = b""
    content_type: str = "text/plain; charset=utf-8"
    headers: Dict[str, str] = field(default_factory=dict)
    cookies: List[str] = field(default_factory=list)

    @classmethod
    def json(
        cls,
        data: dict,
        status: int = 200,
        headers: Optional[Dict[str, str]] = None,
        cookies: Optional[List[str]] = None,
    ) -> "HttpResponse":
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        reasons = {
            200: "OK",
            201: "Created",
            400: "Bad Request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Not Found",
            429: "Too Many Requests",
            500: "Internal Server Error",
            502: "Bad Gateway",
            503: "Service Unavailable",
        }
        return cls(
            status=status,
            reason=reasons.get(status, "OK" if status < 400 else "Error"),
            body=body,
            content_type="application/json; charset=utf-8",
            headers=dict(headers or {}),
            cookies=list(cookies or []),
        )

    @classmethod
    def file(cls, file_path: Path) -> "HttpResponse":
        suffix = file_path.suffix.lower()
        ctype = EXTRA_MIME_TYPES.get(suffix)
        if not ctype:
            guessed, _ = mimetypes.guess_type(str(file_path))
            ctype = guessed or "application/octet-stream"
        return cls(
            status=200,
            reason="OK",
            body=file_path.read_bytes(),
            content_type=ctype,
            headers={"Cache-Control": "no-cache"},
        )

    @classmethod
    def not_found(cls, msg: str = "Not Found") -> "HttpResponse":
        return cls(status=404, reason="Not Found", body=msg.encode("utf-8"))

    @classmethod
    def unauthorized(cls, msg: str = "Unauthorized") -> "HttpResponse":
        return cls.json({"ok": False, "error": msg}, status=401)


HttpHandler = Callable[[HttpRequest], Awaitable[HttpResponse]]
WsHandler = Callable[[WebSocketConnection], Awaitable[None]]
WsAuthCheck = Callable[[str, Dict[str, str], str, str], Awaitable[bool]]


class AsyncWsHttpServer:
    def __init__(
        self,
        http_handler: HttpHandler,
        ws_routes: Dict[str, WsHandler],
        ws_auth_check: Optional[WsAuthCheck] = None,
    ) -> None:
        self.http_handler = http_handler
        self.ws_routes = ws_routes
        self.ws_auth_check = ws_auth_check
        self._server: Optional[asyncio.base_events.Server] = None
        self.bound_port: int = 0

    async def start(self, host: str, port: int) -> None:
        self._server = await asyncio.start_server(self._handle_client, host, port)
        sockets = self._server.sockets or []
        if sockets:
            self.bound_port = sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        sock = writer.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
        local_ip = str((writer.get_extra_info("sockname") or ("",))[0])
        peer_info = writer.get_extra_info("peername")
        peer_ip = str(peer_info[0]) if peer_info else "unknown"
        peer = f"{peer_ip}:{peer_info[1]}" if peer_info else "unknown"

        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10.0)
        except Exception:
            writer.close()
            return

        lines = raw_head.decode("iso-8859-1", errors="replace").split("\r\n")
        if not lines or len(lines[0].split(" ")) < 2:
            writer.close()
            return

        parts = lines[0].split(" ")
        method = parts[0].upper()
        target = parts[1]
        try:
            parsed = urlsplit(target)
        except ValueError:
            await self._write_http(writer, HttpResponse(400, "Bad Request"))
            return
        path = parsed.path or "/"
        query = parsed.query

        headers: Dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                lk = k.strip().lower()
                val = v.strip()
                if lk == "cookie" and lk in headers:
                    headers[lk] = f"{headers[lk]}; {val}"
                else:
                    headers[lk] = val

        upgrade = headers.get("upgrade", "").lower()
        if method in ("POST", "DELETE") or upgrade == "websocket":
            origin = headers.get("origin")
            if origin is not None and origin != "http://" + headers.get("host", ""):
                await self._write_http(writer, HttpResponse(403, "Forbidden"))
                return
        if upgrade == "websocket" and path in self.ws_routes:
            if self.ws_auth_check and not await self.ws_auth_check(path, headers, peer_ip, local_ip):
                await self._write_http(writer, HttpResponse.unauthorized("Pairing required"))
                return

            ws_key = headers.get("sec-websocket-key", "")
            if not ws_key.isascii() or len(ws_key) != 24:
                await self._write_http(writer, HttpResponse(400, "Bad Request", b"Missing WS key"))
                return
            accept = compute_ws_accept(ws_key)
            handshake = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
            writer.write(handshake)
            await writer.drain()

            ws = WebSocketConnection(reader, writer, path, query, headers, peer)
            try:
                await self.ws_routes[path](ws)
            except (OSError, ConnectionError):
                pass
            except Exception as exc:
                logger.exception("WebSocket handler error on %s (%s): %s", path, peer, exc)
            finally:
                await ws.close()
                writer.close()
            return

        # Read request body if Content-Length is present
        body = b""
        content_len = 0
        try:
            content_len = int(headers.get("content-length", "0") or "0")
        except ValueError:
            content_len = 0
        if content_len > 1 * 1024 * 1024:
            await self._write_http(writer, HttpResponse(413, "Payload Too Large", b"Too large"))
            return
        if content_len > 0:
            try:
                body = await asyncio.wait_for(reader.readexactly(content_len), timeout=10.0)
            except Exception:
                writer.close()
                return

        req = HttpRequest(
            method=method,
            path=path,
            query=query,
            headers=headers,
            body=body,
            peer=peer,
            peer_ip=peer_ip,
            local_ip=local_ip,
        )
        try:
            resp = await self.http_handler(req)
        except Exception as exc:
            logger.exception("HTTP handler error on %s: %s", path, exc)
            resp = HttpResponse(500, "Internal Server Error", b"Internal Server Error")
        await self._write_http(writer, resp, head_only=(method == "HEAD"))

    async def _write_http(
        self, writer: asyncio.StreamWriter, resp: HttpResponse, head_only: bool = False
    ) -> None:
        hdrs = {
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Cache-Control": "no-store",
            "Content-Type": resp.content_type,
            "Content-Length": str(len(resp.body)),
            "Connection": "close",
        }
        hdrs.update(resp.headers)
        head_lines = [f"HTTP/1.1 {resp.status} {resp.reason}"]
        for k, v in hdrs.items():
            head_lines.append(f"{k}: {v}")
        for cookie in resp.cookies:
            head_lines.append(f"Set-Cookie: {cookie}")
        raw = ("\r\n".join(head_lines) + "\r\n\r\n").encode("iso-8859-1")
        try:
            writer.write(raw)
            if not head_only and resp.body:
                writer.write(resp.body)
            await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
