"""Descriptive statistics, without any dependency."""

from __future__ import annotations

from collections.abc import Sequence

from vigie.models.results import LatencyStats, SeriesSummary

# Below these sizes, a percentile is close to the maximum and says little.
P95_MIN_COUNT = 20
P99_MIN_COUNT = 100


def percentile(values: Sequence[float], rank: float) -> float:
    """Percentile by linear interpolation between closest ranks (Hyndman and Fan, type 7).

    This is the default method of NumPy and of the Excel function PERCENTILE.INC.
    """
    if not values:
        raise ValueError("no value")
    if not 0 <= rank <= 100:
        raise ValueError("rank must be between 0 and 100")
    ordered = sorted(values)
    position = (len(ordered) - 1) * rank / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def latency_stats(
    values: Sequence[float], warning_ms: float | None = None, critical_ms: float | None = None
) -> LatencyStats:
    count = len(values)
    if not count:
        return LatencyStats()

    def ratio(limit: float | None) -> float | None:
        return None if limit is None else sum(value > limit for value in values) / count

    return LatencyStats(
        count=count,
        mean_ms=sum(values) / count,
        median_ms=percentile(values, 50),
        min_ms=min(values),
        max_ms=max(values),
        p95_ms=percentile(values, 95),
        p99_ms=percentile(values, 99),
        warning_ratio=ratio(warning_ms),
        critical_ratio=ratio(critical_ms),
        p95_reliable=count >= P95_MIN_COUNT,
        p99_reliable=count >= P99_MIN_COUNT,
    )


def series_summary(values: Sequence[float]) -> SeriesSummary:
    """``values`` must be in chronological order."""
    if not values:
        return SeriesSummary()
    return SeriesSummary(
        count=len(values),
        first=values[0],
        last=values[-1],
        minimum=min(values),
        maximum=max(values),
    )
