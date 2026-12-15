"""SQLite storage: migrations, constraints, transactions, retention and exports."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from vigie import VigieEngine
from vigie.analytics.history import aggregate, summarize
from vigie.config.loader import load_config
from vigie.demo.server import DemoServer, Step, json_step, products
from vigie.errors import ConfigurationError, ConflictError, NotFoundError, StorageError
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import IncidentState, Trigger
from vigie.models.results import MonitoringGap
from vigie.reporting.exports import export_csv, export_json
from vigie.reporting.markdown import render_report
from vigie.sources.registry import SourceRegistry
from vigie.storage.database import Database
from vigie.storage.repository import Repository
from vigie.storage.tables import Base, MetricRow, SourceRow

AddSource = Callable[..., str]
SOURCE = SourceConfig(name="Kept", url="https://example.org", format="json")


def rows(session: Session, table: Any) -> int:
    return session.scalar(select(func.count()).select_from(table)) or 0


def test_migrations_produce_the_declared_model(database: Database) -> None:
    with database.read() as session:
        connection = session.connection()
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []
        assert session.scalar(text("PRAGMA journal_mode")) == "wal"
        assert session.scalar(text("PRAGMA foreign_keys")) == 1


def test_reopening_keeps_the_data(database: Database) -> None:
    SourceRegistry(database, Settings()).add(SOURCE)
    again = Database.open(database.path)
    assert SourceRegistry(again, Settings()).get("kept").config.name == "Kept"
    assert again.revision() == database.revision()
    again.close()


def test_database_from_a_newer_version_is_refused(database: Database) -> None:
    with database.write() as session:
        session.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    with pytest.raises(StorageError, match="plus récente"):
        Database.open(database.path)


def test_unusable_databases(tmp_path: Path) -> None:
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"this is not a database" * 100)
    with pytest.raises(StorageError):
        Database.open(broken)
    with pytest.raises(StorageError, match="vigie init"):
        Database.open(tmp_path / "absent.db")
    (tmp_path / "file").write_text("")
    with pytest.raises(StorageError):
        Database.open(tmp_path / "file" / "vigie.db", create=True)


def test_locked_database_is_explained(database: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("vigie.storage.database.BUSY_TIMEOUT_MS", 20)
    impatient = Database(database.path)
    with (
        database.write() as session,
        pytest.raises(StorageError, match="autre processus"),
        impatient.write() as other,
    ):
        session.execute(text("SELECT 1"))
        other.execute(text("SELECT 1"))
    impatient.close()


def test_transactions_are_atomic(database: Database) -> None:
    SourceRegistry(database, Settings()).add(SOURCE)
    with pytest.raises(RuntimeError), database.write() as session:
        session.execute(text("DELETE FROM sources"))
        raise RuntimeError
    with pytest.raises(ConflictError), database.write() as session:
        session.execute(text("UPDATE sources SET protocol_id = 'absent'"))
    with database.read() as session:
        assert rows(session, SourceRow) == 1


class TestRegistry:
    def test_import_is_repeatable(self, engine: VigieEngine, tmp_path: Path) -> None:
        file = tmp_path / "import.yaml"
        content = """
version: 1
protocols:
  - {id: hebdo, name: Hebdomadaire, extends: structure, interval_seconds: 7d}
sources:
  - {name: A, url: "https://example.org/a", format: json, protocol: hebdo}
  - {name: B, url: "https://example.org/b", format: csv}
