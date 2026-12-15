"""JSON and CSV analysis, paths and fingerprints."""

from __future__ import annotations

import json
from typing import Any

import pytest

from vigie.collectors.csv_parser import analyze_csv, detect_delimiter, parse_csv
from vigie.collectors.json_parser import (
    analyze_json,
    announced_total,
    decode_json,
    locate_records,
)
from vigie.collectors.observation import ContentError
from vigie.errors import StructureLimitError
from vigie.models.config import ParsingConfig
from vigie.models.enums import ErrorKind
from vigie.models.results import FieldProfile, SchemaSnapshot
from vigie.mutations.fingerprints import json_fingerprint, rows_fingerprint
from vigie.utils.paths import normalize_path, parse_path, select


def analyze(document: Any, **options: Any) -> SchemaSnapshot:
    return analyze_json(document, ParsingConfig.model_validate(options), None)


def field(snapshot: SchemaSnapshot, path: str) -> FieldProfile:
    return snapshot.field_map()[path]


def csv_snapshot(text: str | bytes, **options: Any) -> SchemaSnapshot:
    config = ParsingConfig.model_validate(options)
    body = text.encode() if isinstance(text, str) else text
    return analyze_csv(parse_csv(body, config), config)


def types(snapshot: SchemaSnapshot) -> dict[str, list[str]]:
    return {item.path: item.types for item in snapshot.fields}


class TestPaths:
    def test_equivalent_forms(self) -> None:
        assert normalize_path("data.items[]") == normalize_path("$.data.items[]")
        assert normalize_path("$['unit price'].x{}") == "$['unit price'].x{}"
        assert parse_path("$") == []

    def test_quotes_are_escaped(self) -> None:
        path = normalize_path(r"$['l\'été \\ 2026']")
        assert parse_path(path) == [("key", "l'été \\ 2026")]
        assert list(select({"l'été \\ 2026": 1}, path)) == [1]

    @pytest.mark.parametrize("path", ["a b", "a[0]", "a..b", "$x[", "a[]b"])
    def test_invalid_paths(self, path: str) -> None:
        with pytest.raises(ValueError, match="chemin illisible"):
            parse_path(path)

    def test_selection(self) -> None:
        document = {"a": [{"b": 1}, {"c": 2}, {"b": 3}], "m": {"x": 4, "y": 5}}
        assert list(select(document, "a[].b")) == [1, 3]
        assert list(select(document, "m{}")) == [4, 5]
        assert list(select(document, "a.b")) == []
        assert list(select(document, "missing[].b")) == []


