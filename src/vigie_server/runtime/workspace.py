"""A workspace is an engine, its monitoring and its change feed, on one database."""

from __future__ import annotations

import asyncio
from pathlib import Path

from vigie.engine import VigieEngine
from vigie_server.runtime.feed import ChangeFeed
from vigie_server.runtime.monitor import Monitor
from vigie_server.security.limits import RateLimiter


class Workspace:
    def __init__(self, engine: VigieEngine, *, demo: bool = False) -> None:
        self.engine = engine
        self.demo = demo
        self.feed = ChangeFeed(Path(engine.database.path), lambda: engine.running)
        self.monitor = Monitor(engine, lambda: self.feed.publish("status"))
        self.checks = RateLimiter(60)
        self.sweeps = RateLimiter(6)
        self.probes = RateLimiter(20)
        self.heavy = RateLimiter(60)  # exports, reports and imports
        self.probing = asyncio.Semaphore(2)

    async def close(self) -> None:
        """End of the streams first, then of the verifications, then of the database."""
        await self.feed.close()
        await self.monitor.close()
        await self.engine.close()
