"""Foreground monitoring service built on APScheduler.

APScheduler only decides *when* to run. The state lives in the database, so restarting the
service resumes from the last verification of each source:

* a source whose next verification is still ahead keeps its schedule;
* a late source is checked once, whatever the number of missed verifications;
* late sources are spread over a short period instead of starting all at once.

Only one service can work on a database at a time, see ``lease``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from apscheduler.events import EVENT_JOB_MAX_INSTANCES, JobSubmissionEvent
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from vigie.engine import VigieEngine
from vigie.errors import NotFoundError, VigieError
from vigie.models.config import DEFAULT_INTERVAL_SECONDS, SourceConfig
from vigie.models.enums import Trigger
from vigie.models.results import CheckResult
from vigie.scheduling.lease import HEARTBEAT_SECONDS, MonitorKind, MonitorLease
from vigie.storage.repository import Repository
from vigie.utils.logs import log_event

logger = logging.getLogger("vigie.scheduler")

ResultListener = Callable[[CheckResult], None]

_RELOAD_JOB = "vigie:reload"
_PURGE_JOB = "vigie:purge"
_HEARTBEAT_JOB = "vigie:heartbeat"


@dataclass(frozen=True, slots=True)
class ScheduledSource:
    source_id: str
    name: str
    next_run_at: datetime | None
    running: bool


class MonitoringService:
    def __init__(
        self,
        engine: VigieEngine,
        *,
        on_result: ResultListener | None = None,
        interval_for: Callable[[SourceConfig], float] | None = None,
        reload_seconds: float = 30,
        catch_up_spread_seconds: float = 30,
        shutdown_grace_seconds: float = 10,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
        kind: MonitorKind = MonitorKind.LIBRARY,
    ) -> None:
        self._engine = engine
        self._on_result = on_result
        self._interval_for = interval_for or _configured_interval
        self._reload_seconds = reload_seconds
        self._spread = catch_up_spread_seconds
        self._grace = shutdown_grace_seconds
        self._scheduler = AsyncIOScheduler(
            timezone="UTC",
            job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None},
        )
        self._scheduler.add_listener(self._on_overlap, EVENT_JOB_MAX_INSTANCES)
        self._sources: dict[str, tuple[SourceConfig, float]] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._active = False
        self._ending: asyncio.Task[None] | None = None
        self._heartbeat_seconds = heartbeat_seconds
        self._lease = MonitorLease(engine.database, engine.clock, kind)
        self.started = False
        # Set once the service no longer works, whether it was asked to stop or not.
        self.ended = asyncio.Event()

    async def run(self, stop: asyncio.Event) -> None:
        """Monitor until ``stop`` is set, then finish or cancel the work in progress."""
        await self.start()
        waiting = [asyncio.create_task(event.wait()) for event in (stop, self.ended)]
        try:
            await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in waiting:
                task.cancel()
            await self.stop()

    async def start(self) -> None:
        """Raise ``ConflictError`` when another service already monitors this database."""
        await asyncio.to_thread(self._lease.acquire)
        self._active = True
        self._scheduler.start(paused=True)
        await self.reload()
        self._scheduler.add_job(
            self.reload, IntervalTrigger(seconds=self._reload_seconds), id=_RELOAD_JOB
        )
        self._scheduler.add_job(
            self._purge,
            IntervalTrigger(days=1),
            id=_PURGE_JOB,
            next_run_time=self._engine.clock(),
        )
        self._scheduler.add_job(
            self._heartbeat, IntervalTrigger(seconds=self._heartbeat_seconds), id=_HEARTBEAT_JOB
        )
        self._scheduler.resume()
        self.started = True
        log_event(logger, logging.INFO, "service.started", sources=len(self._sources))

    async def stop(self) -> None:
        """No new verification starts. Those in progress get a limited time to finish."""
        if not self._active:
            return
        self._active = False
        self._scheduler.remove_all_jobs()
        pending = set(self._tasks)
        if pending:
            _, late = await asyncio.wait(pending, timeout=self._grace)
            for task in late:
                task.cancel()
            if late:
                await asyncio.wait(late)
        self._scheduler.shutdown(wait=False)
        await asyncio.sleep(0)  # APScheduler stops during the next loop iteration
        self.started = False
        try:
            await asyncio.to_thread(self._lease.release)
        except VigieError as error:
            # The session expires by itself: stopping must not fail for that reason.
            log_event(logger, logging.ERROR, "service.release_failed", reason=error.message)
        self.ended.set()
        log_event(logger, logging.INFO, "service.stopped", interrupted=len(pending) and len(late))

    async def _heartbeat(self) -> None:
        try:
            kept = await asyncio.to_thread(self._lease.renew)
        except VigieError as error:
            log_event(logger, logging.ERROR, "service.heartbeat_failed", reason=error.message)
            return
        if not kept and self._active:
            log_event(logger, logging.ERROR, "service.lease_lost")
            # In a separate task: stopping cancels the jobs of the scheduler, this one included.
            self._ending = asyncio.create_task(self.stop())

    async def reload(self) -> None:
        """Align the schedule with the stored sources, modified or not by another process."""
        try:
            registered = await asyncio.to_thread(self._engine.registry.all, enabled_only=True)
            last_runs = await asyncio.to_thread(self._last_runs)
        except VigieError as error:
            log_event(logger, logging.ERROR, "service.reload_failed", reason=error.message)
            return
        current = {source.config.id: source.effective for source in registered}
        for source_id in self._sources.keys() - current.keys():
            self._scheduler.remove_job(source_id)
            del self._sources[source_id]
        now = self._engine.clock()
        late: list[tuple[SourceConfig, float]] = []
        for source_id, source in current.items():
            interval = self._interval_for(source)
            known = self._sources.get(source_id)
            if known and known[1] == interval:
                self._sources[source_id] = (source, interval)
                continue
            last = last_runs.get(source_id)
            due = last + timedelta(seconds=interval) if last else now
            if due > now:
                self._schedule(source, interval, due)
            else:
                late.append((source, interval))
        for position, (source, interval) in enumerate(late):
            # Spread over the shortest of the configured period and the source interval.
            delay = min(self._spread, interval) * position / len(late)
            self._schedule(source, interval, now + timedelta(seconds=delay))

    def _schedule(self, source: SourceConfig, interval: float, first: datetime) -> None:
        self._sources[source.id] = (source, interval)
        self._scheduler.add_job(
            self._tick,
            IntervalTrigger(seconds=interval, start_date=first),
            args=[source.id],
            id=source.id,
            replace_existing=True,
            next_run_time=first,
        )

    def _last_runs(self) -> dict[str, datetime]:
        with self._engine.database.read() as session:
            states = {
                source_id: Repository(session).state(source_id).last_run_at
                for source_id in [source.config.id for source in self._engine.registry.all()]
            }
        return {source_id: moment for source_id, moment in states.items() if moment}

    async def _tick(self, source_id: str) -> None:
        task = asyncio.ensure_future(self._verify(source_id))
        self._tasks.add(task)
        try:
            await asyncio.shield(task)
        finally:
            task.add_done_callback(self._tasks.discard)

    async def _verify(self, source_id: str) -> None:
        """A failure of one source must never stop the service."""
        try:
            result = await self._engine.check_source(source_id, Trigger.SCHEDULED)
        except NotFoundError:
            return  # removed by another process, the next reload will unschedule it
        except VigieError as error:
            log_event(
                logger, logging.ERROR, "check.error", source_id=source_id, reason=error.message
            )
            return
        except Exception:
            logger.exception("check.crashed", extra={"fields": {"source_id": source_id}})
            return
        if self._on_result:
            self._on_result(result)

    def _on_overlap(self, event: JobSubmissionEvent) -> None:
        log_event(logger, logging.WARNING, "check.skipped_overlap", source_id=event.job_id)

    async def _purge(self) -> None:
        try:
            await asyncio.to_thread(self._engine.purge)
        except VigieError as error:
            log_event(logger, logging.ERROR, "history.purge_failed", reason=error.message)

    def schedule(self) -> list[ScheduledSource]:
        """Planned verifications, soonest first."""
        running = self._engine.running
        items = []
        for source_id, (source, _) in self._sources.items():
            job = self._scheduler.get_job(source_id)
            items.append(
                ScheduledSource(
                    source_id,
                    source.name,
                    getattr(job, "next_run_time", None) if job else None,
                    source_id in running,
                )
            )
        return sorted(items, key=lambda item: (item.next_run_at is None, item.next_run_at or 0))


def _configured_interval(source: SourceConfig) -> float:
    return float(source.interval_seconds or DEFAULT_INTERVAL_SECONDS)
