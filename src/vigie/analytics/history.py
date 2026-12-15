"""Indicators computed from the stored verifications.

Only actual observations are used. Periods without observation stay visible as such.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vigie.analytics.stats import latency_stats, series_summary
from vigie.errors import ConfigurationError
from vigie.models.config import SourceConfig
from vigie.models.enums import IncidentState, Outcome
from vigie.models.results import Downtime, MonitoringSummary, PeriodSummary
from vigie.storage.repository import Repository
from vigie.storage.tables import CheckRunRow, IncidentRow, MetricRow, SchemaChangeRow

Bucket = Literal["hour", "day", "week"]
MAX_BUCKETS = 1000

_SERIES = ("latency_ms", "record_count", "data_age_seconds")


@dataclass(slots=True)
class _Point:
    started_at: datetime
    outcome: Outcome
    recovered: bool
    metrics: dict[str, float] = field(default_factory=dict)


def _load(session: Session, source_id: str, start: datetime, end: datetime) -> list[_Point]:
    in_period = (
        CheckRunRow.source_id == source_id,
        CheckRunRow.started_at >= start,
        CheckRunRow.started_at < end,
    )
    points = {
        run_id: _Point(started_at, Outcome(outcome), recovered)
        for run_id, started_at, outcome, recovered in session.execute(
            select(
                CheckRunRow.id, CheckRunRow.started_at, CheckRunRow.outcome, CheckRunRow.recovered
            )
            .where(*in_period)
            .order_by(CheckRunRow.started_at, CheckRunRow.id)
        )
    }
    for run_id, name, value in session.execute(
        select(MetricRow.run_id, MetricRow.name, MetricRow.value)
        .join(CheckRunRow, CheckRunRow.id == MetricRow.run_id)
        .where(*in_period, MetricRow.name.in_(_SERIES))
    ):
        points[run_id].metrics[name] = value
    return list(points.values())


def _summarize(
    points: Sequence[_Point], source: SourceConfig, start: datetime, end: datetime
) -> PeriodSummary:
    outcomes = [point.outcome for point in points]
    evaluable = sum(outcome.evaluable for outcome in outcomes)
    reachable = sum(outcome.reachable for outcome in outcomes)

    def series(name: str) -> list[float]:
        return [point.metrics[name] for point in points if name in point.metrics]

    thresholds = source.checks.latency
    return PeriodSummary(
        start=start,
        end=end,
        checks=len(points),
        evaluable=evaluable,
        reachable=reachable,
        available=outcomes.count(Outcome.AVAILABLE),
        available_invalid=outcomes.count(Outcome.AVAILABLE_INVALID),
        unavailable=outcomes.count(Outcome.UNAVAILABLE),
        not_evaluable=len(points) - evaluable,
        recovered_after_retry=sum(point.recovered for point in points),
        availability=reachable / evaluable if evaluable else None,
        latency=latency_stats(series("latency_ms"), thresholds.warning_ms, thresholds.critical_ms),
        volume=series_summary(series("record_count")),
        data_age_seconds=series_summary(series("data_age_seconds")),
    )


def find_downtimes(points: Sequence[tuple[datetime, Outcome]]) -> list[Downtime]:
    """Group consecutive failures. Verifications that conclude nothing are ignored.

    The observed duration goes from the first to the last failure. The maximum one goes from
    the last success before the episode to the first success after it.
    """
    episodes: list[Downtime] = []
    last_success: datetime | None = None
    current: list[datetime] = []
    before: datetime | None = None

    def close(recovered_at: datetime | None) -> None:
        maximum = (
            (recovered_at - before).total_seconds()
            if recovered_at is not None and before is not None
            else None
        )
        episodes.append(
            Downtime(
                started_at=current[0],
                last_failure_at=current[-1],
                recovered_at=recovered_at,
                failed_checks=len(current),
                observed_seconds=(current[-1] - current[0]).total_seconds(),
                maximum_seconds=maximum,
            )
        )

    for moment, outcome in points:
        if outcome is Outcome.UNAVAILABLE:
            if not current:
                before = last_success
            current.append(moment)
        elif outcome.reachable:
            if current:
                close(moment)
                current = []
            last_success = moment
    if current:
        close(None)
    return episodes


def summarize(
    session: Session, source: SourceConfig, start: datetime, end: datetime
) -> MonitoringSummary:
    """Indicators of a source over ``[start, end[``."""
    points = _load(session, source.id, start, end)
    repository = Repository(session)

    def count(*conditions: object) -> int:
        return session.scalar(select(func.count()).where(*conditions)) or 0  # type: ignore[arg-type]

    return MonitoringSummary(
        **dict(_summarize(points, source, start, end)),
        source_id=source.id,
        source_name=source.name,
        mutations=count(
            SchemaChangeRow.source_id == source.id,
            SchemaChangeRow.reference == "previous",
            SchemaChangeRow.detected_at >= start,
            SchemaChangeRow.detected_at < end,
        ),
        active_baseline_mutations=count(
            SchemaChangeRow.source_id == source.id, SchemaChangeRow.active
        ),
        incidents_opened=count(
            IncidentRow.source_id == source.id,
            IncidentRow.first_detected_at >= start,
            IncidentRow.first_detected_at < end,
        ),
        incidents_active=count(
            IncidentRow.source_id == source.id,
            IncidentRow.state != IncidentState.RESOLVED.value,
        ),
        downtimes=find_downtimes([(point.started_at, point.outcome) for point in points]),
        gaps=repository.gaps(source.id, start, end),
    )


def bucket_start(moment: datetime, bucket: Bucket) -> datetime:
    """Beginning of the UTC hour, day or ISO week containing ``moment``."""
    moment = moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    if bucket == "hour":
        return moment
    moment = moment.replace(hour=0)
    return moment - timedelta(days=moment.weekday()) if bucket == "week" else moment


def aggregate(
    session: Session, source: SourceConfig, start: datetime, end: datetime, bucket: Bucket
) -> list[PeriodSummary]:
    """One entry per period, including those without any observation (``checks == 0``)."""
    step = {"hour": timedelta(hours=1), "day": timedelta(days=1), "week": timedelta(weeks=1)}[
        bucket
    ]
    first = bucket_start(start, bucket)
    if (end - first) / step > MAX_BUCKETS:
        raise ConfigurationError(
            f"La période demandée dépasse {MAX_BUCKETS} intervalles. Choisissez un pas plus large."
        )
    points = _load(session, source.id, start, end)
    grouped: dict[datetime, list[_Point]] = {}
    for point in points:
        grouped.setdefault(bucket_start(point.started_at, bucket), []).append(point)
    periods = []
    moment = first
    while moment < end:
        periods.append(_summarize(grouped.get(moment, []), source, moment, moment + step))
        moment += step
    return periods
