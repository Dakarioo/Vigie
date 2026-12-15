"""Complete verifications: collection, checks, references, incidents and persistence."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from vigie import VigieEngine
from vigie.demo.server import DemoServer, Step, csv_step, json_step, products, stations_csv
from vigie.errors import ConflictError, NotFoundError, VigieError
from vigie.models.config import Settings
from vigie.models.enums import (
    BaselineOrigin,
    CheckStatus,
    ContentState,
    ErrorKind,
    IncidentCategory,
    IncidentEventKind,
    IncidentState,
    Outcome,
    Severity,
)
from vigie.models.results import CheckResult, Incident
from vigie.storage.repository import Repository

AddSource = Callable[..., str]


def incidents(engine: VigieEngine, **options: Any) -> list[Incident]:
    with engine.database.read() as session:
        return Repository(session).incidents(**options)


def verdict(result: CheckResult, category: IncidentCategory) -> Any:
    return next(item for item in result.checks if item.check is category)


async def repeat(engine: VigieEngine, times: int, clock: Any = None) -> list[CheckResult]:
    results = []
    for _ in range(times):
        if clock:
            clock.advance(minutes=5)
        results.append(await engine.check_source("source"))
    return results


async def test_first_verification_creates_the_reference(
    engine: VigieEngine, add_source: AddSource, clock: Any
) -> None:
    add_source("/json/stable")
    result = await engine.check_source("source")
    assert result.outcome is Outcome.AVAILABLE
    assert result.healthy
    assert result.content_state is ContentState.FIRST_OBSERVATION
    assert result.metric("record_count") == 20
    with engine.database.read() as session:
        repository = Repository(session)
        baseline = repository.active_baseline("source")
        (stored,) = repository.runs("source")
    assert baseline is not None
    assert baseline.origin is BaselineOrigin.INITIAL
    assert baseline.approved_at == clock.now
    assert baseline.fingerprint == result.schema_fingerprint == stored.schema_fingerprint
    assert {item.name: item.value for item in stored.metrics} == {
        item.name: item.value for item in result.metrics
    }


async def test_not_modified_answer_reuses_the_last_observation(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/stable")
    first, second = await repeat(engine, 2)
    assert second.not_modified
    assert second.http_status == 304
    assert second.outcome is Outcome.AVAILABLE
    assert second.content_state is ContentState.UNCHANGED
    assert second.schema_fingerprint == first.schema_fingerprint
    assert second.metric("record_count") is None  # nothing was measured
    assert verdict(second, IncidentCategory.VOLUME).details["received"] == 20


async def test_not_modified_answer_does_not_hide_an_open_mutation(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add(
        "/changing", json_step(products(), etag=True), json_step(products(stock=None), etag=True)
    )
    add_source("/changing")
    results = await repeat(engine, 4)
    assert [item.not_modified for item in results] == [False, False, True, True]
    (incident,) = incidents(engine)
    assert incident.state is IncidentState.OPEN
    assert incident.occurrences == 3


async def test_freshness_keeps_aging_behind_304(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    document = {"updated_at": clock.now.isoformat(), "items": [{"id": 1}]}
    server.add("/dated", json_step(document, etag=True))
    add_source(
        "/dated",
        checks={
            "freshness": {
                "enabled": True, "method": "field", "path": "updated_at",
                "critical_age_seconds": "1h",
            }
        },
    )  # fmt: skip
    assert (await engine.check_source("source")).healthy
    clock.advance(hours=2)
    result = await engine.check_source("source")
    assert result.not_modified
    assert result.metric("data_age_seconds") == 7200
    assert [item.category for item in incidents(engine)] == [IncidentCategory.FRESHNESS]


async def test_persistent_mutation_stays_open_until_approval(
    engine: VigieEngine, add_source: AddSource, clock: Any
) -> None:
    add_source("/json/type-changed")
    results = await repeat(engine, 5, clock)
    assert [len(item.recent_mutations) for item in results] == [0, 0, 1, 0, 0]
    assert [len(item.baseline_mutations) for item in results] == [0, 0, 1, 1, 1]
    (incident,) = incidents(engine)
    assert incident.occurrences == 3
    assert incident.severity is Severity.HIGH
    assert incident.evidence["field"] == "$.products[].price"
    mutation = results[-1].baseline_mutations[0]
    assert mutation.id is not None
    assert mutation.detected_at == results[2].finished_at

    baseline, changes = engine.approve_schema("source", note="Migration annoncée")
    assert baseline.origin is BaselineOrigin.APPROVED
    assert [change.incident_id for change in changes] == [incident.id]
    (incident,) = incidents(engine)
    assert incident.state is IncidentState.RESOLVED
    assert "approuvé" in incident.events[-1].note
    (result,) = await repeat(engine, 1, clock)
    assert result.healthy
    with engine.database.read() as session:
        history = Repository(session).baselines("source")
    assert [item.superseded_at is None for item in history] == [True, False]
    assert history[0].note == "Migration annoncée"


async def test_an_older_version_can_be_approved(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/json/field-removed")
    await repeat(engine, 3)
    with engine.database.read() as session:
        latest, oldest = Repository(session).versions("source")
    engine.approve_schema("source", version_id=latest.id)
    assert engine.compare_with_baseline("source")[2] == []
    engine.approve_schema("source", version_id=oldest.id)
    assert len(engine.compare_with_baseline("source")[2]) == 1
    with pytest.raises(ConflictError):
        engine.approve_schema("source", version_id=999)


async def test_invalid_answer_never_replaces_the_reference(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add(
        "/bad",
        json_step(products()),
        Step(b"{broken"),
        Step(b"<!doctype html>", content_type="text/html"),
        json_step({"total": 0, "products": []}),
        json_step(products()),
    )
    add_source("/bad")
    results = await repeat(engine, 5)
    assert [item.outcome for item in results] == [
        Outcome.AVAILABLE, Outcome.AVAILABLE_INVALID, Outcome.AVAILABLE_INVALID,
        Outcome.AVAILABLE, Outcome.AVAILABLE,
    ]  # fmt: skip
    assert [item.error for item in results[1:3]] == [
        ErrorKind.UNREADABLE,
        ErrorKind.UNEXPECTED_FORMAT,
    ]
    with engine.database.read() as session:
        repository = Repository(session)
        assert len(repository.baselines("source")) == 1
        assert len(repository.versions("source")) == 1
    assert all(item.recent_mutations == [] for item in results)
    assert all(item.state is IncidentState.RESOLVED for item in incidents(engine))


async def test_empty_first_answer_is_not_a_reference(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/late", json_step([]), json_step([{"id": 1}]))
    add_source("/late")
    first, second = await repeat(engine, 2)
    assert verdict(first, IncidentCategory.SCHEMA).status is CheckStatus.NOT_EVALUABLE
    assert "Référence initiale créée" in verdict(second, IncidentCategory.SCHEMA).message


async def test_empty_answer_does_not_resolve_a_mutation(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add(
        "/mix", json_step(products()), json_step(products(stock=None)),
        json_step({"total": 480, "products": []}), json_step(products(stock=None)),
        json_step(products()),
    )  # fmt: skip
    add_source("/mix", checks={"volume": {"enabled": False}})
    states = []
    for _ in range(5):
        await engine.check_source("source")
        states.append([(item.state.value, item.occurrences) for item in incidents(engine)])
    assert states == [[], [("open", 1)], [("open", 1)], [("open", 2)], [("resolved", 2)]]


async def test_large_changes_are_grouped(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    wide = [{f"field_{index}": index for index in range(30)}]
    server.add("/wide", json_step(wide), json_step([{"other": 1}]), json_step(wide))
    add_source("/wide")
    _, changed, _ = await repeat(engine, 3)
    assert len(changed.baseline_mutations) > 30 - 1
    (incident,) = incidents(engine)
    assert incident.identity == "grouped"
    assert incident.state is IncidentState.RESOLVED


async def test_volume_drop_stays_visible_until_accepted(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/volume-drop")
    results = await repeat(engine, 5)
    assert [verdict(item, IncidentCategory.VOLUME).status.value for item in results] == [
        "ok", "ok", "failed", "failed", "failed",
    ]  # fmt: skip
    (incident,) = incidents(engine)
    assert incident.rule == "volume.decrease"
    assert incident.occurrences == 3
    value, changes = engine.approve_volume("source")
    assert (value, len(changes)) == (4, 1)
    assert (await engine.check_source("source")).healthy


async def test_received_and_announced_volumes_are_distinct(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/field-added", parsing={"total_path": "total"})
    result = await engine.check_source("source")
    assert result.metric("record_count") == 20
    assert result.metric("announced_total") == 480
    assert "reçus" in verdict(result, IncidentCategory.VOLUME).message


async def test_outage_lifecycle(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    down, up = Step(status=500), json_step({"a": 1})
    server.add("/outage", up, down, down, down, up, down, down)
    add_source("/outage", retry={"max_attempts": 1})
    await repeat(engine, 2, clock)
    assert incidents(engine) == []  # one failure is below the configured threshold
    await repeat(engine, 2, clock)
    (incident,) = incidents(engine)
    assert incident.occurrences == 3
    assert incident.last_observed_at - incident.first_detected_at == timedelta(minutes=10)
    await repeat(engine, 1, clock)
    assert incidents(engine)[0].state is IncidentState.RESOLVED
    await repeat(engine, 2, clock)
    second, first = incidents(engine)
    assert (first.state, second.state) == (IncidentState.RESOLVED, IncidentState.OPEN)
    assert second.id != first.id


async def test_acknowledged_incident_remains_active(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/field-removed")
    await repeat(engine, 3)
    (incident,) = incidents(engine)
    acknowledged = engine.acknowledge_incident(incident.id, "Vu avec le fournisseur")
    assert acknowledged.state is IncidentState.ACKNOWLEDGED
    with pytest.raises(ConflictError):
        engine.acknowledge_incident(incident.id)
    await repeat(engine, 1)
    (incident,) = incidents(engine)
    assert incident.state is IncidentState.ACKNOWLEDGED
    assert incident.occurrences == 2
    engine.close_incident(incident.id)
    with pytest.raises(ConflictError):
        engine.close_incident(incident.id)
    await repeat(engine, 1)
    assert [item.state.value for item in incidents(engine)] == ["open", "resolved"]
    with pytest.raises(NotFoundError):
        engine.acknowledge_incident(999)


async def test_aggravation_reopens_an_acknowledged_incident(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/slower", json_step({}, delay=0.06), json_step({}, delay=0.35))
    add_source(
        "/slower",
        checks={"latency": {"warning_ms": 30, "critical_ms": 300, "consecutive_failures": 1}},
    )
    await repeat(engine, 1)
    (incident,) = incidents(engine)
    assert incident.severity is Severity.MEDIUM
    engine.acknowledge_incident(incident.id)
    await repeat(engine, 1)
    (incident,) = incidents(engine)
    assert incident.severity is Severity.HIGH
    assert incident.state is IncidentState.OPEN
    assert incident.events[-1].kind is IncidentEventKind.REOPENED


async def test_unperformed_verification_changes_no_incident(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    limited = Step(status=429, headers={"Retry-After": "600"})
    server.add("/limited", limited, json_step({"a": 1}))
    add_source("/limited", checks={"availability": {"consecutive_failures": 1}})
    await repeat(engine, 1)
    (before,) = incidents(engine)
    requests = len(server.requests)
    (deferred,) = await repeat(engine, 1, clock)
    assert deferred.outcome is Outcome.NOT_PERFORMED
    assert deferred.error is ErrorKind.DEFERRED
    assert len(server.requests) == requests
    assert incidents(engine) == [before]
    clock.advance(minutes=10)
    await repeat(engine, 1)
    assert incidents(engine)[0].state is IncidentState.RESOLVED


async def test_blocked_target_proves_nothing_about_the_source(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/redirect/metadata")
    result = await engine.check_source("source")
    assert result.outcome is Outcome.UNKNOWN
    assert result.error is ErrorKind.BLOCKED_REDIRECT
    assert incidents(engine) == []


async def test_retry_success_is_not_silent(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/flaky")
    result = await engine.check_source("source")
    assert result.outcome is Outcome.AVAILABLE
    assert result.recovered_after_retry
    assert verdict(result, IncidentCategory.AVAILABILITY).status is CheckStatus.WARNING


async def test_http_endpoint_with_head(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    checks = {"freshness": {"enabled": True}}
    add_source("/json/stable", format="http", method="HEAD", checks=checks)
    result = await engine.check_source("source")
    assert server.requests[-1][0] == "HEAD"
    assert result.outcome is Outcome.AVAILABLE
    assert {item.check.value for item in result.checks} == {
        "availability", "latency", "content", "freshness",
    }  # fmt: skip
    assert result.metric("response_bytes") is None


async def test_availability_protocol_does_not_read_the_data(
    engine: VigieEngine, add_source: AddSource
) -> None:
    add_source("/json/invalid", protocol="disponibilite")
    result = await engine.check_source("source")
    assert result.outcome is Outcome.AVAILABLE
    assert {item.check.value for item in result.checks} == {"availability", "latency"}


async def test_csv_source(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    old = stations_csv()
    server.add(
        "/csv", csv_step(old), csv_step(old + "broken\n"), csv_step("a,b\n" + "x\n" * 5 + "1,2\n")
    )
    add_source(
        "/csv",
        format="csv",
        checks={
            "freshness": {
                "enabled": True, "method": "records_max", "path": "date",
                "warning_age_seconds": "7d",
            }
        },
    )  # fmt: skip
    first, second, third = await repeat(engine, 3)
    assert first.metric("column_count") == 4
    assert verdict(first, IncidentCategory.FRESHNESS).status is CheckStatus.WARNING
    assert verdict(second, IncidentCategory.CONTENT).details["malformed_rows"] == 1
    assert second.outcome is Outcome.AVAILABLE
    assert third.outcome is Outcome.AVAILABLE_INVALID
    assert "mal formée" in third.message


async def test_missing_records_path_is_reported(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/json/stable", parsing={"records_path": "absent.items"})
    result = await engine.check_source("source")
    assert result.outcome is Outcome.AVAILABLE_INVALID
    assert "introuvable" in result.message


async def test_structure_limit_is_not_a_failure(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/json/stable", parsing={"max_fields": 3})
    result = await engine.check_source("source")
    assert result.outcome is Outcome.AVAILABLE
    schema = verdict(result, IncidentCategory.SCHEMA)
    assert schema.status is CheckStatus.NOT_EVALUABLE
    assert "map_paths" in schema.message


async def test_changing_the_url_resets_comparisons_but_not_the_reference(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    add_source("/json/stable")
    await repeat(engine, 2)
    server.add("/v2", json_step(products(3, stock=None)))
    engine.registry.update("source", {"url": server.url("/v2")})
    result = await engine.check_source("source")
    assert not result.not_modified
    assert result.content_state is ContentState.FIRST_OBSERVATION
    assert result.recent_mutations == []
    assert len(result.baseline_mutations) == 1
    assert verdict(result, IncidentCategory.VOLUME).status is CheckStatus.OK


async def test_overlapping_verifications_are_refused(
    engine: VigieEngine, add_source: AddSource, settings: Settings, server: DemoServer
) -> None:
    add_source("/slow")
    async with VigieEngine.open(settings) as other:
        running = asyncio.create_task(engine.check_source("source"))
        while not server.requests:
            await asyncio.sleep(0.01)
        same_process = await engine.check_source("source")
        other.clock = engine.clock
        other_process = await other.check_source("source")
        first = await running
    assert first.outcome is Outcome.AVAILABLE
    assert same_process.error is other_process.error is ErrorKind.OVERLAP
    assert len(server.requests) == 1


async def test_cancelled_verification_is_recorded_and_released(
    engine: VigieEngine, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/hang", json_step({}, delay=30), json_step({"a": 1}))
    add_source("/hang")
    task = asyncio.create_task(engine.check_source("source"))
    while not server.requests:
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with engine.database.read() as session:
        (run,) = Repository(session).runs("source")
    assert run.outcome is Outcome.NOT_PERFORMED
    assert run.error is ErrorKind.INTERRUPTED
    assert (await engine.check_source("source")).outcome is Outcome.AVAILABLE


async def test_unknown_source_and_missing_database(engine: VigieEngine, tmp_path: Path) -> None:
    with pytest.raises(NotFoundError):
        await engine.check_source("absent")
    with pytest.raises(VigieError, match="vigie init"):
        VigieEngine.open(Settings(database=str(tmp_path / "none.db")))


async def test_public_api_from_a_file(tmp_path: Path, server: DemoServer) -> None:
    file = tmp_path / "config.yaml"
    file.write_text(
        f"""
