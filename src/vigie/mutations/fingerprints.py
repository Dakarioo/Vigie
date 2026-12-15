"""SHA-256 fingerprints of contents and of normalized schemas."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from typing import Any

from vigie.models.results import FieldProfile
from vigie.utils.paths import parse_path

SCHEMA_VERSION = "vigie-schema/1"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> bytes:
    """Stable encoding: sorted keys, no insignificant whitespace, array order preserved."""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8", "surrogatepass")


def json_fingerprint(document: Any, volatile_paths: Sequence[str] = ()) -> str:
    """Fingerprint of a JSON document, ignoring the configured volatile fields."""
    if volatile_paths:
        document = _without(document, volatile_paths)
    return sha256(canonical_json(document))


def _without(document: Any, paths: Sequence[str]) -> Any:
    """Copy of the document without the given paths. The original is left untouched."""

    def prune(value: Any, branches: list[list[tuple[str, str]]]) -> Any:
        if not branches:
            return value
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                below = [
                    branch[1:]
                    for branch in branches
                    if branch[0] == ("key", key) or branch[0][0] == "values"
                ]
                if [] not in below:
                    result[key] = prune(item, below)
            return result
        if isinstance(value, list):
            below = [branch[1:] for branch in branches if branch[0][0] == "elements"]
            return [] if [] in below else [prune(item, below) for item in value]
        return value

    return prune(document, [tokens for path in paths if (tokens := parse_path(path))])


def rows_fingerprint(
    header: Sequence[str], rows: Iterable[Sequence[str]], volatile_columns: Sequence[str] = ()
) -> str:
    """Fingerprint of CSV values, independent from delimiter, quoting and line endings."""
    kept = [index for index, name in enumerate(header) if name not in set(volatile_columns)]
    digest = hashlib.sha256()
    digest.update("\x1f".join(header[index] for index in kept).encode("utf-8", "surrogatepass"))
    for row in rows:
        line = "\x1f".join([row[index] for index in kept if index < len(row)])
        digest.update(b"\x1e" + line.encode("utf-8", "surrogatepass"))
    return digest.hexdigest()


def schema_fingerprint(data_format: str, fields: Iterable[FieldProfile]) -> str:
    """Fingerprint of the structure only: sorted paths and their non-null types.

    Presence and null frequencies depend on the data of the day. They are compared
    separately and do not alter the fingerprint, otherwise it would never be stable.
    """
    structure = sorted([field.path, sorted(field.types)] for field in fields)
    return sha256(canonical_json([SCHEMA_VERSION, data_format, structure]))
