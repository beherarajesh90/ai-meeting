"""A small in-memory sliding-window limiter.

State lives in this process, so with several backend processes each one counts on its own. That
is fine for the single-process deployment in the design. A shared store would replace this class
if the backend ever scales out.
"""

import hashlib
import math
import time
from collections import deque
from collections.abc import Callable

from app.errors import AppError

MAX_KEYS = 10_000


def key_part(value: str) -> str:
    """Short digest for use inside a key, so addresses are not kept in memory in clear text."""
    return hashlib.sha256(value.encode()).hexdigest()[:16]


class RateLimiter:
    def __init__(
        self, monotonic: Callable[[], float] = time.monotonic, max_keys: int = MAX_KEYS
    ) -> None:
        self._monotonic = monotonic
        self._max_keys = max_keys
        self._events: dict[str, deque[float]] = {}
        self._windows: dict[str, float] = {}

    def _prune(self, key: str, window: float, now: float) -> deque[float] | None:
        events = self._events.get(key)
        if events is None:
            return None
        while events and events[0] <= now - window:
            events.popleft()
        if not events:
            del self._events[key]
            self._windows.pop(key, None)
            return None
        return events

    def retry_after(self, key: str, limit: int, window: float) -> int | None:
        """Seconds until a call is allowed again, or None when the key is under its limit.
        Does not record anything."""
        now = self._monotonic()
        events = self._prune(key, window, now)
        if events is None or len(events) < limit:
            return None
        return max(1, math.ceil(events[0] + window - now))

    def hit(self, key: str, window: float) -> None:
        now = self._monotonic()
        events = self._prune(key, window, now)
        if events is None:
            if len(self._events) >= self._max_keys:
                self._make_room(now)
            events = self._events.setdefault(key, deque())
        self._windows[key] = window
        events.append(now)

    def check_and_hit(self, key: str, limit: int, window: float) -> int | None:
        wait = self.retry_after(key, limit, window)
        if wait is None:
            self.hit(key, window)
        return wait

    def clear(self, key: str) -> None:
        self._events.pop(key, None)
        self._windows.pop(key, None)

    def _make_room(self, now: float) -> None:
        for key in list(self._events):
            self._prune(key, self._windows.get(key, 0.0), now)
        # Still full: forget the oldest keys. A burst of distinct keys cannot grow memory.
        while len(self._events) >= self._max_keys:
            oldest = next(iter(self._events))
            self.clear(oldest)


def rate_limited(retry_after: int) -> AppError:
    return AppError(
        429,
        "rate_limited",
        "Too many attempts. Try again later.",
        {"retry_after_seconds": retry_after},
        headers={"Retry-After": str(retry_after)},
    )
