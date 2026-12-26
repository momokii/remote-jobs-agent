"""Per-source sliding-window rate limiter with 429 cooldown."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from remote_jobs_agent.errors import RateLimitError

WINDOW_SECONDS = 60.0


class RateLimiter:
    def __init__(self, *, clock: Callable[[], float] | None = None) -> None:
        self.clock = clock or time.monotonic
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._cooldown_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def consume(self, source: str, limit_per_minute: int) -> None:
        with self._lock:
            now = self.clock()
            cooldown = self._cooldown_until.get(source)
            if cooldown is not None:
                if now < cooldown:
                    raise RateLimitError(
                        "source cooldown active", retry_after=max(1, int(cooldown - now))
                    )
                del self._cooldown_until[source]
            events = self._events[source]
            while events and now - events[0] >= WINDOW_SECONDS:
                events.popleft()
            if len(events) >= max(1, limit_per_minute):
                retry_after = max(1, int(WINDOW_SECONDS - (now - events[0])))
                raise RateLimitError("source rate limit reached", retry_after=retry_after)
            events.append(now)

    def notify_429(self, source: str, retry_after: int | None = None) -> None:
        with self._lock:
            seconds = min(300, max(1, retry_after or 60))
            self._cooldown_until[source] = self.clock() + seconds
