from asyncio import timeout
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


@dataclass(frozen=True)
class Limits:
    per_minute: int = 5
    per_hour: int = 20
    provider_per_hour: int = 60
    concurrent: int = 2
    body_bytes: int = 65_536

    @classmethod
    def from_settings(cls, settings: dict) -> "Limits":
        defaults = cls()
        values = {}
        for field, suffix in (
            ("per_minute", "ANALYSES_PER_MINUTE"),
            ("per_hour", "ANALYSES_PER_HOUR"),
            ("provider_per_hour", "AI_CALLS_PER_HOUR"),
            ("concurrent", "MAX_CONCURRENT_ANALYSES"),
            ("body_bytes", "MAX_BODY_BYTES"),
        ):
            name = f"YOUPULSE_{suffix}"
            try:
                value = int(settings.get(name) or getattr(defaults, field))
            except (ValueError, TypeError):
                raise ValueError(f"{name} deve ser um inteiro válido.") from None
            if value < 0 or (value == 0 and field != "provider_per_hour"):
                raise ValueError(f"{name} está fora do intervalo permitido.")
            values[field] = value
        return cls(**values)


class AnalysisLimits:
    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self._lock = Lock()
        self._clients: dict[str, deque[float]] = {}
        self._provider: deque[float] = deque()
        self._active = 0
        self._next_cleanup = 0.0
        self._provider_retry_at = 0.0

    @staticmethod
    def _expire(queue: deque[float], cutoff: float) -> None:
        while queue and queue[0] <= cutoff:
            queue.popleft()

    def _admit(self, client: str) -> int:
        now = monotonic()
        cutoff = now - 3600
        if now >= self._next_cleanup:
            self._clients = {key: queue for key, queue in self._clients.items() if queue[-1] > cutoff}
            self._next_cleanup = now + 60
        if client not in self._clients and len(self._clients) >= 10_000:
            return 60
        queue = self._clients.setdefault(client, deque())
        self._expire(queue, cutoff)
        if len(queue) >= self.limits.per_hour:
            return max(1, ceil(queue[0] + 3600 - now))
        if len(queue) >= self.limits.per_minute:
            wait = queue[-self.limits.per_minute] + 60 - now
            if wait > 0:
                return ceil(wait)
        queue.append(now)
        self._active += 1
        return 0

    @contextmanager
    def analysis(self, client: str):
        with self._lock:
            wait = 2 if self._active >= self.limits.concurrent else self._admit(client)
        try:
            yield wait
        finally:
            if not wait:
                with self._lock:
                    self._active -= 1

    def reserve_provider_call(self) -> bool:
        with self._lock:
            now = monotonic()
            self._expire(self._provider, now - 3600)
            if now < self._provider_retry_at or len(self._provider) >= self.limits.provider_per_hour:
                return False
            self._provider.append(now)
            return True

    def pause_provider(self, seconds: int) -> None:
        with self._lock:
            self._provider_retry_at = max(self._provider_retry_at, monotonic() + seconds)


class RequestProtection:
    def __init__(self, app: ASGIApp, limits: AnalysisLimits, origins: list[str]) -> None:
        self.app = app
        self.limits = limits
        self.origins = frozenset(origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is not None and origin not in self.origins:
            await JSONResponse({"detail": "Origem não permitida."}, 403)(scope, receive, send)
            return

        path = scope["path"].rstrip("/")
        analysis = path in {"/api/analyze", "/analyses"} or (
            path.startswith(("/api/scenarios/", "/scenarios/")) and path.endswith("/run")
        )
        if analysis:
            peer = scope.get("client")
            with self.limits.analysis(peer[0] if peer else "unknown") as wait:
                if wait:
                    response = JSONResponse(
                        {"detail": "Muitas análises em andamento ou no período. Aguarde e tente novamente."},
                        429, headers={"Retry-After": str(wait)},
                    )
                    await response(scope, receive, send)
                    return
                await self._read_body(scope, receive, send)
        else:
            await self._read_body(scope, receive, send)

    async def _read_body(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = bytearray()
        try:
            async with timeout(5):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > self.limits.limits.body_bytes:
                        await JSONResponse({"detail": "O corpo da requisição é muito grande."}, 413)(scope, receive, send)
                        return
                    body.extend(chunk)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            await JSONResponse({"detail": "Tempo excedido ao receber a requisição."}, 408)(scope, receive, send)
            return

        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


class SecurityHeaders:
    def __init__(self, app: ASGIApp, production: bool) -> None:
        self.app = app
        self.production = production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def secure_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                headers["Cache-Control"] = "no-store"
                if self.production:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
                docs = scope["path"] in {"/docs", "/docs/oauth2-redirect", "/redoc"}
                headers["Content-Security-Policy"] = (
                    "frame-ancestors 'none'; base-uri 'none'; object-src 'none'" if docs
                    else "default-src 'none'; frame-ancestors 'none'"
                )
            await send(message)

        await self.app(scope, receive, secure_send)
