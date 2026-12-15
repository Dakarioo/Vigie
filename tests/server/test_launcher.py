"""The real server on a real port: start, change feed, persistence and clean stop."""

from __future__ import annotations

import asyncio
import signal
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing

import httpx
import pytest

from vigie.errors import StorageError
from vigie.scheduling.lease import active_session
from vigie.storage.database import Database
from vigie.utils.clock import utc_now
from vigie_server import launcher
from vigie_server.launcher import serve


@asynccontextmanager
async def running(settings, monkeypatch, **options) -> AsyncIterator[httpx.AsyncClient]:
    """Server in this event loop, stopped the same way as with Ctrl+C."""
    servers = []

    class Recorded(launcher._Server):
        def __init__(self, *args) -> None:
            super().__init__(*args)
            servers.append(self)

    monkeypatch.setattr(launcher, "_Server", Recorded)
    address = asyncio.get_running_loop().create_future()
    task = asyncio.create_task(serve(settings, port=0, announce=address.set_result, **options))
    await asyncio.wait({task, address}, return_when=asyncio.FIRST_COMPLETED, timeout=15)
    if task.done():
        task.result()
    url = httpx.URL(address.result())
    base = f"http://127.0.0.1:{url.port}"
    async with httpx.AsyncClient(
        base_url=base, headers={"Origin": base}, follow_redirects=False, timeout=10
    ) as client:
        assert (await client.get(url)).status_code == 303
        yield client
    servers[0].handle_exit(signal.SIGINT, None)
    async with asyncio.timeout(8):
        await task


async def test_state_survives_a_restart(settings, monkeypatch, source):
    async with running(settings, monkeypatch) as client:
        assert (await client.get("/api/v1/monitoring")).json()["state"] == "stopped"
        await client.post("/api/v1/sources", json=source("catalogue"))
        check = (await client.post("/api/v1/sources/catalogue/check")).json()
        await client.post("/api/v1/monitoring/start")
    with closing(Database.open(settings.database)) as database:
        assert active_session(database, utc_now()) is None, "the scheduler was released"
    async with running(settings, monkeypatch) as client:
        detail = (await client.get("/api/v1/sources/catalogue")).json()
        assert detail["source"]["last_check"]
        assert (await client.get(f"/api/v1/checks/{check['run_id']}")).status_code == 200
        status = (await client.get("/api/v1/monitoring")).json()
        assert status["state"] == "stopped", "a restart never starts the collection"


async def test_monitoring_starts_only_with_its_option(settings, monkeypatch):
    async with running(settings, monkeypatch, monitor=True) as client:
        assert (await client.get("/api/v1/monitoring")).json()["state"] == "active"


async def test_the_feed_is_a_standard_event_stream(settings, monkeypatch, source):
    async with (
        running(settings, monkeypatch) as client,
        asyncio.timeout(10),
        client.stream("GET", "/api/v1/events") as stream,
    ):
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.aiter_lines()
        assert await anext(lines) == "event: status"
        assert '"state":"stopped"' in await anext(lines)
        await client.post("/api/v1/sources", json=source("catalogue"))
        async for line in lines:
            if line == "event: data":
                break


async def test_an_open_stream_does_not_delay_the_stop(settings, monkeypatch):
    opened = asyncio.Event()

    async def follow(client: httpx.AsyncClient) -> None:
        async with client.stream("GET", "/api/v1/events") as stream:
            async for _ in stream.aiter_lines():
                opened.set()

    async with running(settings, monkeypatch) as client:
        follower = asyncio.create_task(follow(client))
        await asyncio.wait_for(opened.wait(), 5)
        follower.cancel()
        await asyncio.wait([follower])


async def test_a_busy_port_is_explained(settings):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        with pytest.raises(StorageError, match="déjà utilisé"):
            await serve(settings, port=busy.getsockname()[1])


async def test_only_a_page_closed_by_the_browser_is_silent(caplog):
    class Transport:
        def _call_connection_lost(self, error: Exception) -> None:
            raise error

        def other(self, error: Exception) -> None:
            raise error

    loop = asyncio.get_running_loop()
    loop.set_exception_handler(launcher.ignore_closed_pages)
    transport = Transport()
    loop.call_soon(transport._call_connection_lost, ConnectionResetError())
    await asyncio.sleep(0)
    assert caplog.records == []

    loop.call_soon(transport._call_connection_lost, ValueError("unexpected"))
    loop.call_soon(transport.other, ConnectionResetError())
    await asyncio.sleep(0)
    assert len(caplog.records) == 2
