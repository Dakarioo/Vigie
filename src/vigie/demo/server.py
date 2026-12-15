"""Deterministic local HTTP server simulating healthy and faulty data sources.

Reserved for tests and demonstrations: it only listens on 127.0.0.1. Each path plays a list
of steps, one per request, and then repeats the last one. Two clients can follow the same
scenario independently by adding a different ``?run=`` parameter.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from hashlib import sha256
from typing import Any, Self
from urllib.parse import parse_qs, urlsplit

HOST = "127.0.0.1"
_REASONS = {200: "OK", 302: "Found", 304: "Not Modified", 404: "Not Found", 429: "Too Many"}

Body = bytes | Callable[[], bytes]


@dataclass(frozen=True, slots=True)
class Step:
    body: Body = b""
    status: int = 200
    content_type: str = "application/json"
    headers: dict[str, str] = field(default_factory=dict)
    delay: float = 0.0
    etag: bool = False
    drop: bool = False  # close the connection without answering
    raw: bytes | None = None  # bytes sent as is, to simulate an invalid HTTP answer


def json_step(document: Any, **options: Any) -> Step:
    return Step(body=json.dumps(document, ensure_ascii=False).encode(), **options)


def csv_step(text: str, **options: Any) -> Step:
    return Step(body=text.encode(), content_type="text/csv; charset=utf-8", **options)


def products(count: int = 20, **changes: Any) -> dict[str, Any]:
    """Catalog used by the scenarios. A change set to None removes the field."""
    items = []
    for index in range(1, count + 1):
        item: dict[str, Any] = {
            "id": index,
            "name": f"Produit {index}",
            "price": round(4.5 + index * 1.25, 2),
            "stock": {"quantity": index * 3, "warehouse": "Nord" if index % 2 else "Sud"},
            "tags": ["nouveau"] if index % 5 == 0 else [],
        }
        for name, change in changes.items():
            if change is None:
                item.pop(name, None)
            else:
                item[name] = change(item) if callable(change) else change
        items.append(item)
    return {"total": 480, "products": items}


_STATIONS = [("ST-01", "Dijon", 12.5), ("ST-02", "Lyon", 14.1), ("ST-03", "Lille", 9.8)]


def stations_csv(header: str = "station,ville,temperature,date", value: str = "{}") -> str:
    lines = [header]
    for index in range(30):
        code, city, temperature = _STATIONS[index % 3]
        reading = value.format(round(temperature + index / 10, 1))
        lines.append(f"{code},{city},{reading},2026-01-{index + 1:02d}")
    return "\n".join(lines) + "\n"


def _fresh_document() -> bytes:
    moment = (datetime.now(UTC) - timedelta(minutes=5)).isoformat(timespec="seconds")
    return json.dumps({"updated_at": moment, "items": [{"id": 1}, {"id": 2}]}).encode()


def default_scenarios() -> dict[str, Sequence[Step]]:
    stable = json_step(
        products(), etag=True, headers={"Last-Modified": "Thu, 01 Jan 2026 08:00:00 GMT"}
    )
    catalog = json_step(products())
    as_text = {"price": lambda item: f"{item['price']:.2f} EUR"}
    unavailable = Step(b"", 503)
    return {
        # Valid answers
        "/json/stable": [stable],
        "/json/fresh": [Step(_fresh_document)],
        "/json/gzip": [
            Step(
                gzip.compress(json.dumps(products()).encode()), headers={"Content-Encoding": "gzip"}
            )
        ],
        "/csv/stable": [csv_step(stations_csv(), etag=True)],
        # Structural changes: two identical observations, then the mutation
        "/json/field-added": [catalog, catalog, json_step(products(currency="EUR"))],
        "/json/field-removed": [catalog, catalog, json_step(products(stock=None))],
        "/json/type-changed": [catalog, catalog, json_step(products(**as_text))],
        "/csv/columns-changed": [
            csv_step(stations_csv()),
            csv_step(stations_csv()),
            csv_step(stations_csv("station,ville,temp_c,date", "{} C")),
        ],
        # Data quality
        "/json/volume-drop": [catalog, catalog, json_step(products(4))],
        "/json/empty": [catalog, json_step({"total": 0, "products": []})],
        "/json/old": [
            json_step({"updated_at": "2020-01-01T00:00:00Z", "items": [{"id": 1}, {"id": 2}]})
        ],
        "/json/invalid": [Step(b'{"products": [{"id": 1,')],
        "/json/html": [
            catalog,
            Step(b"<!doctype html><title>Maintenance</title>", content_type="text/html"),
        ],
        # Network and server failures
        "/status/404": [Step(b"", 404)],
        "/status/429": [Step(b"", 429, headers={"Retry-After": "120"})],
        "/status/503": [unavailable],
        "/flaky": [unavailable, catalog],
        "/outage": [catalog, unavailable, unavailable, unavailable, catalog],
        "/slow": [json_step(products(), delay=0.4)],
        "/timeout": [json_step(products(), delay=3600)],
        "/large": [Step(b"[" + b"0," * 8_000_000 + b"0]")],
        "/drop": [Step(drop=True)],
        "/garbage": [Step(raw=b"this is not HTTP\r\n\r\n")],
        "/redirect/ok": [Step(status=302, headers={"Location": "/json/stable"})],
        "/redirect/loop": [Step(status=302, headers={"Location": "/redirect/loop"})],
        "/redirect/metadata": [
            Step(status=302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
        ],
        # Everything in a row, used by « vigie demo run »
        "/story/catalog": [
            catalog,
            catalog,
            json_step(products(**as_text, currency="EUR")),
            json_step(products(5, **as_text, currency="EUR")),
            catalog,
        ],
    }


class DemoServer:
    def __init__(self, port: int = 0, scenarios: dict[str, Sequence[Step]] | None = None) -> None:
        self.port = port
        self.scenarios = default_scenarios() if scenarios is None else dict(scenarios)
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        self._positions: dict[str, int] = {}
        self._server: asyncio.Server | None = None
        self._clients: set[asyncio.StreamWriter] = set()

    @property
    def base_url(self) -> str:
        return f"http://{HOST}:{self.port}"

    def url(self, path: str) -> str:
        return self.base_url + path

    def add(self, path: str, *steps: Step) -> str:
        self.scenarios[path] = steps
        return self.url(path)

    def reset(self) -> None:
        self._positions.clear()
        self.requests.clear()

    async def start(self) -> Self:
        self._server = await asyncio.start_server(self._handle, HOST, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        for writer in list(self._clients):
            writer.transport.abort()
        await self._server.wait_closed()
        self._server = None

    async def __aenter__(self) -> Self:
        return await self.start()

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    @contextlib.contextmanager
    def in_thread(self) -> Iterator[Self]:
        """Run the server in its own event loop, for synchronous callers."""
        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def serve() -> None:
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.start())
            ready.set()
            loop.run_forever()

        thread = threading.Thread(target=serve, daemon=True, name="vigie-demo-server")
        thread.start()
        if not ready.wait(10):
            raise RuntimeError("The demonstration server did not start.")
        try:
            yield self
        finally:
            asyncio.run_coroutine_threadsafe(self.stop(), loop).result(10)
            loop.call_soon_threadsafe(loop.stop)
            thread.join(10)
            loop.close()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.add(writer)
        try:
            while await self._answer(reader, writer):
                pass
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()

    async def _answer(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> bool:
        head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
        method, target, _ = head[0].split(" ", 2)
        headers = {
            name.strip().lower(): value.strip()
            for name, _, value in (line.partition(":") for line in head[1:] if line)
        }
        self.requests.append((method, target, headers))
        step = self._next_step(target)
        if step.delay:
            # Leave as soon as the client gives up, so that stopping stays immediate.
            closed = asyncio.ensure_future(reader.read(1))
            done, _ = await asyncio.wait([closed], timeout=step.delay)
            if done:
                return False
            closed.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await closed
        if step.drop:
            writer.transport.abort()
            return False
        if step.raw is not None:
            writer.write(step.raw)
            await writer.drain()
            return False
        body = step.body() if callable(step.body) else step.body
        status, answer = step.status, dict(step.headers)
        if step.etag:
            answer["ETag"] = f'"{sha256(body).hexdigest()[:16]}"'
            if headers.get("if-none-match") == answer["ETag"]:
                status, body = 304, b""
        answer["Date"] = format_datetime(datetime.now(UTC), usegmt=True)
        if status != 304:
            answer["Content-Type"] = step.content_type
            answer["Content-Length"] = str(len(body))
        lines = [f"HTTP/1.1 {status} {_REASONS.get(status, 'Status')}"]
        lines += [f"{name}: {value}" for name, value in answer.items()]
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        if method != "HEAD":
            writer.write(body)
        await writer.drain()
        return True

    def _next_step(self, target: str) -> Step:
        parts = urlsplit(target)
        steps = self.scenarios.get(parts.path)
        if not steps:
            return Step(b"", 404)
        key = f"{parts.path}?{parse_qs(parts.query).get('run', [''])[0]}"
        position = self._positions.get(key, 0)
        self._positions[key] = position + 1
        return steps[min(position, len(steps) - 1)]
