"""Paths inside JSON documents.

Canonical form: ``$.products[].price``. ``[]`` stands for every element of an array and
``{}`` for every value of an object used as a dictionary. Keys that are not plain
identifiers are quoted: ``$['unit price']``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

ELEMENTS = "[]"
VALUES = "{}"

_PLAIN_KEY = re.compile(r"[^\W\d][\w-]*")
_TOKEN = re.compile(
    r"(?P<plain>\.?[^\W\d][\w-]*)"
    r"|(?P<elements>\[\])"
    r"|(?P<values>\{\})"
    r"|\['(?P<quoted>(?:[^'\\]|\\.)*)'\]"
)

Token = tuple[str, str]  # (kind, key) where kind is "key", "elements" or "values"


def child_path(parent: str, key: str) -> str:
    if _PLAIN_KEY.fullmatch(key):
        return f"{parent}.{key}"
    escaped = key.replace("\\", "\\\\").replace("'", "\\'")
    return f"{parent}['{escaped}']"


def parse_path(path: str) -> list[Token]:
    text = path.strip()
    text = text.removeprefix("$")
    tokens: list[Token] = []
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        plain = match.group("plain") if match else None
        if match is None or (position > 0 and plain and not plain.startswith(".")):
            raise ValueError(f"chemin illisible à partir de « {text[position:]} »")
        if plain:
            tokens.append(("key", plain.removeprefix(".")))
        elif match.group("quoted") is not None:
            tokens.append(("key", re.sub(r"\\(.)", r"\1", match.group("quoted"))))
        elif match.group("elements"):
            tokens.append(("elements", ELEMENTS))
        else:
            tokens.append(("values", VALUES))
        position = match.end()
    return tokens


def render_path(tokens: list[Token]) -> str:
    path = "$"
    for kind, key in tokens:
        path = child_path(path, key) if kind == "key" else path + key
    return path


def normalize_path(path: str) -> str:
    """Return the canonical form: ``data.items`` and ``$.data.items`` are equivalent."""
    return render_path(parse_path(path))


def select(document: Any, path: str) -> Iterator[Any]:
    """Yield every value found at ``path``. Missing branches yield nothing."""

    def walk(value: Any, tokens: list[Token]) -> Iterator[Any]:
        if not tokens:
            yield value
            return
        (kind, key), rest = tokens[0], tokens[1:]
        if kind == "key":
            if isinstance(value, dict) and key in value:
                yield from walk(value[key], rest)
        elif kind == "elements":
            if isinstance(value, list):
                for item in value:
                    yield from walk(item, rest)
        elif isinstance(value, dict):
            for item in value.values():
                yield from walk(item, rest)

    yield from walk(document, parse_path(path))
