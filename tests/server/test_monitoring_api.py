"""Monitoring control: real scheduler, real reservations, explicit start."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import pytest

from vigie.engine import VigieEngine
from vigie.scheduling.lease import MonitorKind
from vigie.scheduling.service import MonitoringService
from vigie_server.runtime.monitor import MonitorState

API = "/api/v1"


async def eventually(condition: Callable[[], object], seconds: float = 5) -> None:
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.02)


async def test_nothing_is_collected_before_the_user_asks(client, source, server):
    await client.post(f"{API}/sources", json=source("catalogue"))
    status = (await client.get(f"{API}/monitoring")).json()
    assert (status["state"], status["next_checks"]) == ("stopped", [])
    for path in ("overview", "sources", "journal", "sources/catalogue/signals"):
        assert (await client.get(f"{API}/{path}")).status_code == 200
    assert server.requests == []


async def test_start_and_stop_act_on_the_real_scheduler(client, source, server, runtime):
    await client.post(f"{API}/sources", json=source("catalogue"))
    started = (await client.post(f"{API}/monitoring/start")).json()
    assert started["state"] == "active"
    assert [item["source_id"] for item in started["next_checks"]] == ["catalogue"]
    await eventually(lambda: server.requests)
    assert (await client.post(f"{API}/monitoring/start")).status_code == 409

    await client.post(f"{API}/sources", json=source("marees", interval_seconds=900))
    planned = (await client.get(f"{API}/monitoring")).json()["next_checks"]
    assert {item["source_id"] for item in planned} == {"catalogue", "marees"}

    stopped = (await client.post(f"{API}/monitoring/stop")).json()
    assert (stopped["state"], stopped["next_checks"]) == ("stopped", [])
    assert stopped["last_stopped_at"]
    assert (await client.post(f"{API}/monitoring/stop")).status_code == 200
    titles = [item["title"] for item in (await client.get(f"{API}/journal")).json()["entries"]]
    assert "Surveillance démarrée" in titles and "Surveillance arrêtée" in titles


async def test_two_schedulers_never_share_a_database(client, settings, runtime):
    """« vigie watch » and the application exclude each other, in both directions."""
    async with VigieEngine.open(settings) as other:
        watch = MonitoringService(other, kind=MonitorKind.CLI)
        await watch.start()
        status = (await client.get(f"{API}/monitoring")).json()
        assert (status["state"], status["external"]["kind"]) == ("stopped", "cli")
        refused = await client.post(f"{API}/monitoring/start")
        assert refused.status_code == 409
        assert runtime.main.monitor.state is MonitorState.STOPPED
        await watch.stop()

        assert (await client.post(f"{API}/monitoring/start")).status_code == 200
        from vigie.errors import ConflictError

        with pytest.raises(ConflictError):
            await MonitoringService(other, kind=MonitorKind.CLI).start()


async def test_a_lost_monitoring_is_reported_as_an_error(client, runtime):
    await client.post(f"{API}/monitoring/start")
    service = runtime.main.monitor._service
    await service.stop()
    await eventually(lambda: runtime.main.monitor.state is MonitorState.ERROR)
    status = (await client.get(f"{API}/monitoring")).json()
    assert status["state"] == "error" and status["error"]
    assert (await client.post(f"{API}/monitoring/stop")).json()["state"] == "stopped"


async def test_a_sweep_runs_in_the_background_one_at_a_time(client, source, runtime):
    assert (await client.post(f"{API}/monitoring/check-all")).status_code == 409
    await client.post(f"{API}/sources", json=source("lente", "/slow"))
    started = await client.post(f"{API}/monitoring/check-all")
    assert (started.status_code, started.json()) == (202, {"sources": 1})
    assert (await client.post(f"{API}/monitoring/check-all")).status_code == 409
    await eventually(lambda: runtime.main.engine.running)
    status = (await client.get(f"{API}/monitoring")).json()
    assert status["sweeping"] and [item["name"] for item in status["running"]] == ["Lente"]
    busy = await client.post(f"{API}/sources/lente/check")
    assert busy.json()["error"] == "overlap", "the same source is never verified twice at once"
    await eventually(lambda: not runtime.main.monitor.sweeping)
    overview = (await client.get(f"{API}/overview")).json()["overview"]
    assert overview["available"] == 1


async def test_the_feed_announces_changes_without_causing_any(source, runtime, server, client):
    feed = runtime.main.feed
    topics: list[str | None] = []

    async def listen() -> None:
        async for topic in feed.subscribe():
            topics.append(topic)

    listener = asyncio.create_task(listen())
    await eventually(lambda: "status" in topics)
    await client.post(f"{API}/sources", json=source("catalogue"))
    await eventually(lambda: "data" in topics)
    assert server.requests == []
    await runtime.end_streams()
    await asyncio.wait_for(listener, 2)
