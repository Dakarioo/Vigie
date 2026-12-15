"""Limits on the actions that send requests or read a lot of data."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable


class TooManyRequestsError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__()
        self.retry_after = retry_after


class RateLimiter:
    """At most ``count`` calls over a sliding window, for the whole server."""

    def __init__(
        self, count: int, seconds: float = 60, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._count = count
        self._seconds = seconds
        self._clock = clock
        self._calls: deque[float] = deque()

    def spend(self) -> None:
        now = self._clock()
        while self._calls and now - self._calls[0] >= self._seconds:
            self._calls.popleft()
        if len(self._calls) >= self._count:
            raise TooManyRequestsError(int(self._seconds - (now - self._calls[0])) + 1)
        self._calls.append(now)