version: 1
settings:
  database: "{(tmp_path / "api.db").as_posix()}"
  demo_server_port: {server.port}
sources:
  - {{name: Weather API, url: "{server.url("/json/stable")}", format: json}}
  - {{name: Autre, url: "{server.url("/csv/stable")}", format: csv}}
  - {{name: Inactive, url: "{server.url("/status/404")}", format: json, enabled: false}}
""",
        encoding="utf-8",
    )
    engine = VigieEngine.from_config(file)
    async with engine:
        result = await engine.check_source("weather-api")
        everything = await engine.check_all()
    assert CheckResult.model_validate_json(result.model_dump_json()) == result
    assert {item.source_id for item in everything} == {"weather-api", "autre"}


async def test_history_never_contains_the_data(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.setenv("SOURCE_TOKEN", "hunter2-secret")
    server.add("/private", json_step([{"email": "someone@example.org"}]), Step(status=500))
    add_source(
        "/private?token=${SOURCE_TOKEN}", headers={"Authorization": "Bearer ${SOURCE_TOKEN}"}
    )
    await repeat(engine, 3)
    engine.database.compact()
    stored = b"".join(
        file.read_bytes() for file in Path(settings.database).parent.glob("vigie.db*")
    )
    assert b"${SOURCE_TOKEN}" in stored
    assert b"hunter2" not in stored
    assert b"someone@example.org" not in stored


async def test_internal_error_is_recorded_without_accusing_the_source(
    engine: VigieEngine, add_source: AddSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_source("/json/stable")

    async def broken(*_: Any) -> None:
        raise RuntimeError("bug")

    with monkeypatch.context() as patch:
        patch.setattr(engine.collector, "collect", broken)
        with pytest.raises(RuntimeError):
            await engine.check_source("source")
    with engine.database.read() as session:
        (run,) = Repository(session).runs("source")
    assert run.outcome is Outcome.NOT_PERFORMED
    assert run.message == "Erreur interne de Vigie."
    assert (await engine.check_source("source")).healthy  # the lease has been released
