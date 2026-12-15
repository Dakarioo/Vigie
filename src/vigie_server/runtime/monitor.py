"""Control of the monitoring service from the interface.

Monitoring lasts as long as this process and starts only when the user asks for it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from vigie.engine import VigieEngine
from vigie.errors import ConflictError, VigieError
from vigie.models.results import CheckResult
from vigie.scheduling.lease import MonitorKind, MonitorSession, active_session
from vigie.scheduling.service import MonitoringService, ScheduledSource
from vigie.utils.logs import log_event

logger = logging.getLogger("vigie.app")


class MonitorState(StrEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    ACTIVE = "active"
    STOPPING = "stopping"
    ERROR = "error"


class Monitor:
    def __init__(self, engine: VigieEngine, on_change: Callable[[], None]) -> None:
        self._engine = engine
        self._on_change = on_change
        self._service: MonitoringService | None = None
        self._supervision: asyncio.Task[None] | None = None
        self._sweep: asyncio.Task[list[CheckResult]] | None = None
        self._lock = asyncio.Lock()
        self.state = MonitorState.STOPPED
        self.error: str | None = None
        self.started_at: datetime | None = None

    def _set(self, state: MonitorState, error: str | None = None) -> None:
        self.state, self.error = state, error
        self._on_change()

    async def start(self) -> None:
        async with self._lock:
            if self._service is not None:
                raise ConflictError("La surveillance est déjà active.")
            self._set(MonitorState.STARTING)
            service = MonitoringService(self._engine, kind=MonitorKind.APP)
            try:
                await service.start()
            except ConflictError:
                self._set(MonitorState.STOPPED)
                raise
            except VigieError as error:
                await service.stop()
                self._set(MonitorState.ERROR, error.message)
                raise
            self._service, self.started_at = service, self._engine.clock()
            self._supervision = asyncio.create_task(self._supervise(service))
            self._set(MonitorState.ACTIVE)

    async def _supervise(self, service: MonitoringService) -> None:
        """Notice a service that ended without being asked to."""
        await service.ended.wait()
        if self._service is service and self.state is MonitorState.ACTIVE:
            self._service = self.started_at = None
            self._set(
                MonitorState.ERROR,
                "La surveillance s'est interrompue : un autre processus a pris le relais.",
            )
            log_event(logger, logging.ERROR, "monitoring.lost")

    async def stop(self) -> None:
        """Nothing happens when the monitoring is already stopped."""
        async with self._lock:
            service = self._service
            if service is None:
                if self.state is MonitorState.ERROR:
                    self._set(MonitorState.STOPPED)
                return
            self._set(MonitorState.STOPPING)
            try:
                await service.stop()
            finally:
                self._service = self.started_at = None
                if self._supervision:
                    self._supervision.cancel()
                self._set(MonitorState.STOPPED)

    async def reload(self) -> None:
        """Take a modified source into account immediately."""
        if self._service is not None:
            await self._service.reload()

    def check_all(self) -> None:
        """Verify every enabled source in the background, one sweep at a time."""
        if self.sweeping:
            raise ConflictError("Une vérification de toutes les sources est déjà en cours.")
        self._sweep = asyncio.create_task(self._engine.check_all())
        self._sweep.add_done_callback(self._sweep_done)
        self._on_change()

    def _sweep_done(self, task: asyncio.Task[list[CheckResult]]) -> None:
        if not task.cancelled() and (error := task.exception()):
            log_event(logger, logging.ERROR, "check_all.failed", reason=type(error).__name__)
        self._on_change()

    @property
    def sweeping(self) -> bool:
        return self._sweep is not None and not self._sweep.done()

    def schedule(self) -> list[ScheduledSource]:
        return self._service.schedule() if self._service else []

    def external(self) -> MonitorSession | None:
        """Scheduler of another process working on the same database."""
        if self._service is not None:
            return None
        return active_session(self._engine.database, self._engine.clock())

    async def close(self) -> None:
        if self._sweep and not self._sweep.done():
            self._sweep.cancel()
            await asyncio.wait([self._sweep])
        await self.stop()
