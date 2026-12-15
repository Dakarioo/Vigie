"""Everything that lives as long as the server: the user's workspace and the demonstration."""

from __future__ import annotations

import asyncio

from vigie.engine import VigieEngine
from vigie.errors import ConflictError
from vigie.utils.clock import utc_now
from vigie_server.runtime.demo import DemoSpace
from vigie_server.runtime.workspace import Workspace


class DemoInactiveError(ConflictError):
    pass


class Runtime:
    def __init__(self, engine: VigieEngine, *, demo: DemoSpace | None = None) -> None:
        self.main = Workspace(engine)
        self.started_at = utc_now()
        self.demo = demo or DemoSpace()

    def demo_workspace(self) -> Workspace:
        if self.demo.workspace is None:
            raise DemoInactiveError("Le mode démonstration n'est pas démarré.")
        return self.demo.workspace

    async def end_streams(self) -> None:
        """Called first when the server stops: an open stream would delay the shutdown."""
        await self.main.feed.close()
        if self.demo.workspace:
            await self.demo.workspace.feed.close()

    async def close(self) -> None:
        await asyncio.gather(self.demo.stop(), self.main.close())
