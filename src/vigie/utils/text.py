"""Text helpers, notably for values that come from remote sources."""

from __future__ import annotations

import re
import unicodedata

_SLUG = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return _SLUG.sub("-", ascii_text.lower()).strip("-")[:63].strip("-")


def fold(value: str) -> str:
    """Form used to search and sort: without case nor accents, as in a French directory."""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def format_percent(value: float, *, signed: bool = False) -> str:
    """French percentage: one decimal, comma as separator."""
    return f"{value:{'+' if signed else ''}.1f} %".replace(".", ",")


def clean(value: object, limit: int = 300) -> str:
    """Neutralize control characters (terminal escape sequences) and bound the length."""
    text = "".join(
        char if unicodedata.category(char)[0] != "C" else "\N{REPLACEMENT CHARACTER}"
        for char in str(value)
    )
    return text if len(text) <= limit else text[: limit - 1] + "…"
