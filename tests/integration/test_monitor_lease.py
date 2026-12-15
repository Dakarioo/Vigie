"""A single scheduler per database, whatever the process."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from tests.conftest import FakeClock

from vigie import ConflictError, VigieEngine
from vigie.models.config import Settings
from vigie.scheduling.lease import (
    EXPIRY,
    MonitorKind,
    MonitorLease,
    StopReason,
    active_session,
)
from vigie.scheduling.service import MonitoringService
from vigie.storage.database import Database
from vigie.storage.tables import MonitorSessionRow


def test_second_scheduler_is_refused(database: Database, clock: FakeClock) -> None:
    first = MonitorLease(database, clock, MonitorKind.CLI)
    second = MonitorLease(database, clock, MonitorKind.APP)
    first.acquire()
    with pytest.raises(ConflictError, match="vigie watch"):
        second.acquire()
    first.release()
    second.acquire()
    current = active_session(database, clock())
    assert current is not None and current.kind is MonitorKind.APP


def test_a_dead_process_frees_the_database(database: Database, clock: FakeClock) -> None:
    dead = MonitorLease(database, clock, MonitorKind.CLI)
    dead.acquire()
    clock.advance(seconds=EXPIRY.total_seconds() + 1)
    assert active_session(database, clock()) is None
    MonitorLease(database, clock, MonitorKind.APP).acquire()
    assert not dead.renew()
    dead.release()  # must not close the session of the new holder
    assert active_session(database, clock()) is not None
    with database.read() as session:
        lost = session.get(MonitorSessionRow, 1)
        assert lost is not None
        assert lost.stop_reason == StopReason.LOST
        assert lost.stopped_at == clock() - EXPIRY - timedelta(seconds=1)


def test_heartbeats_keep_the_session(database: Database, clock: FakeClock) -> None:
    lease = MonitorLease(database, clock, MonitorKind.CLI)
    lease.acquire()
    for _ in range(5):
        clock.advance(seconds=30)
        assert lease.renew()
    assert active_session(database, clock()) is not None


async def test_two_services_cannot_run_together(settings: Settings) -> None:
    async with (
        VigieEngine.open(settings, create=True) as one,
        VigieEngine.open(settings) as two,
    ):
        first = MonitoringService(one, kind=MonitorKind.CLI)
        await first.start()
        with pytest.raises(ConflictError):
            await MonitoringService(two, kind=MonitorKind.APP).start()
        await first.stop()
        second = MonitoringService(two, kind=MonitorKind.APP)
        await second.start()
        await second.stop()


async def test_a_dispossessed_service_stops(settings: Settings) -> None:
    async with VigieEngine.open(settings, create=True) as engine:
        service = MonitoringService(engine, heartbeat_seconds=0.05)
        runner = asyncio.create_task(service.run(asyncio.Event()))
        async with asyncio.timeout(5):
            while not service.started:
                await asyncio.sleep(0.01)
            with engine.database.write() as session:
                row = session.get(MonitorSessionRow, 1)
                assert row is not None
                row.active, row.stopped_at = False, engine.clock()
            await runner
        assert service.ended.is_set() and not service.started
