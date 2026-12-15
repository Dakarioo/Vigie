"""Tell the open pages that something changed, without running any verification.

``PRAGMA data_version`` changes as soon as another connection writes to the database. Watching
it covers this server as well as a ``vigie`` command run in a terminal, at a negligible cost.
Pages receive a topic, then read again only what they display.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator, Callable
from contextlib import closing, suppress
from pathlib import Path

from vigie.errors import ConflictError

MAX_SUBSCRIBERS = 30
PING_SECONDS = 15.0


class ChangeFeed:
    def __init__(
        self, path: Path, activity: Callable[[], object], *, poll_seconds: float = 1.0
    ) -> None:
        self._path = path
        self._activity = activity
        self._poll = poll_seconds
        self._subscribers: set[_Subscriber] = set()
        self._watcher: asyncio.Task[None] | None = None
        self._closed = False

    def publish(self, topic: str) -> None:
        for subscriber in self._subscribers:
            subscriber.notify(topic)

    def ensure_capacity(self) -> None:
        """To be called before answering: an open stream can no longer report an error."""
        if self._closed or len(self._subscribers) >= MAX_SUBSCRIBERS:
            raise ConflictError("Trop de pages sont ouvertes sur cette application.")

    async def subscribe(self, ping_seconds: float = PING_SECONDS) -> AsyncIterator[str | None]:
        """Topics to refresh. ``None`` is sent regularly to prove that the link is alive."""
        subscriber = _Subscriber()
        self._subscribers.add(subscriber)
        if self._watcher is None:
            self._watcher = asyncio.create_task(self._watch())
        try:
            yield "status"
            while not self._closed:
                for topic in await subscriber.wait(ping_seconds):
                    yield topic
        finally:
            self._subscribers.discard(subscriber)
            if not self._subscribers and self._watcher:
                self._watcher.cancel()
                self._watcher = None

    async def _watch(self) -> None:
        uri = f"{self._path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=0)) as link:
            version = self._version(link)
            activity = self._activity()
            while True:
                await asyncio.sleep(self._poll)
                if (current := self._version(link)) != version:
                    version = current
                    self.publish("data")
                if (now := self._activity()) != activity:
                    activity = now
                    self.publish("status")

    @staticmethod
    def _version(link: sqlite3.Connection) -> int | None:
        """Read in the event loop: a few microseconds, and never a wait for a lock."""
        try:
            return int(link.execute("PRAGMA data_version").fetchone()[0])
        except sqlite3.OperationalError:  # busy: the next reading will tell
            return None

    async def close(self) -> None:
        self._closed = True
        for subscriber in self._subscribers:
            subscriber.notify(None)
        if self._watcher:
            self._watcher.cancel()
            with suppress(asyncio.CancelledError):
                await self._watcher
            self._watcher = None


class _Subscriber:
    """Pending topics of one page. Repeated notifications are merged."""

    def __init__(self) -> None:
        self._topics: set[str] = set()
        self._ready = asyncio.Event()

    def notify(self, topic: str | None) -> None:
        if topic:
            self._topics.add(topic)
        self._ready.set()

    async def wait(self, at_most: float) -> list[str | None]:
        try:
            async with asyncio.timeout(at_most):
                await self._ready.wait()
        except TimeoutError:
            return [None]
        self._ready.clear()
        topics, self._topics = sorted(self._topics), set()
        return list(topics)
