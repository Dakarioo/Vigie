"""Local session: the address displayed in the terminal gives access, nothing else does.

A server bound to 127.0.0.1 is still reachable by the other programs and users of the machine,
and by any page opened in the browser. A random token, renewed at each start, is therefore
required to read the history as well as to act.
"""

from __future__ import annotations

import hmac
import re
import secrets
from http.cookies import CookieError, SimpleCookie

_LOCAL_PATH = re.compile(r"/[A-Za-z0-9/_-]*")


class LocalSession:
    def __init__(self, port: int, token: str | None = None) -> None:
        self.token = token or secrets.token_urlsafe(32)
        # Cookies are shared between the ports of a host: the name keeps servers apart.
        self.cookie_name = f"vigie_session_{port}"

    def accepts(self, candidate: str | None) -> bool:
        return bool(candidate) and hmac.compare_digest(str(candidate).encode(), self.token.encode())

    def cookie(self) -> str:
        return f"{self.cookie_name}={self.token}; Path=/; HttpOnly; SameSite=Strict"

    def from_cookies(self, header: str) -> str | None:
        try:
            morsel = SimpleCookie(header).get(self.cookie_name)
        except CookieError:
            return None
        return morsel.value if morsel else None


def local_path(requested: str | None) -> str:
    """Destination after the session is opened. Never an address of another site."""
    if requested and _LOCAL_PATH.fullmatch(requested) and not requested.startswith("//"):
        return requested
    return "/"
