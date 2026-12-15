"""The application under test, with its real engine and the local demonstration server."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from vigie.demo.server import DemoServer
from vigie.engine import VigieEngine
from vigie.models.config import Settings
from vigie_server.main import create_app
from vigie_server.runtime.app_runtime import Runtime
from vigie_server.security.session import LocalSession

PORT = 8710
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture
async def runtime(settings: Settings) -> AsyncIterator[Runtime]:
    """Real clock: the scheduler and the replay of the demonstration depend on it."""
    opened = Runtime(VigieEngine.open(settings, create=True))
    yield opened
    await opened.close()


@pytest.fixture
def session() -> LocalSession:
    return LocalSession(PORT, "test-token")


@pytest.fixture
def app(runtime: Runtime, session: LocalSession, tmp_path) -> FastAPI:
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><title>Vigie</title>", encoding="utf-8")
    (static / "assets" / "app-1a2b.js").write_text("export {}", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("hors du dossier", encoding="utf-8")
    return create_app(runtime.main.engine, session, PORT, runtime=runtime, static=static)


@pytest.fixture
async def anonymous(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url=BASE) as client:
        yield client


@pytest.fixture
async def client(app: FastAPI, session: LocalSession) -> AsyncIterator[httpx.AsyncClient]:
    """Same headers as the interface opened in a browser."""
    transport = httpx.ASGITransport(app, raise_app_exceptions=False)
    headers = {"Origin": BASE, "Sec-Fetch-Site": "same-origin"}
    async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=headers) as opened:
        opened.cookies.set(session.cookie_name, session.token)
        yield opened


@pytest.fixture
def source(server: DemoServer) -> Callable[..., dict[str, Any]]:
    """Body of a source creation, on a path of the local server."""

    def build(identifier: str, path: str = "/json/stable", **values: Any) -> dict[str, Any]:
        return {
            "id": identifier,
            "name": identifier.title(),
            "type": "rest_api",
            "format": "json",
            "url": server.url(path),
            **values,
        }

    return build
