"""Asynchronous HTTP collection with explicit limits and a precise error taxonomy."""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
import zlib
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from urllib.parse import urljoin, urlsplit

import anyio.lowlevel
import httpcore
import httpx

from vigie.collectors.retry import is_temporary, next_delay, parse_retry_after
from vigie.errors import ConfigurationError
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import DataFormat, ErrorKind
from vigie.models.results import Attempt
from vigie.security.network import (
    BlockedDestinationError,
    GuardedNetworkBackend,
    GuardedTransport,
    NameResolutionError,
    Resolver,
    system_resolver,
)
from vigie.security.secrets import expand, mask, redact_url, referenced_values
from vigie.security.urls import validate_url
from vigie.utils.clock import Clock, utc_now
from vigie.utils.logs import log_event

logger = logging.getLogger("vigie.collector")

_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_ACCEPT = {
    DataFormat.JSON: "application/json, */*;q=0.5",
    DataFormat.CSV: "text/csv, text/plain;q=0.9, */*;q=0.5",
    DataFormat.HTTP: "*/*",
}


@dataclass(slots=True)
class Validators:
    """Conditional request validators kept from the last valid observation."""

    etag: str | None = None
    last_modified: str | None = None

    def headers(self) -> dict[str, str]:
        headers = {}
        if self.etag:
            headers["If-None-Match"] = self.etag
        if self.last_modified:
            headers["If-Modified-Since"] = self.last_modified
        return headers


@dataclass(slots=True)
class Payload:
    """A complete HTTP exchange whose status is accepted."""

    status: int
    headers: httpx.Headers
    body: bytes
    final_url: str
    latency_ms: float
    ttfb_ms: float
    wire_bytes: int

    @property
    def not_modified(self) -> bool:
        return self.status == 304


@dataclass(slots=True)
class CollectionResult:
    attempts: list[Attempt] = field(default_factory=list)
    payload: Payload | None = None
    error: ErrorKind | None = None
    message: str = ""
    http_status: int | None = None
    final_url: str | None = None
    retry_after: float | None = None


