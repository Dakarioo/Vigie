"""Shared fixtures. Every test runs offline, against the local demonstration server."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from vigie.demo.server import DemoServer
from vigie.engine import VigieEngine
from vigie.models.config import Settings, SourceConfig
from vigie.storage.database import Database


class FakeClock:
    """Controlled wall clock: time only moves when a test says so."""

    def __init__(self) -> None:
        self.now = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)  # a Monday

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class Sleeper:
    """Records the requested waits instead of sleeping."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sleeper() -> Sleeper:
    return Sleeper()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    opened = Database.open(tmp_path / "vigie.db", create=True)
    yield opened
    opened.close()


@pytest.fixture
async def server() -> AsyncIterator[DemoServer]:
    async with DemoServer() as running:
        yield running


@pytest.fixture
def settings(tmp_path: Path, server: DemoServer) -> Settings:
    return Settings(
        database=str(tmp_path / "vigie.db"),
        demo_server_port=server.port,
        default_timeout_seconds=5,
        max_response_size_mb=1,
        log_file=None,
    )


@pytest.fixture
async def engine(
    settings: Settings, clock: FakeClock, sleeper: Sleeper
) -> AsyncIterator[VigieEngine]:
    async with VigieEngine.open(settings, create=True, clock=clock, sleep=sleeper) as opened:
        yield opened


@pytest.fixture
def add_source(engine: VigieEngine, server: DemoServer) -> Callable[..., str]:
    """Register a source reading ``path`` on the demonstration server."""

    def add(path: str, identifier: str = "source", **options: Any) -> str:
        values: dict[str, Any] = {
            "id": identifier,
            "name": identifier,
            "url": path if path.startswith("http") else server.url(path),
            "format": "json",
            "retry": {"jitter": False},
            **options,
        }
        engine.registry.add(SourceConfig.model_validate(values))
        return identifier

    return add
