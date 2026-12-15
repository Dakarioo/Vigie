"""Protections of the local server: who may talk to it, and what it reveals."""

from __future__ import annotations

import pytest

from vigie_server.security.limits import RateLimiter, TooManyRequestsError
from vigie_server.security.middleware import MAX_BODY_BYTES
from vigie_server.security.session import LocalSession, local_path

API = "/api/v1"


async def test_the_health_probe_is_the_only_public_route(anonymous):
    health = await anonymous.get(f"{API}/system/health")
    assert (health.status_code, health.json()["status"]) == (200, "ok")
    for path in ("overview", "sources", "config/export", "system/info", "events", "demo"):
        refused = await anonymous.get(f"{API}/{path}")
        assert refused.status_code == 401, path
        assert refused.json()["error"]["code"] == "session_required"


async def test_the_token_of_the_terminal_opens_a_session(anonymous, session):
    refused = await anonymous.get("/session", params={"token": "faux"})
    assert refused.status_code == 303
    assert "set-cookie" not in refused.headers

    opened = await anonymous.get(
        "/session", params={"token": session.token, "next": "/demo/observatoire"}
    )
    cookie = opened.headers["set-cookie"]
    assert opened.headers["location"] == "/demo/observatoire"
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert (await anonymous.get(f"{API}/overview")).status_code == 200


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        (None, "/"),
        ("/sources/catalogue", "/sources/catalogue"),
        ("//evil.example", "/"),
        ("https://evil.example", "/"),
        ("/\\evil.example", "/"),
        ("/a?b=//evil.example", "/"),
    ],
)
def test_a_session_never_redirects_to_another_site(requested, expected):
    assert local_path(requested) == expected


def test_cookies_of_two_servers_do_not_mix():
    first, second = LocalSession(8710), LocalSession(8711)
    assert first.token != second.token
    assert first.from_cookies(second.cookie()) is None
    assert first.from_cookies(first.cookie()) == first.token


async def test_dns_rebinding_is_refused(client):
    for host in ("evil.example", "evil.example:8710", "127.0.0.1:9999", "0.0.0.0:8710"):
        refused = await client.get(f"{API}/overview", headers={"Host": host})
        assert refused.status_code == 400, host
        assert refused.json()["error"]["code"] == "invalid_host"
    assert (
        await client.get(f"{API}/overview", headers={"Host": "localhost:8710"})
    ).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:3000"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
async def test_other_sites_can_neither_read_nor_act(client, headers):
    """The cookie is present: only the origin makes the difference."""
    for method, path in (("GET", "overview"), ("POST", "monitoring/start")):
        refused = await client.request(method, f"{API}/{path}", headers=headers)
        assert refused.status_code == 403
        assert "access-control-allow-origin" not in refused.headers


async def test_an_action_without_origin_needs_the_token(anonymous, session):
    anonymous.cookies.set(session.cookie_name, session.token)
    refused = await anonymous.post(f"{API}/monitoring/stop")
    assert refused.json()["error"]["code"] == "missing_origin"

    anonymous.cookies.clear()
    accepted = await anonymous.post(
        f"{API}/monitoring/stop", headers={"Authorization": f"Bearer {session.token}"}
    )
    assert accepted.status_code == 200


async def test_a_development_origin_must_be_declared(runtime, session, tmp_path):
    import httpx

    from vigie_server.main import create_app

    origin = "http://127.0.0.1:5174"
    app = create_app(
        runtime.main.engine, session, 8710, runtime=runtime, dev_origin=origin, static=tmp_path
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://127.0.0.1:8710"
    ) as client:
        client.cookies.set(session.cookie_name, session.token)
        accepted = await client.post(f"{API}/monitoring/stop", headers={"Origin": origin})
        assert accepted.status_code == 200


async def test_responses_carry_the_security_headers(client):
    for path in ("/", f"{API}/overview", "/api/inconnu"):
        response = await client.get(path)
        policy = response.headers["content-security-policy"]
        assert "default-src 'none'" in policy
        assert "unsafe" not in policy
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
    assert (await client.get(f"{API}/overview")).headers["cache-control"] == "no-store"


