"""HTTP collection against real local sockets."""

from __future__ import annotations

import asyncio
import gzip
import ssl
import zlib
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
import trustme

from vigie.collectors.http import CollectionResult, HttpCollector, Validators
from vigie.demo.server import DemoServer, Step, json_step
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import ErrorKind

Collect = Callable[..., Any]


@pytest.fixture
async def collector(settings: Settings, sleeper: Any) -> AsyncIterator[HttpCollector]:
    collector = HttpCollector(settings, sleep=sleeper, env={"TOKEN": "hunter2-secret"})
    yield collector
    await collector.close()


@pytest.fixture
def collect(collector: HttpCollector, server: DemoServer) -> Collect:
    async def run(
        path: str, validators: Validators | None = None, **options: Any
    ) -> CollectionResult:
        url = path if path.startswith("http") else server.url(path)
        source = SourceConfig.model_validate(
            {"name": "s", "url": url, "format": "json", "retry": {"jitter": False}, **options}
        )
        return await collector.collect(source, validators)

    return run


async def test_success(collect: Collect) -> None:
    result = await collect("/json/stable")
    assert result.error is None
    assert result.payload.status == 200
    assert result.payload.latency_ms >= result.payload.ttfb_ms > 0
    assert len(result.attempts) == 1


async def test_latency_reflects_the_real_duration(collect: Collect) -> None:
    result = await collect("/slow")
    assert 400 <= result.payload.latency_ms < 1500


async def test_not_modified(collect: Collect, server: DemoServer) -> None:
    first = await collect("/json/stable")
    etag = first.payload.headers["etag"]
    second = await collect("/json/stable", Validators(etag=etag))
    assert second.payload.not_modified
    assert second.payload.body == b""
    assert server.requests[-1][2]["if-none-match"] == etag


async def test_unsolicited_304_is_an_error(collect: Collect, server: DemoServer) -> None:
    server.add("/weird", Step(status=304))
    assert (await collect("/weird")).error is ErrorKind.HTTP_STATUS


@pytest.mark.parametrize(
    ("path", "kind", "attempts"),
    [
        ("/status/404", ErrorKind.HTTP_STATUS, 1),
        ("/status/503", ErrorKind.HTTP_STATUS, 3),
        ("/drop", ErrorKind.PROTOCOL, 3),
        ("/garbage", ErrorKind.PROTOCOL, 3),
        ("/large", ErrorKind.TOO_LARGE, 1),
        ("/redirect/loop", ErrorKind.TOO_MANY_REDIRECTS, 1),
        ("/redirect/metadata", ErrorKind.BLOCKED_REDIRECT, 1),
    ],
)
async def test_failures(collect: Collect, path: str, kind: ErrorKind, attempts: int) -> None:
    result = await collect(path)
    assert result.payload is None
    assert result.error is kind
    assert len(result.attempts) == attempts
    assert result.message


async def test_timeout_covers_the_whole_attempt(collect: Collect) -> None:
    result = await collect("/timeout", timeout_seconds=0.2, retry={"max_attempts": 1})
    assert result.error is ErrorKind.TIMEOUT
    assert 150 < result.attempts[0].duration_ms < 2000


async def test_connection_refused(settings: Settings, sleeper: Any) -> None:
    async with DemoServer() as closed:
        port = closed.port
    collector = HttpCollector(settings.model_copy(update={"demo_server_port": port}), sleep=sleeper)
    source = SourceConfig(
        name="s", url=f"http://127.0.0.1:{port}/", format="http", retry={"max_attempts": 1}
    )
    result = await collector.collect(source)
    await collector.close()
    assert result.error is ErrorKind.CONNECTION


async def test_dns_failure(settings: Settings, sleeper: Any) -> None:
    async def resolver(_host: str, _port: int) -> list[str]:
        raise OSError("no such host")

    collector = HttpCollector(settings, resolver=resolver, sleep=sleeper)
    source = SourceConfig(name="s", url="https://absent.example/", format="http")
    result = await collector.collect(source)
    await collector.close()
    assert result.error is ErrorKind.DNS


