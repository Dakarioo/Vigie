from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from vigie.collectors.csv_parser import analyze_csv, parse_csv
from vigie.collectors.json_parser import analyze_json
from vigie.models.config import ParsingConfig
from vigie.models.enums import MutationKind, Severity
from vigie.models.results import SchemaMutation, SchemaSnapshot
from vigie.mutations.schema_diff import compare_schemas, is_conclusive

NOW = datetime(2026, 1, 1, tzinfo=UTC)
CONFIG = ParsingConfig()


def js(document: Any) -> SchemaSnapshot:
    return analyze_json(document, CONFIG, None)


def cs(text: str) -> SchemaSnapshot:
    return analyze_csv(parse_csv(text.encode(), CONFIG), CONFIG)


def diff(before: SchemaSnapshot, after: SchemaSnapshot, **options: Any) -> list[SchemaMutation]:
    return compare_schemas(
        before, after, source_id="s", reference="baseline", detected_at=NOW, **options
    )


def kinds(mutations: list[SchemaMutation]) -> list[tuple[str, str]]:
    return [(mutation.kind.value, mutation.field) for mutation in mutations]


def test_identical_schemas() -> None:
    assert diff(js([{"a": 1}]), js([{"a": 2}, {"a": 3}])) == []


def test_field_added_and_removed() -> None:
    mutations = diff(js([{"a": 1, "old_name_x": "v"}]), js([{"a": 1, "zzz": 5}]))
    assert kinds(mutations) == [("field_removed", "$[].old_name_x"), ("field_added", "$[].zzz")]
    removed, added = mutations
    assert removed.severity is Severity.HIGH
    assert removed.previous["types"] == ["string"]
    assert added.severity is Severity.LOW
    assert "pourraient" in removed.potential_impact
    assert removed.recommendation


def test_type_change() -> None:
    (mutation,) = diff(js({"products": [{"price": 1.5}]}), js({"products": [{"price": "1.5"}]}))
    assert mutation.kind is MutationKind.TYPE_CHANGED
    assert mutation.field == "$.products[].price"
    assert mutation.previous == {"types": ["number"]}
    assert mutation.current == {"types": ["string"]}
    assert mutation.severity is Severity.HIGH


@pytest.mark.parametrize(
    ("before", "after", "kind", "severity"),
    [
        ([1], [1, "x"], MutationKind.TYPE_ADDED, Severity.MEDIUM),
        ([1, "x"], [1], MutationKind.TYPE_REMOVED, Severity.INFO),
        ([1], [1.5], MutationKind.TYPE_CHANGED, Severity.LOW),
        ([1.5], [1], MutationKind.TYPE_REMOVED, Severity.INFO),
        ([1], [{"b": 1}], MutationKind.STRUCTURE_CHANGED, Severity.CRITICAL),
    ],
)
def test_type_variations(
    before: list[Any], after: list[Any], kind: MutationKind, severity: Severity
) -> None:
    (mutation,) = diff(js([{"a": value} for value in before]), js([{"a": v} for v in after]))
    assert (mutation.kind, mutation.severity) == (kind, severity)


def test_nested_change_is_reported_once() -> None:
    before = js({"a": {"b": {"c": 1, "d": 2}}})
    assert kinds(diff(before, js({"a": {}}))) == [("field_removed", "$.a.b")]
    assert kinds(diff(before, js({"a": [1]}))) == [("structure_changed", "$.a")]
    assert kinds(diff(js({"a": {}}), before)) == [("field_added", "$.a.b")]
    assert kinds(diff(before, js({"a": {"b": {"c": 1, "d": "2"}}}))) == [
        ("type_changed", "$.a.b.d")
    ]


def test_missing_observations_are_not_deletions() -> None:
    before = js({"items": [{"id": 1, "geo": {"lat": 1}}]})
    assert diff(before, js({"items": []})) == []
    assert kinds(diff(before, js({"items": [{"id": 1, "geo": None}]}))) == [
        ("nullability_changed", "$.items[].geo")
    ]
    discovered = diff(js({"items": []}), before)
    assert kinds(discovered) == [("field_discovered", "$.items[]")]
    assert discovered[0].severity is Severity.INFO


def test_optional_field_absence_is_minor() -> None:
    before = js([{"a": 1, "b": 1}, {"a": 1}])
    (mutation,) = diff(before, js([{"a": 1}]))
    assert mutation.kind is MutationKind.FIELD_REMOVED
    assert mutation.severity is Severity.LOW


