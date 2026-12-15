"""Monitoring service. Intervals are shortened through ``interval_for``, never in the database."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from vigie import VigieEngine
from vigie.demo.server import DemoServer, json_step
from vigie.models.config import Settings
from vigie.models.enums import ErrorKind, Outcome, Trigger
from vigie.models.results import CheckResult
from vigie.scheduling.service import MonitoringService
from vigie.storage.repository import Repository
from vigie.utils.clock import utc_now

AddSource = Callable[..., str]


@pytest.fixture
async def engine(settings: Settings) -> AsyncIterator[VigieEngine]:
    """The scheduler relies on the real clock."""
    async with VigieEngine.open(settings, create=True) as opened:
        yield opened


async def wait_until(condition: Callable[[], Any]) -> None:
    async with asyncio.timeout(15):
        while not condition():
            await asyncio.sleep(0.01)


def service(engine: VigieEngine, results: list[CheckResult], **options: Any) -> MonitoringService:
    values = {"interval_for": lambda _: 0.1, "catch_up_spread_seconds": 0, **options}
    return MonitoringService(engine, on_result=results.append, **values)


async def test_periodic_verifications_and_clean_stop(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    for name in ("a", "b"):
        add_source("/json/stable", name)
    add_source("/json/stable", "disabled", enabled=False)
    results: list[CheckResult] = []
    stop = asyncio.Event()
    runner = asyncio.create_task(service(engine, results).run(stop))
    await wait_until(lambda: len(results) >= 6)
    stop.set()
    await runner
    requests = len(server.requests)
    await asyncio.sleep(0.3)
    assert len(server.requests) == requests  # nothing survives the stop
    assert {item.source_id for item in results} == {"a", "b"}
    assert {item.trigger for item in results} == {Trigger.SCHEDULED}
    assert {item.outcome for item in results} == {Outcome.AVAILABLE}


async def test_a_slow_source_never_overlaps_nor_delays_the_others(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/hang", json_step({}, delay=1))
    add_source("/hang", "slow")
    add_source("/json/stable", "fast")
    results: list[CheckResult] = []
    monitoring = service(engine, results)
    await monitoring.start()
    await wait_until(lambda: any(item.source_id == "slow" for item in results))
    await monitoring.stop()
    assert sum(item.source_id == "fast" for item in results) >= 3
    assert all(item.error is not ErrorKind.OVERLAP for item in results)


async def test_concurrency_is_limited(
    engine: VigieEngine, add_source: AddSource, settings: Settings, server: DemoServer
) -> None:
    server.add("/wait", json_step({}, delay=0.1))
    for index in range(8):
        add_source("/wait", f"s{index}")
    results: list[CheckResult] = []
    monitoring = service(engine, results, interval_for=lambda _: 60)
    await monitoring.start()
    await wait_until(lambda: len(results) == 8)
    await monitoring.stop()
    assert engine.collector.limiter.peak == settings.max_concurrent_per_host


async def test_stop_interrupts_what_exceeds_the_grace_period(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/hang", json_step({}, delay=30))
    add_source("/hang")
    monitoring = service(engine, [], shutdown_grace_seconds=0.1)
    await monitoring.start()
    await wait_until(lambda: server.requests)
    assert monitoring.schedule()[0].running
    async with asyncio.timeout(5):
        await monitoring.stop()
    with engine.database.read() as session:
        (run,) = Repository(session).runs("source")
    assert run.error is ErrorKind.INTERRUPTED


async def test_restart_resumes_the_schedule(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/json/stable", "recent")
    add_source("/json/stable", "never")
    await engine.check_source("recent")
    results: list[CheckResult] = []
    monitoring = service(engine, results, interval_for=lambda _: 3600)
    await monitoring.start()
    await wait_until(lambda: results)
    await asyncio.sleep(0.2)
    planned = {item.source_id: item.next_run_at for item in monitoring.schedule()}
    await monitoring.stop()
    assert [item.source_id for item in results] == ["never"]  # the other one is not due yet
    assert planned["recent"] is not None
    assert 3500 < (planned["recent"] - utc_now()).total_seconds() < 3600


async def test_late_sources_are_checked_once_and_spread(
    engine: VigieEngine, add_source: AddSource
) -> None:
    for index in range(3):
        add_source("/json/stable", f"s{index}")
    results: list[CheckResult] = []
    monitoring = service(engine, results, interval_for=lambda _: 3600, catch_up_spread_seconds=0.6)
    await monitoring.start()
    await wait_until(lambda: len(results) == 3)
    await monitoring.stop()
    starts = sorted(item.started_at for item in results)
    assert (starts[-1] - starts[0]).total_seconds() > 0.3


async def test_sources_changed_during_the_service(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/stable", "first")
    results: list[CheckResult] = []
    monitoring = service(engine, results, reload_seconds=0.1)
    await monitoring.start()
    await wait_until(lambda: results)
    add_source("/json/stable", "second")
    engine.registry.remove("first")
    await wait_until(lambda: any(item.source_id == "second" for item in results))
    await wait_until(lambda: [item.source_id for item in monitoring.schedule()] == ["second"])
    await monitoring.stop()
    await monitoring.stop()  # stopping twice is harmless


async def test_an_unexpected_error_does_not_stop_the_service(
    engine: VigieEngine, add_source: AddSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_source("/json/stable")
    original, calls = engine.check_source, 0

    async def unstable(*arguments: Any) -> CheckResult:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError
        return await original(*arguments)

    monkeypatch.setattr(engine, "check_source", unstable)
    results: list[CheckResult] = []
    monitoring = service(engine, results)
    await monitoring.start()
    await wait_until(lambda: results)
    await monitoring.stop()
    assert calls >= 2