async def test_large_bodies_are_refused_whatever_they_announce(client):
    too_large = await client.post(
        f"{API}/config/preview", json={"content": "x" * (MAX_BODY_BYTES + 1)}
    )
    assert too_large.status_code == 413

    async def chunks():
        for _ in range(12):
            yield b" " * 100_000

    unannounced = await client.post(
        f"{API}/config/preview", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert unannounced.status_code == 413


async def test_static_files_stay_in_their_folder(client):
    page = await client.get("/sources/catalogue")
    assert page.status_code == 200 and "<title>Vigie</title>" in page.text
    assert page.headers["cache-control"] == "no-cache"
    asset = await client.get("/assets/app-1a2b.js")
    assert "immutable" in asset.headers["cache-control"]
    assert (await client.get("/assets/absent.js")).status_code == 404
    for path in ("/..%2fsecret.txt", "/%2e%2e/secret.txt", "/assets/..%5c..%5csecret.txt"):
        assert "hors du dossier" not in (await client.get(path)).text


async def test_errors_are_structured_and_reveal_nothing(client, source, runtime, monkeypatch):
    unknown = await client.get("/api/v1/nulle-part")
    assert unknown.json()["error"] == {
        "code": "not_found",
        "message": "Cette route n'existe pas.",
        "details": [],
    }
    secret = "sk-live-0123456789abcdef"
    body = source("api", headers={"X-Api-Key": secret})
    refused = await client.post(f"{API}/sources", json=body)
    assert refused.status_code == 422
    assert secret not in refused.text
    invalid = await client.post(f"{API}/sources", json={"id": "api", "url": 12, "inconnu": secret})
    assert invalid.status_code == 422
    assert secret not in invalid.text
    assert {item["field"] for item in invalid.json()["error"]["details"]} >= {"name", "inconnu"}

    def crash(*_args, **_options):
        raise RuntimeError(f"C:/Users/quelqu-un/{secret}")

    monkeypatch.setattr(runtime.main.engine.registry, "registered_protocols", crash)
    crashed = await client.get(f"{API}/protocols")
    assert crashed.status_code == 500
    assert secret not in crashed.text and "Users" not in crashed.text


def test_rate_limits_slide():
    now = 0.0
    limiter = RateLimiter(2, 60, lambda: now)
    limiter.spend()
    now = 30
    limiter.spend()
    with pytest.raises(TooManyRequestsError) as refused:
        limiter.spend()
    assert refused.value.retry_after == 31
    now = 60
    limiter.spend()


async def test_costly_actions_are_limited(client, source, runtime):
    await client.post(f"{API}/sources", json=source("catalogue"))
    runtime.main.checks = RateLimiter(1)
    assert (await client.post(f"{API}/sources/catalogue/check")).status_code == 200
    refused = await client.post(f"{API}/sources/catalogue/check")
    assert refused.status_code == 429
    assert int(refused.headers["retry-after"]) > 0


def _config(url: str) -> dict[str, str]:
    return {
        "id": "interne",
        "name": "Interne",
        "type": "rest_api",
        "format": "json",
        "url": url,
    }


@pytest.mark.parametrize("url", ["http://127.0.0.1:1/", "http://localhost:1/", "http://[::1]/"])
async def test_local_addresses_stay_blocked(client, url):
    """Only the port of the test server is allowed. A name is verified when it is resolved."""
    probe = await client.post(f"{API}/sources/probe", json=_config(url))
    assert probe.json()["error"] == "blocked_destination"
    assert (await client.post(f"{API}/sources", json=_config(url))).status_code == 201
    checked = await client.post(f"{API}/sources/interne/check")
    assert checked.json()["error"] == "blocked_destination"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://user:motdepasse@example.com/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
    ],
)
async def test_dangerous_urls_are_refused(client, url):
    for path in ("sources/probe", "sources"):
        refused = await client.post(f"{API}/{path}", json=_config(url))
        assert refused.status_code == 422
        assert "motdepasse" not in refused.text


async def test_redirections_to_internal_addresses_are_blocked(client, source):
    probe = await client.post(f"{API}/sources/probe", json=source("piege", "/redirect/metadata"))
    assert probe.json()["error"] == "blocked_redirect"