def test_presence_and_nullability() -> None:
    full = js([{"a": 1}] * 10)
    (presence,) = diff(full, js([{"a": 1}] * 9 + [{}]))
    assert presence.kind is MutationKind.PRESENCE_CHANGED
    assert presence.current["presence_ratio"] == 0.9
    (nulls,) = diff(full, js([{"a": 1}] * 9 + [{"a": None}]))
    assert (nulls.kind, nulls.severity) == (MutationKind.NULLABILITY_CHANGED, Severity.LOW)
    (all_nulls,) = diff(full, js([{"a": None}]))
    assert all_nulls.severity is Severity.HIGH
    half = js([{"a": 1}, {}])
    assert diff(half, js([{"a": 1}] * 6 + [{}] * 4)) == []
    assert kinds(diff(half, full)) == [("presence_changed", "$[].a")]
    assert diff(half, full, presence_tolerance=0.9) == []


def test_severities_can_be_configured() -> None:
    (mutation,) = diff(
        js({"a": 1}),
        js({"a": 1, "b": 1}),
        severities={MutationKind.FIELD_ADDED: Severity.CRITICAL},
    )
    assert mutation.severity is Severity.CRITICAL


def test_csv_changes() -> None:
    before = cs("id,ville,temp\n1,Dijon,12.5\n")
    added = diff(before, cs("id,ville,temp,vent\n1,Dijon,12.5,3\n"))
    assert kinds(added) == [("field_added", "vent")]
    reordered = diff(before, cs("ville,id,temp\nDijon,1,12.5\n"))
    assert kinds(reordered) == [("column_order_changed", "columns")]
    assert reordered[0].severity is Severity.LOW
    separator = diff(before, cs("id;ville;temp\n1;Dijon;12.5\n"))
    assert kinds(separator) == [("format_changed", "delimiter")]
    assert diff(before, cs("id,ville,temp\n")) == []


def test_encoding_change() -> None:
    def snapshot(encoding: str, city: str) -> SchemaSnapshot:
        return analyze_csv(parse_csv(f"id,v\n1,{city}\n".encode(encoding), CONFIG), CONFIG)

    assert kinds(diff(snapshot("utf-8", "Orléans"), snapshot("cp1252", "Orléans"))) == [
        ("format_changed", "encoding")
    ]
    assert diff(snapshot("utf-8", "Dijon"), snapshot("cp1252", "Orléans")) == []


def test_rename_is_only_a_hypothesis() -> None:
    mutations = diff(
        cs("id,temperature\n1,12.5\n2,13.5\n"), cs("id,temperature_c\n1,12.5\n2,13.5\n")
    )
    assert [item.kind.value for item in mutations] == [
        "field_removed",
        "field_added",
        "rename_suspected",
    ]
    rename = mutations[-1]
    assert rename.hypothesis
    assert rename.severity is Severity.INFO
    assert rename.description.startswith("Hypothèse")
    assert not any(item.hypothesis for item in mutations[:2])


def test_rename_requires_the_same_parent_and_type() -> None:
    before = js({"a": {"price": 1.5}, "b": {"x": 1}})
    moved = diff(before, js({"a": {}, "b": {"x": 1, "price": 1.5}}))
    assert "rename_suspected" not in [item.kind.value for item in moved]
    retyped = diff(js({"price": 1.5}), js({"prices": "1.5"}))
    assert "rename_suspected" not in [item.kind.value for item in retyped]
    renamed = diff(js({"unit_price": 1.5, "unit_cost": 2.5}), js({"unitprice": 1.5}))
    assert kinds(renamed).count(("rename_suspected", "$.unit_price")) == 1


def test_format_switch() -> None:
    (mutation,) = diff(js({"a": 1}), cs("a\n1\n"))
    assert mutation.kind is MutationKind.FORMAT_CHANGED
    assert mutation.severity is Severity.CRITICAL


def test_conclusive_observations() -> None:
    assert not is_conclusive("$.items[].a", js({"items": []}))
    assert is_conclusive("$.items[].a", js({"items": [{"b": 1}]}))
    assert is_conclusive("$.items", js({"items": []}))
    assert not is_conclusive("a", cs("a,b\n"))
    assert is_conclusive("a", cs("a,b\n1,2\n"))
