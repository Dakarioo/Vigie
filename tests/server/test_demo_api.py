"""Demonstration: real results of the engine, in a space separate from the user's data."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from vigie_server.runtime.demo import DemoState

API, DEMO = "/api/v1", "/api/demo/v1"


async def ready(client, runtime) -> None:
    async with asyncio.timeout(30):
        while runtime.demo.state is DemoState.PREPARING:
            await asyncio.sleep(0.05)
    status = (await client.get(f"{API}/demo")).json()
    assert status["state"] == "ready", status


@pytest.fixture
async def demo(client, runtime) -> None:
    await client.post(f"{API}/demo/start")
    await ready(client, runtime)


async def test_the_demonstration_shows_every_module(client, demo, runtime):
    overview = (await client.get(f"{DEMO}/overview", params={"period": "2h"})).json()
    statuses = {item["id"]: item["status"] for item in overview["sources"]}
    assert len(statuses) == 6
    assert statuses["marees"] == "unavailable"
    assert statuses["catalogue"] == statuses["escales"] == statuses["equipages"] == "degraded"
    assert statuses["stations"] == statuses["bulletins"] == "available"
    states = {state for item in overview["sources"] for state in item["timeline"]["states"]}
    assert {"available", "unavailable", "unobserved"} <= states, "the interruption is visible"

    incidents = (await client.get(f"{DEMO}/incidents/summary")).json()["by_state"]
    assert set(incidents) == {"open", "acknowledged", "resolved"}
    mutations = (await client.get(f"{DEMO}/mutations", params={"active": True})).json()
    assert {item["kind"] for item in mutations["items"]} >= {"type_changed", "field_added"}
    assert (await client.get(f"{DEMO}/monitoring")).json()["state"] == "active"
    assert (await client.get(f"{DEMO}/system/info")).json()["demo"] is True


async def test_the_figures_come_from_recorded_verifications(client, demo):
    """Counting the checks gives the displayed availability again: nothing is written by hand."""
    view = (await client.get(f"{DEMO}/sources/marees/signals", params={"period": "24h"})).json()
    page = (await client.get(f"{DEMO}/sources/marees/checks", params={"page_size": 200})).json()
    outcomes = [item["outcome"] for item in page["items"]]
    expected = outcomes.count("available") / len(outcomes)
    assert view["summary"]["availability"] == pytest.approx(expected)
    assert "unavailable" in outcomes


async def test_the_demonstration_is_isolated(client, source, demo, runtime):
    assert (await client.get(f"{API}/sources")).json()["configured"] == 0
    await client.post(f"{API}/sources", json=source("personnelle"))
    assert (await client.get(f"{DEMO}/sources/personnelle")).status_code == 404
    assert (await client.delete(f"{DEMO}/sources/stations")).status_code == 204

    space = runtime.demo
    folder, port = Path(space._folder), space._server.port
    user, demonstration = runtime.main.engine, space.workspace.engine
    assert user.database.path != demonstration.database.path
    assert user.settings.demo_server_port != port
    # The port of the demonstration is only reachable by its own engine.
    body = {**source("indiscrete"), "url": f"http://127.0.0.1:{port}/marees"}
    probe = await client.post(f"{API}/sources/probe", json=body)
    assert probe.json()["error"] == "blocked_destination"

    await client.post(f"{API}/demo/stop")
    assert not folder.exists()
    refused = await client.get(f"{DEMO}/sources")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "demo_inactive")
    assert (await client.get(f"{API}/sources")).json()["configured"] == 1


async def test_events_are_observed_by_the_engine(client, demo, runtime):
    cut = await client.post(f"{API}/demo/events/marees-coupure", json={"active": False})
    events = {item["id"]: item["active"] for item in cut.json()["events"]}
    assert events["marees-coupure"] is False
    last = (await client.get(f"{DEMO}/sources/marees")).json()["source"]["last_check"]
    assert last["outcome"] == "available"
    unknown = await client.post(f"{API}/demo/events/tempete", json={"active": True})
    assert unknown.status_code == 404

    await client.post(f"{DEMO}/monitoring/stop")
    await client.post(f"{API}/demo/reset")
    await ready(client, runtime)
    again = (await client.get(f"{API}/demo")).json()["events"]
    assert all(item["active"] for item in again), "the story starts again from the beginning"


async def test_leaving_during_the_preparation_releases_everything(client, runtime):
    await client.post(f"{API}/demo/start")
    await asyncio.sleep(0.3)
    stopped = await client.post(f"{API}/demo/stop")
    assert stopped.json()["state"] == "off"
    assert runtime.demo._folder is None and runtime.demo._server is None