"""
        file.write_text(content, encoding="utf-8")
        first = engine.registry.import_config(load_config(file))
        assert (first.added, first.updated, first.unchanged) == (["a", "b"], [], [])
        assert engine.registry.import_config(load_config(file)).unchanged == ["a", "b"]
        file.write_text(content.replace("org/b", "org/b2"), encoding="utf-8")
        assert engine.registry.import_config(load_config(file)).updated == ["b"]
        assert engine.registry.get("a").effective.interval_seconds == 7 * 86400

    def test_modification_keeps_the_other_settings(
        self, engine: VigieEngine, add_source: AddSource
    ) -> None:
        add_source("/json/stable", checks={"volume": {"min_records": 3}})
        engine.registry.update("source", {"checks": {"volume": {"max_records": 9}}})
        volume = engine.registry.get("source").effective.checks.volume
        assert (volume.min_records, volume.max_records) == (3, 9)
        with pytest.raises(ConfigurationError):
            engine.registry.update("source", {"checks": {"volume": {"min_records": 10}}})
        assert engine.registry.get("source").effective.checks.volume.min_records == 3

    def test_conflicts(self, engine: VigieEngine, add_source: AddSource) -> None:
        add_source("/json/stable")
        with pytest.raises(ConflictError):
            add_source("/json/stable")
        for action in (engine.registry.remove, engine.registry.get):
            with pytest.raises(NotFoundError):
                action("absent")
        assert engine.registry.set_enabled("source", False)
        assert not engine.registry.set_enabled("source", False)
        assert engine.registry.all(enabled_only=True) == []

    async def test_removal_deletes_the_whole_history(
        self, engine: VigieEngine, add_source: AddSource
    ) -> None:
        add_source("/json/field-removed")
        for _ in range(3):
            await engine.check_source("source")
        engine.registry.remove("source")
        with engine.database.read() as session:
            for table in Base.metadata.sorted_tables:
                assert rows(session, table) == 0 or table.name == "protocols"


async def test_retention(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    other = {"unrelated": True}
    server.add(
        "/old", json_step(products()), Step(status=500), Step(status=500), json_step(other),
        json_step(products()), json_step(other),
    )  # fmt: skip
    add_source("/old", retry={"max_attempts": 1})
    for _ in range(6):
        clock.advance(minutes=5)
        await engine.check_source("source")
    clock.advance(days=engine.settings.retention_days - 1)
    assert set(engine.purge().values()) == {0}
    clock.advance(days=2)
    assert engine.purge()["check_runs"] == 6
    with engine.database.read() as session:
        repository = Repository(session)
        assert repository.active_baseline("source") is not None
        # The structure last observed is still needed by the next comparison.
        assert len(repository.versions("source")) == 1
        assert {item.state for item in repository.incidents()} == {IncidentState.OPEN}
        assert rows(session, MetricRow) == 0
    result = await engine.check_source("source")
    assert result.baseline_mutations


async def test_gaps_are_recorded_and_reported(
    engine: VigieEngine, add_source: AddSource, clock: Any
) -> None:
    add_source("/json/stable", interval_seconds="1h")
    start = clock.now
    for hours in (0, 1, 5, 1):
        clock.advance(hours=hours)
        await engine.check_source("source", Trigger.SCHEDULED)
    end = clock.now + timedelta(hours=1)
    source = engine.registry.get("source").effective
    with engine.database.read() as session:
        summary = summarize(session, source, start, end)
        periods = aggregate(session, source, start, end, "hour")
        with pytest.raises(ConfigurationError):
            aggregate(session, source, start, start + timedelta(days=365), "hour")
    assert summary.gaps == [
        MonitoringGap(
            source_id="source",
            started_at=start + timedelta(hours=1),
            ended_at=start + timedelta(hours=6),
            missed_checks=4,
        )
    ]
    assert summary.availability == 1
    assert [period.checks for period in periods] == [1, 1, 0, 0, 0, 0, 1, 1]
    assert periods[2].availability is None


async def test_summary_counts(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    server.add(
        "/mixed", json_step(products()), Step(status=500), Step(b"{bad"),
        Step(status=302, headers={"Location": "http://169.254.169.254/"}), json_step(products()),
    )  # fmt: skip
    add_source("/mixed", retry={"max_attempts": 1})
    start = clock.now
    for _ in range(5):
        await engine.check_source("source")
        clock.advance(minutes=5)
    with engine.database.read() as session:
        summary = summarize(session, engine.registry.get("source").effective, start, clock.now)
    assert (summary.checks, summary.evaluable, summary.reachable) == (5, 4, 3)
    assert (summary.available, summary.available_invalid, summary.unavailable) == (2, 1, 1)
    assert summary.not_evaluable == 1
    assert summary.availability == 0.75
    assert summary.latency.count == 3
    assert len(summary.downtimes) == 1


async def test_exports_and_report(
    engine: VigieEngine, add_source: AddSource, server: DemoServer, clock: Any
) -> None:
    hostile = products()
    for item in hostile["products"]:
        item["=HYPERLINK(1)|<img>"] = 1
    server.add("/hostile", json_step(products()), json_step(hostile))
    checks = {"schema": {"incident_min_severity": "info"}}
    add_source("/hostile", name="Nom | <script>", checks=checks)
    start = clock.now
    for _ in range(3):
        await engine.check_source("source")
        clock.advance(minutes=5)
    source = engine.registry.get("source").effective
    gaps = engine.compare_with_baseline("source")[2]
    with engine.database.read() as session:
        repository = Repository(session)
        document = json.loads(export_json(session, "source", None))
        tables = {
            name: list(csv.DictReader(io.StringIO(export_csv(session, name, "source", None))))
            for name in ("checks", "metrics", "mutations", "incidents")
        }
        report = render_report(
            source,
            summarize(session, source, start, clock.now),
            aggregate(session, source, start, clock.now, "hour"),
            repository.active_baseline("source"),
            gaps,
            repository.incidents("source"),
        )
        later = json.loads(export_json(session, None, clock.now))
    assert len(document["checks"]) == len(tables["checks"]) == 3
    assert len(document["incidents"]) == len(tables["incidents"]) == 1
    started = datetime.fromisoformat(tables["checks"][0]["started_at"])
    assert started.utcoffset() == UTC.utcoffset(None)
    assert all(float(row["value"]) >= 0 for row in tables["metrics"])
    for table in tables.values():
        for row in table:
            assert not any(value.startswith(("=", "+", "@")) for value in row.values())
    assert later["checks"] == []
    assert "HYPERLINK" in report
    assert "<script>" not in report
    assert "<img>" not in report
