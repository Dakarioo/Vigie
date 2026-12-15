"""Relational model. Dates are stored in UTC, variable structures as JSON documents."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite has no time zones: convert to UTC on write, restore it on read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not accepted")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy declarative attribute
        datetime: UTCDateTime,
        dict[str, Any]: JSON,
        list[Any]: JSON,
    }


def _source_key(**options: Any) -> Any:
    return mapped_column(String(63), ForeignKey("sources.id", ondelete="CASCADE"), **options)


class ProtocolRow(Base):
    __tablename__ = "protocols"

    id: Mapped[str] = mapped_column(String(63), primary_key=True)
    config: Mapped[dict[str, Any]]
    builtin: Mapped[bool]
    updated_at: Mapped[datetime]


class SourceRow(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(63), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    enabled: Mapped[bool]
    protocol_id: Mapped[str | None] = mapped_column(ForeignKey("protocols.id"))
    config: Mapped[dict[str, Any]]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class SourceStateRow(Base):
    """Working memory of the engine for one source. Survives restarts."""

    __tablename__ = "source_states"

    source_id: Mapped[str] = _source_key(primary_key=True)
    collection_key: Mapped[str | None] = mapped_column(String(64))
    etag: Mapped[str | None] = mapped_column(Text)
    last_modified: Mapped[str | None] = mapped_column(Text)
    observation: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    schema_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("schema_versions.id", ondelete="SET NULL")
    )
    content_changed_at: Mapped[datetime | None]
    volume_window: Mapped[list[Any]] = mapped_column(JSON, default=list)
    last_run_at: Mapped[datetime | None]
    not_before: Mapped[datetime | None]
    lease_owner: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None]


class CheckRunRow(Base):
    __tablename__ = "check_runs"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('available','available_invalid','unavailable','not_performed','unknown')",
            name="outcome",
        ),
        CheckConstraint("trigger IN ('manual','scheduled')", name="trigger"),
        Index(None, "source_id", "started_at"),
        Index(None, "started_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    source_id: Mapped[str] = _source_key()
    trigger: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime]
    outcome: Mapped[str] = mapped_column(String(24))
    error: Mapped[str | None] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text, default="")
    http_status: Mapped[int | None]
    not_modified: Mapped[bool] = mapped_column(default=False)
    final_url: Mapped[str | None] = mapped_column(Text)
    recovered: Mapped[bool] = mapped_column(default=False)
    attempts: Mapped[list[Any]]
    content_state: Mapped[str | None] = mapped_column(String(24))
    schema_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("schema_versions.id", ondelete="SET NULL")
    )
    checks: Mapped[list[Any]]
    metrics: Mapped[list[MetricRow]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    schema_version: Mapped[SchemaVersionRow | None] = relationship()


class MetricRow(Base):
    __tablename__ = "metrics"
    __table_args__ = (Index(None, "name"),)

    run_id: Mapped[str] = mapped_column(
        ForeignKey("check_runs.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[float]
    unit: Mapped[str] = mapped_column(String(16))


class SchemaVersionRow(Base):
    __tablename__ = "schema_versions"
    __table_args__ = (UniqueConstraint("source_id", "fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = _source_key()
    fingerprint: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    observations: Mapped[int]
    snapshot: Mapped[dict[str, Any]]


class SchemaBaselineRow(Base):
    __tablename__ = "schema_baselines"
    __table_args__ = (
        CheckConstraint("origin IN ('initial','approved')", name="origin"),
        # A source has at most one active reference.
        Index(
            "uq_schema_baselines_active",
            "source_id",
            unique=True,
            sqlite_where=text("superseded_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = _source_key(index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    origin: Mapped[str] = mapped_column(String(16))
    approved_at: Mapped[datetime]
    superseded_at: Mapped[datetime | None]
    note: Mapped[str] = mapped_column(Text, default="")
    snapshot: Mapped[dict[str, Any]]


class SchemaChangeRow(Base):
    """Mutations against the previous observation (events) or the reference (active gaps)."""

    __tablename__ = "schema_changes"
    __table_args__ = (
        CheckConstraint("reference IN ('baseline','previous')", name="reference"),
        Index(None, "source_id", "detected_at"),
        Index(
            "uq_schema_changes_active",
            "source_id",
            "identity",
            unique=True,
            sqlite_where=text("active = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = _source_key()
    run_id: Mapped[str | None] = mapped_column(ForeignKey("check_runs.id", ondelete="SET NULL"))
    reference: Mapped[str] = mapped_column(String(16))
    identity: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(32))
    field: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(16))
    detected_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    # True only for a gap with the current reference that is still observed.
    active: Mapped[bool]
    payload: Mapped[dict[str, Any]]


class IncidentRow(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint("state IN ('open','acknowledged','resolved')", name="state"),
        CheckConstraint("occurrences >= 1", name="occurrences"),
        Index(None, "source_id", "state"),
        # Deduplication guaranteed by the database itself.
        Index(
            "uq_incidents_active",
            "source_id",
            "rule",
            "identity",
            unique=True,
            sqlite_where=text("state != 'resolved'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = _source_key()
    rule: Mapped[str] = mapped_column(String(64))
    identity: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16))
    first_detected_at: Mapped[datetime]
    last_observed_at: Mapped[datetime]
    occurrences: Mapped[int]
    acknowledged_at: Mapped[datetime | None]
    resolved_at: Mapped[datetime | None]
    evidence: Mapped[dict[str, Any]]
    events: Mapped[list[IncidentEventRow]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="IncidentEventRow.id"
    )


class IncidentEventRow(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(24))
    occurred_at: Mapped[datetime]
    from_state: Mapped[str | None] = mapped_column(String(16))
    to_state: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text, default="")


class RuleStateRow(Base):
    """Consecutive failures and successes of a rule for a given defect."""

    __tablename__ = "rule_states"

    source_id: Mapped[str] = _source_key(primary_key=True)
    rule: Mapped[str] = mapped_column(String(64), primary_key=True)
    identity: Mapped[str] = mapped_column(Text, primary_key=True)
    failures: Mapped[int]
    successes: Mapped[int]
    first_failure_at: Mapped[datetime]


class MonitoringGapRow(Base):
    __tablename__ = "monitoring_gaps"
    __table_args__ = (Index(None, "source_id", "started_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = _source_key()
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime]
    missed_checks: Mapped[int]


class MonitorSessionRow(Base):
    """One period of continuous monitoring. At most one is active per database."""

    __tablename__ = "monitor_sessions"
    __table_args__ = (
        CheckConstraint("kind IN ('cli','app','library')", name="kind"),
        Index(
            "uq_monitor_sessions_active",
            "active",
            unique=True,
            sqlite_where=text("active = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool]
    started_at: Mapped[datetime] = mapped_column(index=True)
    heartbeat_at: Mapped[datetime]
    stopped_at: Mapped[datetime | None]
    stop_reason: Mapped[str | None] = mapped_column(String(16))
