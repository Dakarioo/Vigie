"""Secrets never live in the configuration: only ``${VARIABLE}`` references do."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from urllib.parse import parse_qsl, quote, urlsplit, urlunsplit

from vigie.errors import ConfigurationError

MASK = "***"

_REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_SENSITIVE_NAME = re.compile(
    r"(^|[-_.])(auth\w*|api[-_]?key|key|\w*token|\w*secret|password|passwd|pwd|"
    r"signature|sig|credentials?|cookie|session\w*|appid)($|[-_.])",
    re.IGNORECASE,
)
_HEADER_NAME = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+")
# Managed by the HTTP client, or able to change the meaning of the request.
_FORBIDDEN_HEADERS = frozenset(
    {
        "accept-encoding",
        "connection",
        "content-length",
        "expect",
        "forwarded",
        "host",
        "if-modified-since",
        "if-none-match",
        "keep-alive",
        "proxy-authorization",
        "proxy-connection",
        "range",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "x-forwarded-for",
        "x-forwarded-host",
        "x-http-method-override",
    }
)


def is_sensitive(name: str) -> bool:
    return bool(_SENSITIVE_NAME.search(name))


def has_reference(value: str) -> bool:
    return bool(_REFERENCE.search(value))


def check_headers(headers: Mapping[str, str]) -> None:
    for name, value in headers.items():
        if not _HEADER_NAME.fullmatch(name):
            raise ValueError("nom d'en-tête HTTP invalide")
        if name.lower() in _FORBIDDEN_HEADERS:
            raise ValueError(f"l'en-tête {name} est géré par Vigie et ne peut pas être défini")
        if any(ord(char) < 32 or ord(char) > 126 for char in value):
            raise ValueError(f"l'en-tête {name} contient des caractères interdits")
        if is_sensitive(name) and not has_reference(value):
            raise ValueError(
                f"l'en-tête {name} est sensible : utilisez une variable d'environnement, "
                "par exemple ${MA_VARIABLE}"
            )


def check_url_secrets(url: str) -> None:
    for name, value in parse_qsl(urlsplit(url).query, keep_blank_values=True):
        if is_sensitive(name) and value and not has_reference(value):
            raise ValueError(
                f"le paramètre {name} est sensible : utilisez une variable d'environnement, "
                "par exemple ${MA_VARIABLE}"
            )


def expand(value: str, *, for_url: bool = False, env: Mapping[str, str] | None = None) -> str:
    """Replace ``${VARIABLE}`` references. Called at request time, never before."""
    variables = os.environ if env is None else env

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        content = variables.get(name)
        if not content:
            raise ConfigurationError(f"La variable d'environnement {name} n'est pas définie.")
        if any(ord(char) < 32 or ord(char) > 126 for char in content):
            raise ConfigurationError(
                f"La variable d'environnement {name} contient des caractères interdits."
            )
        return quote(content, safe="") if for_url else content

    return _REFERENCE.sub(replace, value)


def referenced_values(values: Iterable[str], env: Mapping[str, str] | None = None) -> set[str]:
    """Secret values used by a configuration, to remove them from any message."""
    variables = os.environ if env is None else env
    found: set[str] = set()
    for value in values:
        for name in _REFERENCE.findall(value):
            content = variables.get(name)
            if content:
                found.update({content, quote(content, safe="")})
    return found


def mask(text: str, secrets: Iterable[str]) -> str:
    for secret in sorted(secrets, key=len, reverse=True):
        text = text.replace(secret, MASK)
    return text


def redact_url(url: str) -> str:
    """Mask embedded credentials and sensitive query parameters, drop the fragment."""
    try:
        parts = urlsplit(url)
        query = "&".join(
            f"{quote(name)}={MASK if is_sensitive(name) else quote(value, safe='${}:,/')}"
            for name, value in parse_qsl(parts.query, keep_blank_values=True)
        )
    except ValueError:
        return MASK
    return urlunsplit((parts.scheme, parts.netloc.rsplit("@", 1)[-1], parts.path, query, ""))


_SCHEMES = ("bearer", "basic", "token", "apikey", "digest")


def _keep_references(value: str) -> str:
    """Keep ``${VARIABLE}`` references and authentication schemes, mask everything else."""
    parts, position = [], 0
    for match in _REFERENCE.finditer(value):
        parts += [value[position : match.start()], match.group(0)]
        position = match.end()
    parts.append(value[position:])
    return "".join(
        part if not part.strip() or index % 2 or part.strip().lower() in _SCHEMES else MASK
        for index, part in enumerate(parts)
    )


def shareable_header(name: str, value: str) -> str:
    """Header value that can be displayed or exported."""
    return _keep_references(value) if is_sensitive(name) else value


def shareable_url(url: str) -> str:
    """URL that can be edited or exported: references are kept, literal secrets are masked."""
    parts = urlsplit(url)
    if not any(is_sensitive(name) for name, _ in parse_qsl(parts.query, keep_blank_values=True)):
        return url
    query = "&".join(
        f"{quote(name)}="
        + (_keep_references(value) if value and is_sensitive(name) else quote(value, safe="${}:,/"))
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))
