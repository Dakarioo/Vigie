"""Every request goes through these controls before reaching a route.

* ``Host`` must be local: a hostile domain pointing to 127.0.0.1 (DNS rebinding) is refused.
* ``Origin`` and ``Sec-Fetch-Site`` refuse the requests sent by another site, including
  another program listening on this machine.
* The session is required for the whole API, except the health probe.
* The size of the requests is limited while they are read, whatever they announce.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from vigie_server.security.session import LocalSession

MAX_BODY_BYTES = 1_100_000  # a configuration file is limited to 1 MB
HEALTH_PATH = "/api/v1/system/health"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "manifest-src 'self'",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
}


class LocalGuard:
    def __init__(
        self,
        app: ASGIApp,
        *,
        session: LocalSession,
        port: int,
        dev_origin: str | None = None,
    ) -> None:
        self._app = app
        self._session = session
        self._hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self._origins = {f"http://{host}" for host in self._hosts}
        self._dev_origin = dev_origin
        if dev_origin:
            self._origins.add(dev_origin)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self._app(scope, receive, send)
            return  # WebSocket connections are not used: they are ignored

        async def protected_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        refusal = self._refuse(scope)
        if refusal:
            await _answer(protected_send, *refusal)
            return
        await self._app(scope, _limited(receive), protected_send)

    def _refuse(self, scope: Scope) -> tuple[int, str, str] | None:
        headers = Headers(scope=scope)
        if headers.get("host", "").lower() not in self._hosts:
            return 400, "invalid_host", "Adresse refusée. Utilisez l'adresse locale de Vigie."
        if not scope["path"].startswith("/api/") or scope["path"] == HEALTH_PATH:
            return None
        bearer = headers.get("authorization", "")
        programmatic = bearer.startswith("Bearer ") and self._session.accepts(bearer[7:])
        origin = headers.get("origin")
        foreign = origin is not None and origin not in self._origins
        site = headers.get("sec-fetch-site", "none")
        if foreign or (site not in ("none", "same-origin") and origin != self._dev_origin):
            return 403, "foreign_origin", "Requête refusée : elle provient d'un autre site."
        if scope["method"] not in _SAFE_METHODS and origin is None and not programmatic:
            return 403, "missing_origin", "Requête refusée : son origine est inconnue."
        if not programmatic and not self._session.accepts(
            self._session.from_cookies(headers.get("cookie", ""))
        ):
            return (
                401,
                "session_required",
                "Session absente ou expirée. Ouvrez l'adresse affichée par « vigie app ».",
            )
        length = headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return 413, "body_too_large", "La requête dépasse la taille acceptée."
        return None


def _limited(receive: Receive) -> Receive:
    """Count the bytes actually received: the announced length proves nothing."""
    total = 0

    async def counted() -> Message:
        nonlocal total
        message = await receive()
        total += len(message.get("body", b""))
        if total > MAX_BODY_BYTES:
            raise HTTPException(413, "La requête dépasse la taille acceptée.")
        return message

    return counted


def error_body(code: str, message: str, details: Iterable[dict[str, str]] = ()) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": list(details)}}


async def _answer(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps(error_body(code, message), ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
