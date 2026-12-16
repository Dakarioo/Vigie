"""Logbook: what the engine and its user did, rebuilt from the recorded facts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from vigie.models.enums import (
    BaselineOrigin,
    ErrorKind,
    IncidentEventKind,
    Outcome,
    Severity,
    Trigger,
)
from vigie.models.results import ResultModel
from vigie.reporting.labels import ERRORS, OUTCOMES, SEVERITIES
from vigie.scheduling.lease import KINDS, MonitorKind, StopReason
from vigie.storage.tables import (
    CheckRunRow,
    IncidentEventRow,
    IncidentRow,
    MonitorSessionRow,
    SchemaBaselineRow,
    SchemaChangeRow,
    SourceRow,
)


class JournalKind(StrEnum):
    CHECK = "check"
    MUTATION = "mutation"
    INCIDENT = "incident"
    BASELINE = "baseline"
    MONITORING = "monitoring"


class JournalLevel(StrEnum):
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    INFO = "info"
    NEUTRAL = "neutral"


class JournalEntry(ResultModel):
    id: str
    at: datetime
    kind: JournalKind
    level: JournalLevel
    title: str
    detail: str = ""
    source_id: str | None = None
    source_name: str | None = None
    run_id: str | None = None
    incident_id: int | None = None


class JournalPage(ResultModel):
    entries: list[JournalEntry]
    next_before: datetime | None


_EVENTS = {
    IncidentEventKind.OPENED: ("Incident ouvert", JournalLevel.ERROR),
    IncidentEventKind.SEVERITY_CHANGED: ("Gravité modifiée", JournalLevel.WARNING),
    IncidentEventKind.ACKNOWLEDGED: ("Incident acquitté", JournalLevel.INFO),
    IncidentEventKind.REOPENED: ("Incident aggravé", JournalLevel.ERROR),
    IncidentEventKind.RESOLVED: ("Incident résolu", JournalLevel.SUCCESS),
}
_OUTCOME_LEVELS = {
    Outcome.AVAILABLE: JournalLevel.SUCCESS,
    Outcome.AVAILABLE_INVALID: JournalLevel.WARNING,
    Outcome.UNAVAILABLE: JournalLevel.ERROR,
    Outcome.NOT_PERFORMED: JournalLevel.NEUTRAL,
    Outcome.UNKNOWN: JournalLevel.NEUTRAL,
}

Reader = Callable[[Session, datetime | None, str | None, int], list[JournalEntry]]


def read_journal(
    session: Session,
    *,
    before: datetime | None = None,
    source_id: str | None = None,
    kinds: set[JournalKind] | None = None,
    limit: int = 30,
) -> JournalPage:
    """Most recent entries first. Entries of the same instant are never split between pages."""
    wanted = kinds or set(JournalKind)
    readers = [reader for kind, reader in _READERS.items() if kind in wanted]
    entries = [entry for reader in readers for entry in reader(session, before, source_id, limit)]
    entries.sort(key=lambda entry: (entry.at, _ORDER[entry.kind], entry.id), reverse=True)
    if len(entries) < limit:
        return JournalPage(entries=entries, next_before=None)
    last = entries[limit - 1].at
    older = any(reader(session, last, source_id, 1) for reader in readers)
    return JournalPage(
        entries=[entry for entry in entries if entry.at >= last],
        next_before=last if older else None,
    )


def _bounded(query: Any, column: Any, before: datetime | None, limit: int) -> Any:
    """Most recent rows, at least « limit » of them: those of the last instant are all kept."""
    if before is not None:
        query = query.where(column < before)
    oldest = (
        query.with_only_columns(column, maintain_column_froms=True)
        .order_by(column.desc())
        .offset(limit - 1)
        .limit(1)
        .correlate(None)
        .scalar_subquery()
    )
    # Fewer rows than the limit: no bound. Written as one comparison to keep the use of the index.
    bound = func.coalesce(oldest, literal(datetime(1, 1, 1, tzinfo=UTC), column.type))
    return query.where(column >= bound).order_by(column.desc())


def _checks(
    session: Session, before: datetime | None, source_id: str | None, limit: int
) -> list[JournalEntry]:
    query = select(CheckRunRow, SourceRow.name).join(SourceRow)
    if source_id:
        query = query.where(CheckRunRow.source_id == source_id)
    entries = []
    for row, name in session.execute(_bounded(query, CheckRunRow.started_at, before, limit)):
        outcome = Outcome(row.outcome)
        details = [OUTCOMES[outcome]]
        if row.error:
            details.append(ERRORS[ErrorKind(row.error)])
        if row.http_status:
            details.append(f"HTTP {row.http_status}")
        manual = row.trigger == Trigger.MANUAL
        entries.append(
            JournalEntry(
                id=f"check-{row.id}",
                at=row.started_at,
                kind=JournalKind.CHECK,
                level=_OUTCOME_LEVELS[outcome],
                title="Vérification manuelle" if manual else "Vérification planifiée",
                detail=" · ".join(details),
                source_id=row.source_id,
                source_name=name,
                run_id=row.id,
            )
        )
    return entries


def _mutations(
    session: Session, before: datetime | None, source_id: str | None, limit: int
) -> list[JournalEntry]:
    """One entry per verification that revealed changes, not one per field."""
    moment = func.max(SchemaChangeRow.detected_at)
    query = (
        select(
            SchemaChangeRow.run_id,
            SchemaChangeRow.source_id,
            SourceRow.name,
            moment,
            func.count(),
            func.min(SchemaChangeRow.field),
            func.group_concat(SchemaChangeRow.severity.distinct()),
            func.min(SchemaChangeRow.id),
        )
        .join(SourceRow, SourceRow.id == SchemaChangeRow.source_id)
        .where(SchemaChangeRow.reference == "previous")
        .group_by(SchemaChangeRow.source_id, SchemaChangeRow.detected_at)
    )
    if source_id:
        query = query.where(SchemaChangeRow.source_id == source_id)
    entries = []
    for run_id, source, name, at, count, field, severities, first in session.execute(
        _bounded(query, SchemaChangeRow.detected_at, before, limit)
    ):
        worst = max((Severity(value) for value in severities.split(",")), key=lambda s: s.rank)
        changes = field if count == 1 else f"{count} écarts"
        entries.append(
            JournalEntry(
                id=f"mutation-{first}",
                at=at,
                kind=JournalKind.MUTATION,
                level=JournalLevel.WARNING
                if worst.rank >= Severity.MEDIUM.rank
                else JournalLevel.INFO,
                title="Mutation de structure",
                detail=f"{changes} · Gravité {SEVERITIES[worst].lower()}",
                source_id=source,
                source_name=name,
                run_id=run_id,
            )
        )
    return entries


def _incidents(
    session: Session, before: datetime | None, source_id: str | None, limit: int
) -> list[JournalEntry]:
    query = (
        select(IncidentEventRow, IncidentRow, SourceRow.name)
        .join(IncidentRow, IncidentRow.id == IncidentEventRow.incident_id)
        .join(SourceRow, SourceRow.id == IncidentRow.source_id)
    )
    if source_id:
        query = query.where(IncidentRow.source_id == source_id)
    entries = []
    for event, incident, name in session.execute(
        _bounded(query, IncidentEventRow.occurred_at, before, limit)
    ):
        title, level = _EVENTS[IncidentEventKind(event.kind)]
        entries.append(
            JournalEntry(
                id=f"incident-{event.id}",
                at=event.occurred_at,
                kind=JournalKind.INCIDENT,
                level=level,
                title=title,
                detail=incident.title,
                source_id=incident.source_id,
                source_name=name,
                incident_id=incident.id,
            )
        )
    return entries


def _baselines(
    session: Session, before: datetime | None, source_id: str | None, limit: int
) -> list[JournalEntry]:
    query = select(SchemaBaselineRow, SourceRow.name).join(SourceRow)
    if source_id:
        query = query.where(SchemaBaselineRow.source_id == source_id)
    return [
        JournalEntry(
            id=f"baseline-{row.id}",
            at=row.approved_at,
            kind=JournalKind.BASELINE,
            level=JournalLevel.INFO,
            title="Référence approuvée"
            if row.origin == BaselineOrigin.APPROVED
            else "Référence initiale",
            detail=row.note or "Première structure observée"
            if row.origin == BaselineOrigin.INITIAL
            else row.note,
            source_id=row.source_id,
            source_name=name,
        )
        for row, name in session.execute(
            _bounded(query, SchemaBaselineRow.approved_at, before, limit)
        )
    ]


def _monitoring(
    session: Session, before: datetime | None, source_id: str | None, limit: int
) -> list[JournalEntry]:
    if source_id:
        return []
    entries = []
    starts = _bounded(select(MonitorSessionRow), MonitorSessionRow.started_at, before, limit)
    for row in session.scalars(starts):
        entries.append(
            JournalEntry(
                id=f"monitor-start-{row.id}",
                at=row.started_at,
                kind=JournalKind.MONITORING,
                level=JournalLevel.SUCCESS,
                title="Surveillance démarrée",
                detail=f"Par {KINDS[MonitorKind(row.kind)]}",
            )
        )
    stops = select(MonitorSessionRow).where(MonitorSessionRow.stopped_at.is_not(None))
    for row in session.scalars(_bounded(stops, MonitorSessionRow.stopped_at, before, limit)):
        lost = row.stop_reason == StopReason.LOST
        entries.append(
            JournalEntry(
                id=f"monitor-stop-{row.id}",
                at=row.stopped_at,
                kind=JournalKind.MONITORING,
                level=JournalLevel.NEUTRAL,
                title="Surveillance interrompue" if lost else "Surveillance arrêtée",
                detail="Fin inattendue du processus" if lost else "À la demande de l'utilisateur",
            )
        )
    return entries


_READERS: dict[JournalKind, Reader] = {
    JournalKind.CHECK: _checks,
    JournalKind.MUTATION: _mutations,
    JournalKind.INCIDENT: _incidents,
    JournalKind.BASELINE: _baselines,
    JournalKind.MONITORING: _monitoring,
}
# Within the same instant, the consequence is displayed above its cause.
_ORDER = {
    JournalKind.CHECK: 0,
    JournalKind.BASELINE: 1,
    JournalKind.MUTATION: 2,
    JournalKind.INCIDENT: 3,
    JournalKind.MONITORING: 4,
}