async def test_backoff_and_recovery(collect: Collect, sleeper: Any) -> None:
    result = await collect("/flaky")
    assert result.error is None
    assert [attempt.error for attempt in result.attempts] == [ErrorKind.HTTP_STATUS, None]
    assert result.attempts[1].waited_seconds == 1
    assert sleeper.delays == [1]


async def test_retry_after_is_respected(collect: Collect, server: DemoServer, sleeper: Any) -> None:
    limited = Step(status=429, headers={"Retry-After": "7"})
    server.add("/limited", limited, json_step([]))
    assert (await collect("/limited")).error is None
    assert sleeper.delays == [7]
    long_wait = await collect("/status/429")
    assert long_wait.error is ErrorKind.HTTP_STATUS
    assert long_wait.retry_after == 120
    assert len(long_wait.attempts) == 1


async def test_unauthorized_is_not_retried(collect: Collect, server: DemoServer) -> None:
    server.add("/private", Step(status=401))
    assert len((await collect("/private")).attempts) == 1


async def test_accepted_statuses(collect: Collect, server: DemoServer) -> None:
    server.add("/teapot", Step(b"{}", status=418))
    options = {"checks": {"availability": {"accepted_statuses": [418]}}}
    assert (await collect("/teapot", **options)).error is None
    assert (await collect("/json/stable", **options)).error is ErrorKind.HTTP_STATUS


@pytest.mark.parametrize(
    ("encoding", "body"),
    [
        ("gzip", gzip.compress(b'{"a":') + gzip.compress(b"1}")),
        ("deflate", zlib.compress(b'{"a":1}')),
        ("deflate", zlib.compress(b'{"a":1}', wbits=-15)),
        ("identity", b'{"a":1}'),
    ],
)
async def test_compressed_bodies(
    collect: Collect, server: DemoServer, encoding: str, body: bytes
) -> None:
    server.add("/zip", Step(body, headers={"Content-Encoding": encoding}))
    assert (await collect("/zip")).payload.body == b'{"a":1}'


@pytest.mark.parametrize(
    ("encoding", "body", "kind"),
    [
        ("gzip", gzip.compress(b"0" * 50_000_000), ErrorKind.TOO_LARGE),
        ("gzip", gzip.compress(b"hello world")[:-12], ErrorKind.UNREADABLE),
        ("gzip", b"not compressed", ErrorKind.UNREADABLE),
        ("br", b"whatever", ErrorKind.UNREADABLE),
    ],
)
async def test_hostile_or_broken_compression(
    collect: Collect, server: DemoServer, encoding: str, body: bytes, kind: ErrorKind
) -> None:
    server.add("/zip", Step(body, headers={"Content-Encoding": encoding}))
    assert (await collect("/zip")).error is kind


async def test_local_destinations_are_blocked_by_default(
    settings: Settings, server: DemoServer
) -> None:
    protected = HttpCollector(settings.model_copy(update={"demo_server_port": None}))
    for host in ("127.0.0.1", "localhost"):
        url = f"http://{host}:{server.port}/json/stable"
        source = SourceConfig(name="s", url=url, format="json")
        result = await protected.collect(source)
        assert result.error is ErrorKind.BLOCKED_DESTINATION
        assert len(result.attempts) == 1
    await protected.close()
    assert server.requests == []


async def test_redirections(collect: Collect, server: DemoServer) -> None:
    result = await collect("/redirect/ok")
    assert result.error is None
    assert result.final_url == server.url("/json/stable")
    for location in ("ftp://example.com/", "http://10.0.0.1/", "http://u:p@example.com/"):
        server.add("/bad", Step(status=302, headers={"Location": location}))
        assert (await collect("/bad")).error is ErrorKind.BLOCKED_REDIRECT
    server.add("/local", Step(status=302, headers={"Location": "http://localhost:1/"}))
    assert (await collect("/local")).error is ErrorKind.BLOCKED_DESTINATION