class CollectionError(Exception):
    def __init__(
        self,
        kind: ErrorKind,
        message: str,
        *,
        http_status: int | None = None,
        retry_after: float | None = None,
        final_url: str | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.http_status = http_status
        self.retry_after = retry_after
        self.final_url = final_url


class _HostLimiter:
    """Global and per-host concurrency limits, held only while a request is in flight."""

    def __init__(self, total: int, per_host: int) -> None:
        self._total = asyncio.Semaphore(total)
        self._per_host = per_host
        self._hosts: dict[str, asyncio.Semaphore] = {}
        self.active = 0
        self.peak = 0

    async def run[T](self, host: str, action: Callable[[], Awaitable[T]]) -> T:
        # The host slot is taken first: waiting for a busy host must not use a global slot.
        semaphore = self._hosts.setdefault(host, asyncio.Semaphore(self._per_host))
        async with semaphore, self._total:
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                return await action()
            finally:
                self.active -= 1


class HttpCollector:
    """Shares one HTTP client, hence its connections, between all sources."""

    def __init__(
        self,
        settings: Settings,
        *,
        ssl_context: ssl.SSLContext | None = None,
        resolver: Resolver = system_resolver,
        clock: Clock = utc_now,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self._settings = settings
        self._clock = clock
        self._sleep = sleep
        self._env = env
        self.limiter = _HostLimiter(
            settings.max_concurrent_checks, settings.max_concurrent_per_host
        )
        backend = GuardedNetworkBackend(settings.demo_server_port, resolver)
        self._client = httpx.AsyncClient(
            transport=GuardedTransport(
                backend, ssl_context, max_connections=settings.max_concurrent_checks
            ),
            follow_redirects=False,
            trust_env=False,  # a proxy would bypass the address checks
            cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def collect(
        self, source: SourceConfig, validators: Validators | None = None
    ) -> CollectionResult:
        """Run the attempts allowed by the retry policy. Never raises for a source failure."""
        # AnyIO loads its backend on first use (tens of milliseconds): do it before
        # starting the clock, otherwise the first latency would be overestimated.
        await anyio.lowlevel.checkpoint()
        result = CollectionResult()
        secrets = referenced_values([source.url, *source.headers.values()], self._env)
        try:
            url = expand(source.url, for_url=True, env=self._env)
            headers = {name: expand(text, env=self._env) for name, text in source.headers.items()}
        except ConfigurationError as error:
            result.error, result.message = ErrorKind.CONFIGURATION, error.message
            return result

        timeout = source.timeout_seconds or self._settings.default_timeout_seconds
        host = (urlsplit(url).hostname or "").lower()
        waited = 0.0
        for number in range(1, source.retry.max_attempts + 1):
            started_at, start = self._clock(), time.perf_counter()
            try:
                # The timeout covers the whole attempt, so that a server sending one byte
                # at a time cannot hold a slot forever. Waiting for a slot is not counted.
                async def attempt() -> Payload:
                    nonlocal start
                    start = time.perf_counter()
                    async with asyncio.timeout(timeout):
                        return await self._exchange(source, url, headers, validators, timeout)

                payload = await self.limiter.run(host, attempt)
            except (CollectionError, TimeoutError, httpx.HTTPError, OSError, *_HTTPCORE) as error:
                failure = _classify(error, timeout)
            else:
                result.attempts.append(
                    Attempt(
                        number=number,
                        started_at=started_at,
                        duration_ms=payload.latency_ms,
                        http_status=payload.status,
                        waited_seconds=round(waited, 3),
                    )
                )
                result.payload, result.http_status = payload, payload.status
                result.final_url = mask(redact_url(payload.final_url), secrets)
                result.error, result.message, result.retry_after = None, "", None
                return result

            message = mask(failure.message, secrets)
            result.attempts.append(
                Attempt(
                    number=number,
                    started_at=started_at,
                    duration_ms=(time.perf_counter() - start) * 1000,
                    http_status=failure.http_status,
                    error=failure.kind,
                    message=message,
                    waited_seconds=round(waited, 3),
                )
            )
            result.error, result.message = failure.kind, message
            result.http_status, result.retry_after = failure.http_status, failure.retry_after
            result.final_url = mask(redact_url(failure.final_url or url), secrets)
            log_event(
                logger,
                logging.DEBUG,
                "attempt.failed",
                source_id=source.id,
                attempt=number,
                error=failure.kind.value,
            )
            if not is_temporary(failure.kind, failure.http_status):
                break
            delay = next_delay(source.retry, number, failure.retry_after)
            if delay is None:
                break
            waited = delay
            await self._sleep(delay)
        return result

    async def _exchange(
        self,
        source: SourceConfig,
        url: str,
        headers: dict[str, str],
        validators: Validators | None,
        timeout: float,  # noqa: ASYNC109 - also enforced globally by the caller
    ) -> Payload:
        """One attempt: follow verified redirects, then read the body within the limits."""
        base = {
            "User-Agent": self._settings.user_agent,
            "Accept": _ACCEPT[source.format],
            "Accept-Encoding": "gzip, deflate",
        }
        conditional = validators.headers() if validators else {}
        current, custom = url, headers
        start = time.perf_counter()
        for _ in range(self._settings.max_redirects + 1):
            request = self._client.build_request(
                source.method,
                current,
                headers={**base, **custom, **conditional},
                timeout=httpx.Timeout(timeout),
            )
            response = await self._client.send(request, stream=True)
            try:
                ttfb_ms = (time.perf_counter() - start) * 1000
                if response.status_code in _REDIRECTS and "location" in response.headers:
                    target = _redirect_target(current, response.headers["location"])
                    if _origin(target) != _origin(current):
                        custom = {}  # never forward configured headers to another origin
                    current = target
                    continue
                self._check_status(source, response, current, conditional)
                body, wire_bytes = b"", 0
                if source.method != "HEAD" and response.status_code != 304:
                    body, wire_bytes = await self._read(response)
                return Payload(
                    status=response.status_code,
                    headers=response.headers,
                    body=body,
                    final_url=current,
                    latency_ms=(time.perf_counter() - start) * 1000,
                    ttfb_ms=ttfb_ms,
                    wire_bytes=wire_bytes,
                )
            finally:
                await response.aclose()
        raise CollectionError(
            ErrorKind.TOO_MANY_REDIRECTS,
            f"Plus de {self._settings.max_redirects} redirections successives.",
            final_url=current,
        )

    def _check_status(
        self,
        source: SourceConfig,
        response: httpx.Response,
        url: str,
        conditional: dict[str, str],
    ) -> None:
        status = response.status_code
        if status == 304 and conditional:
            return
        if status != 304 and source.checks.availability.accepts(status):
            return
        raise CollectionError(
            ErrorKind.HTTP_STATUS,
            f"La source a répondu avec le statut HTTP {status}.",
            http_status=status,
            retry_after=parse_retry_after(response.headers.get("retry-after"), self._clock()),
            final_url=url,
        )

    async def _read(self, response: httpx.Response) -> tuple[bytes, int]:
        limit = self._settings.max_response_bytes
        too_large = CollectionError(
            ErrorKind.TOO_LARGE,
            f"La réponse dépasse la limite de {self._settings.max_response_size_mb:g} Mo.",
            http_status=response.status_code,
        )
        declared = response.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            raise too_large
        decoder = _BoundedDecoder(response.headers.get("content-encoding", ""), limit)
        wire_bytes = 0
        async for chunk in response.aiter_raw():
            wire_bytes += len(chunk)
            if wire_bytes > limit or not decoder.feed(chunk):
                raise too_large
        return decoder.finish(), wire_bytes


class _BoundedDecoder:
    """Decompress without ever producing more than ``limit`` bytes (decompression bombs)."""

    def __init__(self, encoding: str, limit: int) -> None:
        self._encoding = encoding.strip().lower()
        self._limit = limit
        self._output = bytearray()
        self._inflate: zlib._Decompress | None = None
        if self._encoding in ("gzip", "x-gzip"):
            self._inflate = zlib.decompressobj(zlib.MAX_WBITS | 16)
        elif self._encoding == "deflate":
            self._inflate = zlib.decompressobj()
        elif self._encoding not in ("", "identity"):
            raise CollectionError(
                ErrorKind.UNREADABLE, "La réponse utilise une compression non prise en charge."
            )

    def feed(self, chunk: bytes) -> bool:
        """Return False as soon as the limit is exceeded."""
        if self._inflate is None:
            self._output += chunk
            return len(self._output) <= self._limit
        while chunk:
            if self._inflate.eof:  # gzip streams may contain several members
                self._inflate = zlib.decompressobj(zlib.MAX_WBITS | 16)
            try:
                self._output += self._inflate.decompress(chunk, self._limit - len(self._output) + 1)
            except zlib.error:
                if self._encoding != "deflate" or self._output:
                    raise CollectionError(
                        ErrorKind.UNREADABLE, "Le contenu compressé est corrompu."
                    ) from None
                # Some servers send raw deflate data without the zlib header.
                self._encoding = "raw-deflate"
                self._inflate = zlib.decompressobj(-zlib.MAX_WBITS)
                continue
            if len(self._output) > self._limit:
                return False
            chunk = self._inflate.unused_data if "gzip" in self._encoding else b""
        return True

    def finish(self) -> bytes:
        if self._inflate is not None and not self._inflate.eof and self._output:
            raise CollectionError(ErrorKind.UNREADABLE, "Le contenu compressé est incomplet.")
        return bytes(self._output)


def _origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    return (
        parts.scheme,
        (parts.hostname or "").lower(),
        parts.port or (443 if parts.scheme == "https" else 80),
    )


def _redirect_target(current: str, location: str) -> str:
    target = urljoin(current, location)
    try:
        validate_url(target)
    except ValueError as error:
        raise CollectionError(
            ErrorKind.BLOCKED_REDIRECT, f"Redirection refusée : {error}.", final_url=current
        ) from None
    if urlsplit(current).scheme == "https" and urlsplit(target).scheme != "https":
        raise CollectionError(
            ErrorKind.BLOCKED_REDIRECT,
            "Redirection refusée : passage de https à http.",
            final_url=current,
        )
    return target


_HTTPCORE = (
    httpcore.ConnectError,
    httpcore.NetworkError,
    httpcore.ProtocolError,
    httpcore.TimeoutException,
    httpcore.PoolTimeout,
    BlockedDestinationError,
    NameResolutionError,
)


def _classify(error: BaseException, timeout: float) -> CollectionError:
    """Translate a low-level exception, without leaking its technical content."""
    if isinstance(error, CollectionError):
        return error
    if isinstance(error, BlockedDestinationError):
        return CollectionError(
            ErrorKind.BLOCKED_DESTINATION,
            "Destination refusée : adresse locale, privée ou réservée.",
        )
    if isinstance(error, NameResolutionError):
        return CollectionError(ErrorKind.DNS, "Le nom d'hôte n'a pas pu être résolu.")
    if isinstance(error, TimeoutError | httpcore.TimeoutException | httpx.TimeoutException):
        return CollectionError(
            ErrorKind.TIMEOUT, f"Aucune réponse complète en {timeout:g} secondes."
        )
    if _is_tls_error(error):
        return CollectionError(
            ErrorKind.TLS, "La connexion sécurisée a échoué (certificat ou négociation TLS)."
        )
    if isinstance(
        error, httpcore.ProtocolError | httpx.ProtocolError | httpx.InvalidURL | httpx.DecodingError
    ):
        return CollectionError(ErrorKind.PROTOCOL, "La réponse HTTP est invalide ou interrompue.")
    return CollectionError(ErrorKind.CONNECTION, "La connexion à la source a échoué.")


def _is_tls_error(error: BaseException | None) -> bool:
    seen = 0
    while error is not None and seen < 10:
        if isinstance(error, ssl.SSLError):
            return True
        error, seen = error.__cause__ or error.__context__, seen + 1
    return False
