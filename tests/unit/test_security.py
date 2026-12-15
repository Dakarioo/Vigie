from __future__ import annotations

import ipaddress
import json
import logging

import httpcore
import pytest

from vigie.errors import ConfigurationError
from vigie.security.network import (
    BlockedDestinationError,
    GuardedNetworkBackend,
    NameResolutionError,
)
from vigie.security.secrets import (
    check_headers,
    check_url_secrets,
    expand,
    mask,
    redact_url,
    referenced_values,
)
from vigie.security.urls import is_forbidden, validate_url
from vigie.utils.logs import JsonFormatter, configure_logging, log_event
from vigie.utils.text import clean


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/a",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "//example.com",
        "http://",
        "http://user:password@example.com/",
        "http://user@example.com/",
        "http://example.com:0/",
        "http://example.com:99999/",
        "http://exam ple.com/",
        "http://example.com\\@evil.com/",
        "http://example.com/\r\nHost: evil",
        "http://${HOST}/",
        "http://10.0.0.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[fe80::1]/",
        "http://[::ffff:10.0.0.1]/",
    ],
)
def test_refused_urls(url: str) -> None:
    with pytest.raises(ValueError):
        validate_url(url)


@pytest.mark.parametrize("url", ["http://example.com", "https://example.com:8443/a?b=c#d"])
def test_accepted_urls(url: str) -> None:
    validate_url(url)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1", "127.255.255.254", "0.0.0.0", "10.1.2.3", "172.16.0.1", "172.31.255.255",
        "192.168.0.1", "169.254.169.254", "100.64.0.1", "100.100.100.200", "192.0.0.192",
        "198.18.0.1", "224.0.0.1", "240.0.0.1", "255.255.255.255", "168.63.129.16",
        "::", "::1", "fc00::1", "fd00:ec2::254", "fe80::1", "ff02::1", "2001:db8::1",
        "::ffff:127.0.0.1", "::ffff:169.254.169.254", "64:ff9b::7f00:1", "2002:7f00:1::",
    ],
)  # fmt: skip
def test_forbidden_addresses(address: str) -> None:
    assert is_forbidden(ipaddress.ip_address(address))


@pytest.mark.parametrize(
    "address", ["93.184.215.14", "8.8.8.8", "2606:4700:4700::1111", "::ffff:8.8.8.8"]
)
def test_public_addresses(address: str) -> None:
    assert not is_forbidden(ipaddress.ip_address(address))


def backend(answers: list[str], port: int | None = None) -> GuardedNetworkBackend:
    async def resolver(_host: str, _port: int) -> list[str]:
        return answers

    return GuardedNetworkBackend(port, resolver)


async def test_private_dns_answer_is_blocked() -> None:
    with pytest.raises(BlockedDestinationError):
        await backend(["192.168.1.10"]).connect_tcp("innocent.example", 80)


async def test_one_private_address_is_enough_to_block() -> None:
    with pytest.raises(BlockedDestinationError):
        await backend(["93.184.215.14", "127.0.0.1"]).connect_tcp("mixed.example", 80)


async def test_the_name_is_resolved_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """DNS rebinding: the connection uses the verified address, not a second resolution."""
    calls = 0
    connected: list[str] = []

    async def rebinding(_host: str, _port: int) -> list[str]:
        nonlocal calls
        calls += 1
        return ["93.184.215.14"] if calls == 1 else ["127.0.0.1"]

    async def fake_connect(_self: object, host: str, *_: object) -> None:
        connected.append(host)

    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", fake_connect)
    await GuardedNetworkBackend(None, rebinding).connect_tcp("rebinding.example", 80)
    assert connected == ["93.184.215.14"]
    assert calls == 1


async def test_test_mode_is_limited_to_one_literal_address_and_port() -> None:
    guard = backend(["127.0.0.1"], port=8765)
    for host, port in [("127.0.0.1", 8766), ("localhost", 8765), ("evil.example", 8765)]:
        with pytest.raises(BlockedDestinationError):
            await guard.connect_tcp(host, port)


async def test_resolution_failures_and_unix_sockets() -> None:
    async def failing(_host: str, _port: int) -> list[str]:
        raise OSError

    with pytest.raises(NameResolutionError):
        await GuardedNetworkBackend(None, failing).connect_tcp("absent.example", 80)
    with pytest.raises(NameResolutionError):
        await backend([]).connect_tcp("empty.example", 80)
    with pytest.raises(BlockedDestinationError):
        await backend([]).connect_unix_socket("/var/run/docker.sock")


def test_secrets_must_be_references() -> None:
    check_headers({"Authorization": "Bearer ${TOKEN}", "Accept-Language": "fr"})
    check_url_secrets("https://example.com/?q=1&api_key=${KEY}")
    for headers in (
        {"Authorization": "Bearer abc"},
        {"X-API-Key": "abc"},
        {"Cookie": "a=b"},
        {"Host": "evil"},
        {"Bad Name": "x"},
        {"X-Test": "a\r\nb"},
    ):
        with pytest.raises(ValueError):
            check_headers(headers)
    with pytest.raises(ValueError):
        check_url_secrets("https://example.com/?access_token=abc")


def test_expansion_and_masking() -> None:
    env = {"KEY": "p@ss word"}
    assert expand("Bearer ${KEY}", env=env) == "Bearer p@ss word"
    assert expand("?k=${KEY}", for_url=True, env=env) == "?k=p%40ss%20word"
    secrets = referenced_values(["${KEY}"], env)
    assert mask("a p@ss word b p%40ss%20word", secrets) == "a *** b ***"
    with pytest.raises(ConfigurationError, match="ABSENT"):
        expand("${ABSENT}", env=env)
    with pytest.raises(ConfigurationError, match="caractères interdits"):
        expand("${KEY}", env={"KEY": "a\nb"})


def test_redacted_url() -> None:
    url = "https://u:p@example.com/a?token=abc&page=2&api_key=${KEY}#frag"
    assert redact_url(url) == "https://example.com/a?token=***&page=2&api_key=***"


def test_structured_logs_are_single_safe_lines(tmp_path, capsys) -> None:
    file = tmp_path / "logs" / "vigie.log"
    configure_logging(str(file), "INFO")
    logger = logging.getLogger("vigie.test")
    log_event(logger, logging.INFO, "check.finished", source_id="a\n\x1b[31m", latency_ms=1.5)
    log_event(logger, logging.DEBUG, "hidden")
    try:
        raise RuntimeError("secret detail")
    except RuntimeError:
        logger.exception("check.crashed")
    configure_logging(None, verbose=True)
    log_event(logger, logging.DEBUG, "visible", nothing=None)
    configure_logging(None)
    lines = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    assert [line["event"] for line in lines] == ["check.finished", "check.crashed"]
    assert lines[0]["timestamp"].endswith("+00:00")
    assert lines[0]["latency_ms"] == 1.5
    assert "\x1b" not in lines[0]["source_id"]
    assert lines[1]["exception"] == "RuntimeError"
    assert "secret detail" not in file.read_text(encoding="utf-8")
    assert "visible" in capsys.readouterr().err
    assert JsonFormatter().format(logging.makeLogRecord({"msg": "x"})).startswith("{")


def test_remote_text_is_neutralized() -> None:
    assert clean("a\x1b[2Jb‮c") == "a�[2Jb�c"
    assert len(clean("x" * 1000)) == 300