async def test_secrets_are_sent_but_never_reported(collect: Collect, server: DemoServer) -> None:
    server.add("/echo/hunter2-secret", Step(status=404))
    result = await collect(
        "/echo/${TOKEN}?api_key=${TOKEN}", headers={"Authorization": "Bearer ${TOKEN}"}
    )
    _, target, headers = server.requests[-1]
    assert headers["authorization"] == "Bearer hunter2-secret"
    assert "api_key=hunter2-secret" in target
    assert "hunter2" not in repr(result)
    missing = await collect("/json/stable", headers={"Authorization": "${ABSENT}"})
    assert missing.error is ErrorKind.CONFIGURATION
    assert missing.attempts == []


async def test_headers_do_not_follow_another_origin(
    settings: Settings, server: DemoServer, sleeper: Any
) -> None:
    """The second origin is local too: the resolver sends both names to the same server."""
    collector = HttpCollector(settings, sleep=sleeper, env={"TOKEN": "hunter2"})
    origins = [f"http://127.0.0.1:{server.port}/json/stable", "http://other.example/x"]
    for location, forwarded in ((origins[0], True), (origins[1], False)):
        server.add("/go", Step(status=302, headers={"Location": location}))
        sent: list[dict[str, str]] = []
        original = collector._client.send

        async def spy(request: Any, _send: Any = original, _sent: Any = sent, **kw: Any) -> Any:
            _sent.append(dict(request.headers))
            return await _send(request, **kw)

        collector._client.send = spy  # type: ignore[method-assign]
        source = SourceConfig(
            name="s", url=server.url("/go"), format="json", headers={"X-Api-Key": "${TOKEN}"},
            retry={"max_attempts": 1},
        )  # fmt: skip
        await collector.collect(source)
        collector._client.send = original  # type: ignore[method-assign]
        assert ("x-api-key" in sent[0], "x-api-key" in sent[1]) == (True, forwarded)
    await collector.close()


async def test_cookies_are_not_kept(collect: Collect, server: DemoServer) -> None:
    server.add("/cookie", Step(b"{}", headers={"Set-Cookie": "session=1; Path=/"}))
    await collect("/cookie")
    await collect("/cookie")
    assert "cookie" not in server.requests[-1][2]


async def test_concurrency_limits(settings: Settings, server: DemoServer) -> None:
    server.add("/wait", json_step({}, delay=0.05))
    limited = settings.model_copy(
        update={"max_concurrent_checks": 10, "max_concurrent_per_host": 3}
    )
    collector = HttpCollector(limited)
    source = SourceConfig(name="s", url=server.url("/wait"), format="json")
    results = await asyncio.gather(*(collector.collect(source) for _ in range(12)))
    await collector.close()
    assert all(result.error is None for result in results)
    assert collector.limiter.peak == 3
    assert collector.limiter.active == 0


async def test_tls_verification(settings: Settings, sleeper: Any) -> None:
    authority = trustme.CA()
    server_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    authority.issue_cert("data.example", "127.0.0.1").configure_cert(server_context)

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
        await writer.drain()
        writer.close()

    listener = await asyncio.start_server(answer, "127.0.0.1", 0, ssl=server_context)
    port = listener.sockets[0].getsockname()[1]
    options = settings.model_copy(update={"demo_server_port": port})
    source = SourceConfig(name="s", url=f"https://127.0.0.1:{port}/", format="json")

    untrusted = HttpCollector(options, sleep=sleeper)
    result = await untrusted.collect(source)
    assert result.error is ErrorKind.TLS
    assert len(result.attempts) == 1
    await untrusted.close()

    client_context = ssl.create_default_context()
    authority.configure_trust(client_context)
    trusted = HttpCollector(options, ssl_context=client_context, sleep=sleeper)
    assert (await trusted.collect(source)).error is None
    await trusted.close()
    listener.close()
