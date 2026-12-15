"""Series and segmented histories ready to be drawn, without any interpolation.

A verification is considered missing with the rule used by the engine: more than one and a
half interval since the previous one. Such a period is *unobserved*, which is neither an
availability nor an outage. A slot that simply falls between two planned verifications is
*idle*: nothing was expected from it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from itertools import pairwise

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from vigie.analytics.stats import percentile
from vigie.errors import ConfigurationError
from vigie.models.config import DEFAULT_INTERVAL_SECONDS, SourceConfig
from vigie.models.enums import Outcome
from vigie.models.results import ResultModel
from vigie.storage.queries import pairs
from vigie.storage.tables import CheckRunRow, MetricRow

LATE_AFTER_INTERVALS = 1.5
MAX_SLOTS = 200
MAX_POINTS = 400

_SERIES = ("latency_ms", "record_count", "data_age_seconds")
_EVALUABLE = [outcome.value for outcome in Outcome if outcome.evaluable]


class SlotState(StrEnum):
    AVAILABLE = "available"
    AVAILABLE_INVALID = "available_invalid"
    UNAVAILABLE = "unavailable"
    UNOBSERVED = "unobserved"
    IDLE = "idle"


class TimelineSlot(ResultModel):
    start: datetime
    end: datetime
    state: SlotState
    evaluable: int = 0
    failures: int = 0
    invalid: int = 0
    not_evaluable: int = 0


class SourceTimeline(ResultModel):
    source_id: str
    evaluable: int
    reachable: int
    availability: float | None
    slots: list[TimelineSlot]


class UnobservedPeriod(ResultModel):
    start: datetime
    end: datetime


class SeriesPoint(ResultModel):
    """One verification, or the summary of several when the period holds too many of them."""

    at: datetime
    outcome: Outcome
    checks: int = 1
    failures: int = 0
    run_id: str | None = None
    latency_ms: float | None = None
    latency_min_ms: float | None = None
    latency_max_ms: float | None = None
    record_count: float | None = None
    data_age_seconds: float | None = None


class SignalSeries(ResultModel):
    points: list[SeriesPoint]
    unobserved: list[UnobservedPeriod]
    bucket_seconds: float | None = None


@dataclass(slots=True)
class _Slot:
    counts: dict[Outcome, int] = field(default_factory=dict)
    first: datetime | None = None
    last: datetime | None = None


def slot_grid(now: datetime, period: timedelta, count: int) -> tuple[datetime, timedelta]:
    """Start of the first slot and slot width. Boundaries do not move between two calls."""
    if not 1 <= count <= MAX_SLOTS:
        raise ConfigurationError(f"Le nombre de créneaux doit être compris entre 1 et {MAX_SLOTS}.")
    width = period / count
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    last = epoch + (int((now - epoch) / width) + 1) * width
    return last - count * width, width


def _interval(source: SourceConfig) -> timedelta:
    return timedelta(seconds=source.interval_seconds or DEFAULT_INTERVAL_SECONDS)


def build_timelines(
    session: Session,
    sources: Sequence[SourceConfig],
    now: datetime,
    period: timedelta,
    count: int,
) -> dict[str, SourceTimeline]:
    """Segmented history of several sources, computed with a single aggregated query."""
    start, width = slot_grid(now, period, count)
    origin = start.astimezone(UTC).replace(tzinfo=None).isoformat(sep=" ", timespec="microseconds")
    position = cast(
        (func.julianday(CheckRunRow.started_at) - func.julianday(origin))
        * (86400 / width.total_seconds()),
        Integer,
    ).label("position")
    identifiers = [source.id for source in sources]
    grouped: dict[str, dict[int, _Slot]] = defaultdict(dict)
    rows = session.execute(
        select(
            CheckRunRow.source_id,
            position,
            CheckRunRow.outcome,
            func.count(),
            func.min(CheckRunRow.started_at),
            func.max(CheckRunRow.started_at),
        )
        .where(CheckRunRow.source_id.in_(identifiers), CheckRunRow.started_at >= start)
        .group_by(CheckRunRow.source_id, position, CheckRunRow.outcome)
    )
    for source_id, index, outcome, total, first, last in rows:
        slot = grouped[source_id].setdefault(max(0, min(index, count - 1)), _Slot())
        slot.counts[Outcome(outcome)] = total
        if Outcome(outcome).evaluable:
            slot.first = min(filter(None, (slot.first, first)))
            slot.last = max(filter(None, (slot.last, last)))
    previous = pairs(
        session.execute(
            select(CheckRunRow.source_id, func.max(CheckRunRow.started_at))
            .where(
                CheckRunRow.source_id.in_(identifiers),
                CheckRunRow.started_at < start,
                CheckRunRow.outcome.in_(_EVALUABLE),
            )
            .group_by(CheckRunRow.source_id)
        )
    )
    return {
        source.id: _timeline(
            source, grouped.get(source.id, {}), previous.get(source.id), now, start, width, count
        )
        for source in sources
    }


def _timeline(
    source: SourceConfig,
    found: dict[int, _Slot],
    before: datetime | None,
    now: datetime,
    start: datetime,
    width: timedelta,
    count: int,
) -> SourceTimeline:
    late = _interval(source) * LATE_AFTER_INTERVALS
    following: list[datetime | None] = [None] * count
    upcoming: datetime | None = None
    for index in range(count - 1, -1, -1):
        following[index] = upcoming
        if index in found and found[index].first:
            upcoming = found[index].first
    slots, evaluable, reachable = [], 0, 0
    last = before
    for index in range(count):
        slot = found.get(index, _Slot())
        seen = sum(total for outcome, total in slot.counts.items() if outcome.evaluable)
        evaluable += seen
        reachable += sum(total for outcome, total in slot.counts.items() if outcome.reachable)
        failures = slot.counts.get(Outcome.UNAVAILABLE, 0)
        invalid = slot.counts.get(Outcome.AVAILABLE_INVALID, 0)
        if failures:
            state = SlotState.UNAVAILABLE
        elif invalid:
            state = SlotState.AVAILABLE_INVALID
        elif seen:
            state = SlotState.AVAILABLE
        elif last is not None and (following[index] or now) - last > late:
            state = SlotState.UNOBSERVED
        else:
            state = SlotState.IDLE
        slots.append(
            TimelineSlot(
                start=start + index * width,
                end=start + (index + 1) * width,
                state=state,
                evaluable=seen,
                failures=failures,
                invalid=invalid,
                not_evaluable=sum(slot.counts.values()) - seen,
            )
        )
        last = slot.last or last
    return SourceTimeline(
        source_id=source.id,
        evaluable=evaluable,
        reachable=reachable,
        availability=reachable / evaluable if evaluable else None,
        slots=slots,
    )


def unobserved_periods(
    moments: Sequence[datetime], source: SourceConfig, start: datetime, end: datetime
) -> list[UnobservedPeriod]:
    """Holes between consecutive observations. ``moments`` must be in chronological order."""
    late = _interval(source) * LATE_AFTER_INTERVALS
    bounds = [*moments, end]
    return [
        UnobservedPeriod(start=max(first, start), end=second)
        for first, second in pairwise(bounds)
        if second - first > late
    ]


def signal_series(
    session: Session,
    source: SourceConfig,
    start: datetime,
    end: datetime,
    max_points: int = MAX_POINTS,
) -> SignalSeries:
    """Measures of a source over ``[start, end[``, in chronological order."""
    in_period = (
        CheckRunRow.source_id == source.id,
        CheckRunRow.started_at >= start,
        CheckRunRow.started_at < end,
        CheckRunRow.outcome.in_(_EVALUABLE),
    )
    points = {
        run_id: SeriesPoint(
            at=moment,
            outcome=Outcome(outcome),
            failures=int(outcome == Outcome.UNAVAILABLE),
            run_id=run_id,
        )
        for run_id, moment, outcome in session.execute(
            select(CheckRunRow.id, CheckRunRow.started_at, CheckRunRow.outcome)
            .where(*in_period)
            .order_by(CheckRunRow.started_at, CheckRunRow.id)
        )
    }
    for run_id, name, value in session.execute(
        select(MetricRow.run_id, MetricRow.name, MetricRow.value)
        .join(CheckRunRow, CheckRunRow.id == MetricRow.run_id)
        .where(*in_period, MetricRow.name.in_(_SERIES))
    ):
        setattr(points[run_id], name, value)
    series = list(points.values())
    before = session.scalar(
        select(func.max(CheckRunRow.started_at)).where(
            CheckRunRow.source_id == source.id,
            CheckRunRow.started_at < start,
            CheckRunRow.outcome.in_(_EVALUABLE),
        )
    )
    moments = ([before] if before else []) + [point.at for point in series]
    holes = unobserved_periods(moments, source, start, end) if moments else []
    if len(series) <= max_points:
        return SignalSeries(points=series, unobserved=holes)
    width = (end - start) / max_points
    buckets: dict[int, list[SeriesPoint]] = defaultdict(list)
    for point in series:
        buckets[int((point.at - start) / width)].append(point)
    return SignalSeries(
        points=[_merge(buckets[index]) for index in sorted(buckets)],
        unobserved=holes,
        bucket_seconds=width.total_seconds(),
    )


def _merge(points: list[SeriesPoint]) -> SeriesPoint:
    """Median of the group. Extremes and failures stay available, so no peak disappears."""

    def median(name: str) -> float | None:
        values = [value for point in points if (value := getattr(point, name)) is not None]
        return percentile(values, 50) if values else None

    latencies = [point.latency_ms for point in points if point.latency_ms is not None]
    outcomes = {point.outcome for point in points}
    worst = next(
        outcome
        for outcome in (Outcome.UNAVAILABLE, Outcome.AVAILABLE_INVALID, Outcome.AVAILABLE)
        if outcome in outcomes
    )
    return SeriesPoint(
        at=points[len(points) // 2].at,
        outcome=worst,
        checks=len(points),
        failures=sum(point.failures for point in points),
        latency_ms=median("latency_ms"),
        latency_min_ms=min(latencies, default=None),
        latency_max_ms=max(latencies, default=None),
        record_count=median("record_count"),
        data_age_seconds=median("data_age_seconds"),
    )
