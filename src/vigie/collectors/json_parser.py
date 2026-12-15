"""JSON decoding and structural analysis. Every element is examined, without sampling."""

from __future__ import annotations

import json
from typing import Any, NoReturn

from vigie.collectors.observation import ContentError
from vigie.errors import StructureLimitError
from vigie.models.config import ParsingConfig
from vigie.models.enums import DataFormat, ErrorKind
from vigie.models.results import FieldProfile, SchemaSnapshot
from vigie.mutations.fingerprints import schema_fingerprint
from vigie.utils.paths import ELEMENTS, VALUES, child_path, select

_TYPE_NAMES: dict[type, str] = {
    bool: "boolean",
    int: "integer",
    float: "number",
    str: "string",
    dict: "object",
    list: "array",
}


def decode_json(body: bytes, charset: str | None = None) -> Any:
    """Strict decoding: NaN and Infinity are refused because they are not valid JSON."""
    if not body.strip():
        raise ContentError(ErrorKind.UNREADABLE, "La réponse est vide.")
    try:
        try:
            text = body.decode(json.detect_encoding(body))
        except UnicodeDecodeError:
            if not charset:
                raise
            text = body.decode(charset)
        return json.loads(text.removeprefix("\ufeff"), parse_constant=_refuse_constant)
    except RecursionError:
        raise ContentError(ErrorKind.UNREADABLE, "Le JSON est trop profond.") from None
    except (ValueError, LookupError):
        if looks_like_html(body):
            raise ContentError(
                ErrorKind.UNEXPECTED_FORMAT, "Du JSON était attendu, une page HTML a été reçue."
            ) from None
        raise ContentError(ErrorKind.UNREADABLE, "Le contenu n'est pas du JSON valide.") from None


def _refuse_constant(name: str) -> NoReturn:
    raise ValueError(name)


def looks_like_html(body: bytes) -> bool:
    start = body[:1024].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return start.startswith((b"<!doctype html", b"<html"))


class _Node:
    __slots__ = ("children", "element", "is_map", "nulls", "objects", "path", "present", "types")

    def __init__(self, path: str, is_map: bool) -> None:
        self.path = path
        self.is_map = is_map
        self.types: set[str] = set()
        self.present = 0
        self.nulls = 0
        self.objects = 0
        self.children: dict[str, _Node] = {}
        self.element: _Node | None = None


class _Analyzer:
    def __init__(self, config: ParsingConfig) -> None:
        self._max_depth = config.max_depth
        self._max_fields = config.max_fields
        self._maps = frozenset(config.map_paths)
        self._ignored = frozenset(config.ignored_paths)
        self._count = 0
        self.depth_limited = False
        self.root = self._node("$")

    def _node(self, path: str) -> _Node:
        self._count += 1
        if self._count > self._max_fields + 1:
            raise StructureLimitError(
                f"Plus de {self._max_fields} champs distincts. Déclarez les objets utilisés "
                "comme dictionnaires dans parsing.map_paths."
            )
        return _Node(path, path in self._maps)

    def visit(self, node: _Node, value: Any, depth: int = 0) -> None:
        node.present += 1
        if value is None:
            node.nulls += 1
            return
        kind = _TYPE_NAMES[type(value)]
        node.types.add(kind)
        if kind not in ("object", "array"):
            return
        if depth >= self._max_depth:
            self.depth_limited = True
            return
        if kind == "array":
            for item in value:
                if node.element is None:
                    node.element = self._node(node.path + ELEMENTS)
                self.visit(node.element, item, depth + 1)
            return
        node.objects += 1
        children = node.children
        for key, item in value.items():
            name = VALUES if node.is_map else key
            child = children.get(name)
            if child is None:
                path = node.path + VALUES if node.is_map else child_path(node.path, key)
                if path in self._ignored:
                    continue
                child = children[name] = self._node(path)
            self.visit(child, item, depth + 1)

    def flatten(self) -> tuple[list[FieldProfile], dict[str, int]]:
        fields: list[FieldProfile] = []
        containers: dict[str, int] = {}

        def walk(node: _Node, observations: int) -> None:
            types = set(node.types)
            if "number" in types:
                types.discard("integer")  # integers are numbers
            fields.append(
                FieldProfile(
                    path=node.path,
                    types=sorted(types),
                    observations=observations,
                    present=node.present,
                    nulls=node.nulls,
                )
            )
            if node.objects:
                containers[node.path] = node.objects
            for child in node.children.values():
                walk(child, child.present if node.is_map else node.objects)
            if node.element:
                walk(node.element, node.element.present)

        walk(self.root, 1)
        fields.sort(key=lambda field: field.path)
        return fields, dict(sorted(containers.items()))


def analyze_json(document: Any, config: ParsingConfig, record_count: int | None) -> SchemaSnapshot:
    analyzer = _Analyzer(config)
    analyzer.visit(analyzer.root, document)
    fields, containers = analyzer.flatten()
    return SchemaSnapshot(
        format=DataFormat.JSON,
        fingerprint=schema_fingerprint(DataFormat.JSON, fields),
        fields=fields,
        containers=containers,
        record_count=record_count,
        depth_limited=analyzer.depth_limited,
    )


def locate_records(document: Any, config: ParsingConfig) -> tuple[str | None, int | None]:
    """Find the records and count them. Returns ``(path, count)``.

    Without configuration, the only unambiguous cases are a root array and an object with
    exactly one array among its keys. Otherwise the volume is unknown, never guessed.
    """
    if config.records_path:
        path = config.records_path
        found = [value for value in select(document, path) if isinstance(value, list | dict)]
        if not found:
            raise ContentError(
                ErrorKind.UNREADABLE, f"Le chemin des enregistrements {path} est introuvable."
            )
        is_map = path in config.map_paths
        if any(isinstance(value, dict) and not is_map for value in found):
            raise ContentError(ErrorKind.UNREADABLE, f"Le chemin {path} ne désigne pas un tableau.")
        return path, sum(len(value) for value in found)
    if isinstance(document, list):
        return "$", len(document)
    if isinstance(document, dict):
        arrays = [key for key, value in document.items() if isinstance(value, list)]
        if len(arrays) == 1:
            return child_path("$", arrays[0]), len(document[arrays[0]])
    return None, None


def announced_total(document: Any, config: ParsingConfig) -> int | None:
    """Total announced by a paginated API, when its location is configured."""
    if not config.total_path:
        return None
    value = next(select(document, config.total_path), None)
    if isinstance(value, bool) or not isinstance(value, int | str):
        return None
    text = str(value)
    return int(text) if text.isascii() and text.isdigit() and len(text) < 16 else None
