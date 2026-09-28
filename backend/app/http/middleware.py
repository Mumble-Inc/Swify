"""HTTP rate-limit middleware. WebSocket upgrades are limited in the socket route."""

from __future__ import annotations

from app.http.limits import RateGate

_TOO_MANY = b'{"detail":"Too many requests"}'
_TOO_LARGE = b'{"detail":"Request too large"}'


class RateLimitMiddleware:
    def __init__(self, app, gate: RateGate) -> None:
        self.app = app
        self.gate = gate

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            ip = self.gate.client_ip(scope)
            method = scope.get("method", "GET")
            path = scope.get("path", "/")
            if not self.gate.allow_http(method, path, ip):
                await _json(send, 429, _TOO_MANY, retry_after=True)
                return
            if method in {"POST", "PUT", "PATCH"}:
                body, too_large = await _read_body(
                    receive, self.gate.max_body_bytes
                )
                if too_large:
                    await _json(send, 413, _TOO_LARGE, retry_after=False)
                    return
                receive = _replay(body)
        await self.app(scope, receive, send)


def _replay(body: bytes):
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    return receive


async def _read_body(receive, limit: int) -> tuple[bytes, bool]:
    chunks: list[bytes] = []
    total = 0
    while True:
        message = await receive()
        if message["type"] != "http.request":
            continue
        chunk = message.get("body") or b""
        total += len(chunk)
        if total > limit:
            return b"", True
        chunks.append(chunk)
        if not message.get("more_body"):
            return b"".join(chunks), False


async def _json(send, status: int, body: bytes, *, retry_after: bool) -> None:
    headers = [(b"content-type", b"application/json")]
    if retry_after:
        headers.append((b"retry-after", b"60"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
