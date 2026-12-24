"""Small dependencies shared by routes: the clock, the rate limiter and the caller's address."""

import time
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Request

from app.ratelimit import RateLimiter

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


def get_now(request: Request) -> datetime:
    clock: Clock = getattr(request.app.state, "clock", utcnow)
    return clock()


def get_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter | None = getattr(request.app.state, "limiter", None)
    if limiter is None:  # create_app always sets one. This is a fallback for odd test setups.
        limiter = request.app.state.limiter = RateLimiter(time.monotonic)
    return limiter


def client_ip(request: Request) -> str:
    # The socket address only. X-Forwarded-For is not trusted, because a caller can write it.
    # Behind a reverse proxy (M12), start uvicorn with --proxy-headers and the proxy's address.
    return request.client.host if request.client else "unknown"