class TestJson:
    def test_types_of_a_simple_object(self) -> None:
        snapshot = analyze({"n": None, "b": True, "i": 1, "f": 1.5, "s": "x", "o": {}, "a": []})
        assert types(snapshot) == {
            "$": ["object"], "$.a": ["array"], "$.b": ["boolean"], "$.f": ["number"],
            "$.i": ["integer"], "$.n": [], "$.o": ["object"], "$.s": ["string"],
        }  # fmt: skip
        assert field(snapshot, "$.n").null_ratio == 1

    def test_every_element_is_examined(self) -> None:
        items = [{"id": index} for index in range(999)] + [{"id": "last", "extra": 1}]
        snapshot = analyze(items)
        assert field(snapshot, "$[].id").types == ["integer", "string"]
        extra = field(snapshot, "$[].extra")
        assert (extra.present, extra.observations) == (1, 1000)
        assert not extra.always_present

    def test_nested_structures_and_nulls(self) -> None:
        snapshot = analyze(
            {"items": [{"geo": {"lat": 1.0}}, {"geo": None}, {"geo": {"lat": 2, "lon": 3}}]}
        )
        assert field(snapshot, "$.items[].geo").nulls == 1
        assert field(snapshot, "$.items[].geo.lat").observations == 2
        assert field(snapshot, "$.items[].geo.lat").types == ["number"]
        assert field(snapshot, "$.items[].geo.lon").presence_ratio == 0.5

    def test_empty_array_says_nothing_about_its_elements(self) -> None:
        snapshot = analyze({"items": []})
        assert types(snapshot) == {"$": ["object"], "$.items": ["array"]}

    def test_dictionaries_can_be_declared(self) -> None:
        document = {"rates": {f"C{index}": 1.5 for index in range(50)}}
        with pytest.raises(StructureLimitError, match="map_paths"):
            analyze(document, max_fields=10)
        snapshot = analyze(document, max_fields=10, map_paths=["rates"])
        assert field(snapshot, "$.rates{}").present == 50

    def test_ignored_paths_and_depth_limit(self) -> None:
        snapshot = analyze({"a": {"b": {"c": 1}}, "debug": 1}, ignored_paths=["debug"], max_depth=2)
        assert "$.debug" not in types(snapshot)
        assert "$.a.b" in types(snapshot)
        assert "$.a.b.c" not in types(snapshot)
        assert snapshot.depth_limited

    @pytest.mark.parametrize(
        ("body", "kind"),
        [
            (b"", ErrorKind.UNREADABLE),
            (b"  \n", ErrorKind.UNREADABLE),
            (b'{"a": 1,', ErrorKind.UNREADABLE),
            (b'{"a": NaN}', ErrorKind.UNREADABLE),
            (b"\xff\xfe\xfa", ErrorKind.UNREADABLE),
            (b"<!DOCTYPE html><html></html>", ErrorKind.UNEXPECTED_FORMAT),
            (b"[" * 200_000, ErrorKind.UNREADABLE),
        ],
    )
    def test_unusable_bodies(self, body: bytes, kind: ErrorKind) -> None:
        with pytest.raises(ContentError) as caught:
            decode_json(body)
        assert caught.value.kind is kind

    def test_encodings(self) -> None:
        text = '{"ville": "Orléans"}'
        assert decode_json(text.encode("utf-8-sig")) == {"ville": "Orléans"}
        assert decode_json(text.encode("utf-16")) == {"ville": "Orléans"}
        assert decode_json(text.encode("latin-1"), "latin-1") == {"ville": "Orléans"}

    def test_records_are_located_without_guessing(self) -> None:
        default = ParsingConfig()
        assert locate_records([1, 2], default) == ("$", 2)
        assert locate_records({"total": 9, "items": [1]}, default) == ("$.items", 1)
        assert locate_records({"a": [1], "b": [2]}, default) == (None, None)
        assert locate_records({"a": 1}, default) == (None, None)
        assert locate_records(3, default) == (None, None)

    def test_configured_records_path(self) -> None:
        config = ParsingConfig(records_path="data.items")
        assert locate_records({"data": {"items": [1, 2, 3]}}, config) == ("$.data.items", 3)
        for document in ({"data": {}}, {"data": {"items": {"a": 1}}}):
            with pytest.raises(ContentError):
                locate_records(document, config)
        keyed = ParsingConfig(records_path="data", map_paths=["data"])
        assert locate_records({"data": {"a": 1, "b": 2}}, keyed) == ("$.data", 2)

    def test_announced_total(self) -> None:
        config = ParsingConfig(total_path="meta.total")
        assert announced_total({"meta": {"total": 480}}, config) == 480
        assert announced_total({"meta": {"total": "480"}}, config) == 480
        for value in (True, "beaucoup", 1.5, None, -3):
            assert announced_total({"meta": {"total": value}}, config) is None
        assert announced_total({"total": 1}, ParsingConfig()) is None


