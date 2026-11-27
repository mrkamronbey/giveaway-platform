"""Fixed-window rate limiting middleware (Redis-backed, in-memory fallback)."""
from __future__ import annotations

import logging
import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings

log = logging.getLogger(__name__)


class _MemoryCounter:
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))

    async def hit(self, key: str, window: int) -> int:
        now_window = int(time.time()) // window
        win, count = self._data[key]
        count = count + 1 if win == now_window else 1
        self._data[key] = (now_window, count)
        if len(self._data) > 50_000:  # crude memory bound
            self._data.clear()
        return count


class _RedisCounter:
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis

        self._redis = redis.from_url(url)

    async def hit(self, key: str, window: int) -> int:
        bucket = f"rl:{key}:{int(time.time()) // window}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, window + 1)
            count, _ = await pipe.execute()
        return int(count)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        settings = get_settings()
        self.general = settings.RATE_LIMIT_PER_MINUTE
        self.login = settings.LOGIN_RATE_LIMIT_PER_MINUTE
        self.counter = _RedisCounter(settings.REDIS_URL) if settings.REDIS_URL else _MemoryCounter()
        self._fallback = _MemoryCounter()

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path.startswith("/api/health") or path.startswith("/api/media/"):
            return await call_next(request)
        ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
        is_auth = path.startswith("/api/auth/login") or path.startswith("/api/auth/telegram-webapp")
        limit = self.login if is_auth else self.general
        key = f"{'auth' if is_auth else 'api'}:{ip}"
        try:
            count = await self.counter.hit(key, 60)
        except Exception:  # noqa: BLE001 - redis outage must not take the API down
            log.warning("rate limiter backend unavailable, using memory")
            count = await self._fallback.hit(key, 60)
        if count > limit:
            return JSONResponse({"detail": "Juda ko'p so'rov. Birozdan so'ng urinib ko'ring."}, status_code=429, headers={"Retry-After": "60"})
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
