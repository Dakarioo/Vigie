"""Filtered and paginated reading of the history, for interfaces that display long lists."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from vigie.errors import NotFoundError
from vigie.models.enums import (
    IncidentCategory,
    IncidentState,
    MutationKind,
    Outcome,
    Severity,
)
from vigie.models.results import CheckResult, Incident, SchemaMutation
from vigie.storage.repository import to_incident, to_mutation, to_result
from vigie.storage.tables import CheckRunRow, IncidentRow, SchemaChangeRow, SourceRow

MAX_PAGE = 200


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    total: int


@dataclass(frozen=True, slots=True)
class Window:
    """Position in a list. The size of a page is bounded whatever the caller asks for."""

    limit: int = 50
    offset: int = 0
    everything: bool = False  # for the exports

    def apply[S: Select[Any]](self, query: S) -> S:
        if self.everything:
            return query
        return query.limit(max(1, min(self.limit, MAX_PAGE))).offset(max(0, self.offset))


@dataclass(frozen=True, slots=True)
class IncidentFilter:
    source_id: str | None = None
    states: Sequence[IncidentState] = ()
    categories: Sequence[IncidentCategory] = ()
    severities: Sequence[Severity] = ()
    since: datetime | None = None
    text: str = ""


IncidentSort = Literal["last_observed", "first_detected", "severity", "occurrences", "source"]


@dataclass(frozen=True, slots=True)
class MutationFilter:
    source_id: str | None = None
    reference: Literal["previous", "baseline"] | None = None
    active_only: bool = False
    severities: Sequence[Severity] = ()
    kinds: Sequence[MutationKind] = ()
    since: datetime | None = None
    text: str = ""


@dataclass(slots=True)
class IncidentTotals:
    by_state: dict[str, int] = field(default_factory=dict)
    by_category: dict[str, int] = field(default_factory=dict)
    by_severity: dict[str, int] = field(default_factory=dict)


def pairs[K, V](rows: Iterable[Any]) -> dict[K, V]:
    """A result has ``keys()``, which would mislead ``dict(result)``."""
    return {key: value for key, value in rows}  # noqa: C416


def _total(session: Session, query: Select[Any]) -> int:
    return session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0


def _like(text: str) -> str:
    escaped = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _severity_rank(column: Any) -> Any:
    return case({severity.value: severity.rank for severity in Severity}, value=column, else_=-1)


def find_checks(
    session: Session,
    window: Window,
    *,
    source_id: str | None = None,
    outcomes: Sequence[Outcome] = (),
    since: datetime | None = None,
) -> Page[CheckResult]:
    """Most recent verifications first."""
    conditions: list[Any] = []
    if source_id:
        conditions.append(CheckRunRow.source_id == source_id)
    if outcomes:
        conditions.append(CheckRunRow.outcome.in_([outcome.value for outcome in outcomes]))
    if since:
        conditions.append(CheckRunRow.started_at >= since)
    total = session.scalar(select(func.count(CheckRunRow.id)).where(*conditions)) or 0
    query = (
        select(CheckRunRow, SourceRow.name)
        .join(SourceRow)
        .where(*conditions)
        .options(selectinload(CheckRunRow.metrics), selectinload(CheckRunRow.schema_version))
        .order_by(CheckRunRow.started_at.desc(), CheckRunRow.id.desc())
    )
    rows = session.execute(window.apply(query))
    return Page([to_result(row, name) for row, name in rows], total)


def get_check(session: Session, run_id: str) -> tuple[CheckResult, list[SchemaMutation]]:
    """A verification with the mutations it revealed."""
    row = session.get(CheckRunRow, run_id)
    if row is None:
        raise NotFoundError("Cette vérification n'existe pas ou a été supprimée.")
    name = session.scalar(select(SourceRow.name).where(SourceRow.id == row.source_id)) or ""
    mutations = session.scalars(
        select(SchemaChangeRow)
        .filter_by(run_id=run_id, reference="previous")
        .order_by(SchemaChangeRow.id)
    )
    return to_result(row, name), [to_mutation(item) for item in mutations]


def latest_evaluable(session: Session) -> dict[str, CheckResult]:
    """Last verification of each source that said something about it."""
    evaluable = [outcome.value for outcome in Outcome if outcome.evaluable]
    latest = (
        select(CheckRunRow.id)
        .where(CheckRunRow.source_id == SourceRow.id, CheckRunRow.outcome.in_(evaluable))
        .order_by(CheckRunRow.started_at.desc(), CheckRunRow.id.desc())
        .limit(1)
        .correlate(SourceRow)
        .scalar_subquery()
    )
    query = (
        select(CheckRunRow, SourceRow.name)
        .join(SourceRow)
        .where(CheckRunRow.id.in_(select(latest).select_from(SourceRow)))
        .options(selectinload(CheckRunRow.metrics), selectinload(CheckRunRow.schema_version))
    )
    return {row.source_id: to_result(row, name) for row, name in session.execute(query)}


def _incident_query(criteria: IncidentFilter) -> Select[Any]:
    query = select(IncidentRow).join(SourceRow, SourceRow.id == IncidentRow.source_id)
    if criteria.source_id:
        query = query.where(IncidentRow.source_id == criteria.source_id)
    if criteria.states:
        query = query.where(IncidentRow.state.in_([item.value for item in criteria.states]))
    if criteria.categories:
        query = query.where(IncidentRow.category.in_([item.value for item in criteria.categories]))
    if criteria.severities:
        query = query.where(IncidentRow.severity.in_([item.value for item in criteria.severities]))
    if criteria.since:
        query = query.where(IncidentRow.last_observed_at >= criteria.since)
    if criteria.text.strip():
        pattern = _like(criteria.text)
        query = query.where(
            or_(
                IncidentRow.title.ilike(pattern, escape="\\"),
                IncidentRow.identity.ilike(pattern, escape="\\"),
                SourceRow.name.ilike(pattern, escape="\\"),
            )
        )
    return query


def find_incidents(
    session: Session,
    window: Window,
    criteria: IncidentFilter,
    sort: IncidentSort = "last_observed",
    *,
    descending: bool = True,
) -> Page[Incident]:
    column = {
        "last_observed": IncidentRow.last_observed_at,
        "first_detected": IncidentRow.first_detected_at,
        "severity": _severity_rank(IncidentRow.severity),
        "occurrences": IncidentRow.occurrences,
        "source": SourceRow.name,
    }[sort]
    query = _incident_query(criteria)
    total = _total(session, query)
    ordered = query.options(selectinload(IncidentRow.events)).order_by(
        column.desc() if descending else column.asc(), IncidentRow.id.desc()
    )
    return Page([to_incident(row) for row in session.scalars(window.apply(ordered))], total)


def count_incidents(session: Session, criteria: IncidentFilter) -> IncidentTotals:
    """Number of incidents per state, category and severity."""
    selected = _incident_query(criteria).subquery()

    def grouped(name: str) -> dict[str, int]:
        column = selected.c[name]
        return pairs(session.execute(select(column, func.count()).group_by(column)))

    return IncidentTotals(grouped("state"), grouped("category"), grouped("severity"))


def active_incident_counts(session: Session) -> dict[str, int]:
    """Number of unresolved incidents per source."""
    return pairs(
        session.execute(
            select(IncidentRow.source_id, func.count())
            .where(IncidentRow.state != IncidentState.RESOLVED.value)
            .group_by(IncidentRow.source_id)
        )
    )


def find_mutations(
    session: Session, window: Window, criteria: MutationFilter
) -> Page[SchemaMutation]:
    """Most recent mutations first."""
    query = select(SchemaChangeRow)
    if criteria.source_id:
        query = query.where(SchemaChangeRow.source_id == criteria.source_id)
    if criteria.reference:
        query = query.where(SchemaChangeRow.reference == criteria.reference)
    if criteria.active_only:
        query = query.where(SchemaChangeRow.active)
    if criteria.severities:
        query = query.where(
            SchemaChangeRow.severity.in_([item.value for item in criteria.severities])
        )
    if criteria.kinds:
        query = query.where(SchemaChangeRow.kind.in_([item.value for item in criteria.kinds]))
    if criteria.since:
        query = query.where(SchemaChangeRow.last_seen_at >= criteria.since)
    if criteria.text.strip():
        query = query.where(SchemaChangeRow.field.ilike(_like(criteria.text), escape="\\"))
    total = _total(session, query)
    ordered = query.order_by(SchemaChangeRow.detected_at.desc(), SchemaChangeRow.id.desc())
    return Page([to_mutation(row) for row in session.scalars(window.apply(ordered))], total)


def get_mutation(session: Session, mutation_id: int) -> SchemaMutation:
    row = session.get(SchemaChangeRow, mutation_id)
    if row is None:
        raise NotFoundError(f"La mutation {mutation_id} n'existe pas.")
    return to_mutation(row)