class TestFingerprints:
    def test_order_does_not_matter(self) -> None:
        first = analyze([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
        second = analyze([{"b": "y", "a": 2}, {"b": "x", "a": 1}])
        assert first.fingerprint == second.fingerprint

    def test_values_and_counts_do_not_matter(self) -> None:
        assert analyze([{"a": 1}]).fingerprint == analyze([{"a": 5}] * 9).fingerprint
        assert analyze([{"a": 1}]).fingerprint == analyze([{"a": 1}, {"a": None}]).fingerprint

    def test_structure_matters(self) -> None:
        prints = {
            analyze(document).fingerprint
            for document in ([{"a": 1}], [{"a": "1"}], [{"a": [1]}], [{"b": 1}], {"a": 1})
        }
        assert len(prints) == 5

    def test_fingerprint_is_stable_over_time(self) -> None:
        """A change here would make every stored reference look modified."""
        assert analyze([{"a": 1, "b": {"c": "x"}}]).fingerprint == (
            "ad74c8857beeae93b1e3f06a847483793b496dcbc584dd84a43fe453082d5cbf"
        )

    def test_content_normalization(self) -> None:
        compact, spaced = b'{"a":1,"b":[1,2]}', b'{ "b": [1, 2],\n "a": 1 }'
        assert json_fingerprint(json.loads(compact)) == json_fingerprint(json.loads(spaced))
        assert json_fingerprint([1, 2]) != json_fingerprint([2, 1])

    def test_volatile_fields_are_excluded(self) -> None:
        first = {"generated_at": "08:00", "items": [{"id": 1, "seen": 5}]}
        second = {"generated_at": "09:00", "items": [{"id": 1, "seen": 6}]}
        volatile = ["generated_at", "items[].seen"]
        assert json_fingerprint(first) != json_fingerprint(second)
        assert json_fingerprint(first, volatile) == json_fingerprint(second, volatile)
        assert first["items"] == [{"id": 1, "seen": 5}]
        assert json_fingerprint({"a": [1, 2]}, ["a[]"]) == json_fingerprint({"a": []})

    def test_csv_fingerprint_ignores_presentation(self) -> None:
        config = ParsingConfig()
        comma = parse_csv(b'a,b\n1,"x"\n', config)
        semicolon = parse_csv(b"a;b\r\n1;x\r\n", config)
        assert rows_fingerprint(comma.header, comma.rows) == rows_fingerprint(
            semicolon.header, semicolon.rows
        )
        assert rows_fingerprint(["a", "t"], [["1", "8h"]], ["t"]) == rows_fingerprint(
            ["a", "t"], [["1", "9h"]], ["t"]
        )


class TestCsv:
    def test_inferred_types(self) -> None:
        snapshot = csv_snapshot(
            "i,n,b,d,t,code,mixed,empty\n"
            "1,1.5,true,2026-01-01,2026-01-01T08:00:00Z,01000,1,\n"
            "2,2,FALSE,2026-01-02,2026-01-02 09:00,75000,x,null\n"
        )
        assert types(snapshot) == {
            "i": ["integer"], "n": ["number"], "b": ["boolean"], "d": ["date"],
            "t": ["datetime"], "code": ["string"], "mixed": ["string"], "empty": [],
        }  # fmt: skip
        assert all(item.inferred for item in snapshot.fields)
        assert field(snapshot, "empty").nulls == 2

    def test_types_widen_in_any_order(self) -> None:
        assert types(csv_snapshot("a,b\n1,2026-01-01\n2.5,2026-01-01T08:00\n")) == {
            "a": ["number"],
            "b": ["datetime"],
        }
        assert types(csv_snapshot("a,b\n2.5,2026-01-01T08:00\n1,2026-01-01\n")) == {
            "a": ["number"],
            "b": ["datetime"],
        }

    def test_decimal_comma(self) -> None:
        text = "ville;prix\nDijon;1,5\nLyon;2\n"
        assert types(csv_snapshot(text, csv={"decimal": ","}))["prix"] == ["number"]
        assert types(csv_snapshot(text))["prix"] == ["string"]

    @pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
    def test_delimiter_detection(self, delimiter: str) -> None:
        text = "\n".join(delimiter.join(["nom", "valeur", "x"]) for _ in range(5))
        assert detect_delimiter(text) == delimiter

    def test_single_column_and_configured_delimiter(self) -> None:
        assert detect_delimiter("nom\nDijon\n") == ","
        snapshot = csv_snapshot("a;b,c\n1;2,3\n", csv={"delimiter": ";"})
        assert snapshot.column_order == ["a", "b,c"]

    def test_encodings(self) -> None:
        for encoding, expected in [("utf-8", "utf-8"), ("utf-8-sig", "utf-8-sig"),
                                   ("cp1252", "cp1252"), ("utf-16", "utf-16")]:  # fmt: skip
            snapshot = csv_snapshot("ville,œuvre\nOrléans,1\n".encode(encoding))
            assert snapshot.column_order == ["ville", "œuvre"]
            assert snapshot.attributes["encoding"] == expected
        with pytest.raises(ContentError):
            csv_snapshot("ville\nOrléans".encode("latin-1"), csv={"encoding": "utf-8"})

    def test_malformed_rows_are_counted_and_excluded(self) -> None:
        table = parse_csv(b"a,b\n1,2\n3\n4,5,6\n7,8\n", ParsingConfig())
        assert table.rows == [["1", "2"], ["7", "8"]]
        assert table.malformed_rows == 2

    def test_quoted_line_breaks_and_unusual_separators(self) -> None:
        table = parse_csv('a,b\n"x\ny",2\nu v,3\n'.encode(), ParsingConfig())
        assert table.rows == [["x\ny", "2"], ["u v", "3"]]

    def test_unclosed_quote_is_reported(self) -> None:
        table = parse_csv(b'a,b\n1,2\n"3,4\n', ParsingConfig())
        assert table.malformed_rows >= 1
        assert table.notes

    def test_headers(self) -> None:
        table = parse_csv(b"a,a,\n1,2,3\n", ParsingConfig())
        assert table.header == ["a", "a#2", "colonne_3"]
        config = ParsingConfig.model_validate({"csv": {"has_header": False}})
        assert parse_csv(b"1,2\n3,4\n", config).header == ["colonne_1", "colonne_2"]

    @pytest.mark.parametrize(
        ("body", "kind"),
        [
            (b"", ErrorKind.UNREADABLE),
            (b"<html><body>", ErrorKind.UNEXPECTED_FORMAT),
            (b'{"a": 1}', ErrorKind.UNEXPECTED_FORMAT),
            (b"PK\x03\x04\x00\x00binary", ErrorKind.UNEXPECTED_FORMAT),
        ],
    )
    def test_unusable_bodies(self, body: bytes, kind: ErrorKind) -> None:
        with pytest.raises(ContentError) as caught:
            parse_csv(body, ParsingConfig())
        assert caught.value.kind is kind

    def test_column_limit(self) -> None:
        with pytest.raises(StructureLimitError):
            parse_csv(b"a,b,c\n1,2,3\n", ParsingConfig(max_fields=2))
