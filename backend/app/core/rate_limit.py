"""In-memory sliding-window rate limiter.

State is per process. Running several workers needs a shared store such as Redis.
"""

import math
import time
from collections import deque
from collections.abc import Callable

from app.core.exceptions import RateLimitedError


class RateLimiter:
    def __init__(self, window_seconds: int = 60, clock: Callable[[], float] = time.monotonic):
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._last_sweep = clock()

    def check(self, key: str, limit: int) -> None:
        """Record a request for ``key``, raising RateLimitedError if over ``limit``."""
        now = self._clock()
        self._sweep(now)
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= self._window:
            hits.popleft()
        if len(hits) >= limit:
            raise RateLimitedError(retry_after=max(1, math.ceil(self._window - (now - hits[0]))))
        hits.append(now)

    def _sweep(self, now: float) -> None:
        """Drop idle keys so the table does not grow without bound."""
        if now - self._last_sweep < self._window:
            return
        self._last_sweep = now
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= self._window]:
            del self._hits[key]
