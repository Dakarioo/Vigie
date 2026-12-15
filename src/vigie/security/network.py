"""HTTP transport that validates every IP address before connecting to it.

The check happens inside the connection itself: the name is resolved once, all resulting
addresses are verified, and the socket is opened on a verified address. A DNS answer that
changes between the check and the connection (DNS rebinding) is therefore harmless.
TLS still verifies the certificate against the original host name.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from typing import Any

import certifi
import httpcore
import httpx

from vigie.security.urls import IPAddress, is_forbidden

Resolver = Callable[[str, int], Awaitable[list[str]]]


class BlockedDestinationError(Exception):
    """The host resolves to a local, private or reserved address."""


class NameResolutionError(Exception):
    """The host name cannot be resolved."""


async def system_resolver(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    entries = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(entry[4][0]) for entry in entries))


class GuardedNetworkBackend(httpcore.AsyncNetworkBackend):
    def __init__(
        self, demo_server_port: int | None = None, resolver: Resolver = system_resolver
    ) -> None:
        self._backend = httpcore.AnyIOBackend()
        self._demo_server_port = demo_server_port
        self._resolver = resolver

    def _allowed(self, host: str, address: IPAddress, port: int) -> bool:
        if not is_forbidden(address):
            return True
        # Only exception: the demonstration server, addressed by its literal loopback
        # address and its exact port. Names resolving to 127.0.0.1 stay blocked.
        return (
            self._demo_server_port is not None
            and port == self._demo_server_port
            and host == "127.0.0.1"
        )

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 - httpcore interface
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        try:
            addresses = await self._resolver(host, port)
        except (OSError, UnicodeError):
            raise NameResolutionError(host) from None
        if not addresses:
            raise NameResolutionError(host)
        for text in addresses:
            if not self._allowed(host, ipaddress.ip_address(text.split("%")[0]), port):
                raise BlockedDestinationError(host)
        failure: Exception | None = None
        for text in addresses:
            try:
                return await self._backend.connect_tcp(
                    text, port, timeout, local_address, socket_options
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as error:
                failure = error
        raise failure or httpcore.ConnectError()

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,  # noqa: ASYNC109 - httpcore interface
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        raise BlockedDestinationError(path)

    async def sleep(self, seconds: float) -> None:
        await self._backend.sleep(seconds)


class _ResponseStream(httpx.AsyncByteStream):
    def __init__(self, stream: Any) -> None:
        self._stream = stream

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._stream:
            yield chunk

    async def aclose(self) -> None:
        await self._stream.aclose()


def default_ssl_context() -> ssl.SSLContext:
    """System trust store completed with certifi. Verification is always required."""
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context


class GuardedTransport(httpx.AsyncBaseTransport):
    """Minimal HTTPX transport built on the public httpcore API."""

    def __init__(
        self,
        backend: GuardedNetworkBackend,
        ssl_context: ssl.SSLContext | None = None,
        max_connections: int = 20,
    ) -> None:
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=ssl_context or default_ssl_context(),
            max_connections=max_connections,
            max_keepalive_connections=max_connections,
            keepalive_expiry=30.0,
            network_backend=backend,
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._pool.handle_async_request(
            httpcore.Request(
                method=request.method,
                url=httpcore.URL(
                    scheme=request.url.raw_scheme,
                    host=request.url.raw_host,
                    port=request.url.port,
                    target=request.url.raw_path,
                ),
                headers=request.headers.raw,
                content=request.stream,
                extensions=request.extensions,
            )
        )
        return httpx.Response(
            status_code=response.status,
            headers=response.headers,
            stream=_ResponseStream(response.stream),
            extensions=response.extensions,
        )

    async def aclose(self) -> None:
        await self._pool.aclose()
