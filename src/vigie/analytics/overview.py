"""Current state of the sources. An unknown state is never presented as a good one."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vigie.analytics.stats import percentile
from vigie.analytics.timeline import LATE_AFTER_INTERVALS
from vigie.models.config import DEFAULT_INTERVAL_SECONDS
from vigie.models.enums import CheckStatus, IncidentState, Outcome
from vigie.models.results import CheckResult, ResultModel
from vigie.sources.registry import RegisteredSource
from vigie.storage.queries import active_incident_counts, latest_evaluable, pairs
from vigie.storage.tables import IncidentRow, SchemaChangeRow


class SourceStatus(StrEnum):
    AVAILABLE = "available"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    NOT_EVALUATED = "not_evaluated"
    DISABLED = "disabled"


class SourceState(ResultModel):
    """Last known state of a source, with its date: it may be old."""

    source_id: str
    status: SourceStatus
    stale: bool
    active_incidents: int
    last_check: CheckResult | None = None


class Overview(ResultModel):
    generated_at: datetime
    configured: int
    enabled: int
    available: int
    degraded: int
    unavailable: int
    not_evaluated: int
    incidents_open: int
    incidents_acknowledged: int
    recent_mutations: int
    median_latency_ms: float | None
    measured_sources: int
    last_check_at: datetime | None


def source_status(
    source: RegisteredSource, run: CheckResult | None, incidents: int
) -> SourceStatus:
    if not source.config.enabled:
        return SourceStatus.DISABLED
    if run is None:
        return SourceStatus.NOT_EVALUATED
    if run.outcome is Outcome.UNAVAILABLE:
        return SourceStatus.UNAVAILABLE
    anomaly = any(
        verdict.status in (CheckStatus.WARNING, CheckStatus.FAILED) for verdict in run.checks
    )
    if run.outcome is Outcome.AVAILABLE_INVALID or anomaly or incidents:
        return SourceStatus.DEGRADED
    return SourceStatus.AVAILABLE


def source_states(
    session: Session, sources: list[RegisteredSource], now: datetime
) -> dict[str, SourceState]:
    runs, incidents = latest_evaluable(session), active_incident_counts(session)
    states = {}
    for source in sources:
        identifier = source.config.id
        run = runs.get(identifier)
        interval = source.effective.interval_seconds or DEFAULT_INTERVAL_SECONDS
        age = (now - run.started_at).total_seconds() if run else 0
        count = incidents.get(identifier, 0)
        states[identifier] = SourceState(
            source_id=identifier,
            status=source_status(source, run, count),
            stale=run is not None and age > interval * LATE_AFTER_INTERVALS,
            active_incidents=count,
            last_check=run,
        )
    return states


def build_overview(
    session: Session, states: dict[str, SourceState], now: datetime, since: datetime
) -> Overview:
    """Counters of the enabled sources. ``since`` only applies to the recent mutations."""
    enabled = [state for state in states.values() if state.status is not SourceStatus.DISABLED]

    def count(status: SourceStatus) -> int:
        return sum(state.status is status for state in enabled)

    checks = [state.last_check for state in enabled if state.last_check]
    latencies = [check.latency_ms for check in checks if check.latency_ms is not None]
    incidents = pairs(
        session.execute(select(IncidentRow.state, func.count()).group_by(IncidentRow.state))
    )
    return Overview(
        generated_at=now,
        configured=len(states),
        enabled=len(enabled),
        available=count(SourceStatus.AVAILABLE),
        degraded=count(SourceStatus.DEGRADED),
        unavailable=count(SourceStatus.UNAVAILABLE),
        not_evaluated=count(SourceStatus.NOT_EVALUATED),
        incidents_open=incidents.get(IncidentState.OPEN, 0),
        incidents_acknowledged=incidents.get(IncidentState.ACKNOWLEDGED, 0),
        recent_mutations=session.scalar(
            select(func.count()).where(
                SchemaChangeRow.reference == "previous", SchemaChangeRow.detected_at >= since
            )
        )
        or 0,
        median_latency_ms=percentile(latencies, 50) if latencies else None,
        measured_sources=len(latencies),
        last_check_at=max((check.finished_at for check in checks), default=None),
    )
