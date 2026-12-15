"""Checks, retry policy, incident decisions and statistics, without network or database."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from vigie.analytics.history import bucket_start, find_downtimes
from vigie.analytics.stats import latency_stats, percentile, series_summary
from vigie.checks.content import check_content, content_state
from vigie.checks.freshness import check_freshness, data_age
from vigie.checks.latency import check_latency
from vigie.checks.volume import check_volume, compare_volume
from vigie.collectors.analysis import parse_http_date, parse_timestamp
from vigie.collectors.observation import Observation
from vigie.collectors.retry import is_temporary, next_delay, parse_retry_after
from vigie.incidents.lifecycle import Counters, Decision, decide
from vigie.models.config import (
    ContentCheckConfig,
    FreshnessCheckConfig,
    LatencyCheckConfig,
    RetryConfig,
    VolumeCheckConfig,
)
from vigie.models.enums import CheckStatus, ContentState, ErrorKind, Outcome, Severity
from vigie.utils.durations import format_duration, parse_duration
from vigie.utils.text import slugify

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


class TestRetry:
    def test_temporary_and_permanent_errors(self) -> None:
        for error in (ErrorKind.TIMEOUT, ErrorKind.CONNECTION, ErrorKind.DNS):
            assert is_temporary(error, None)
        for status in (408, 429, 500, 503):
            assert is_temporary(ErrorKind.HTTP_STATUS, status)
        for status in (400, 401, 403, 404, 410):
            assert not is_temporary(ErrorKind.HTTP_STATUS, status)
        for error in (ErrorKind.TLS, ErrorKind.BLOCKED_DESTINATION, ErrorKind.TOO_LARGE):
            assert not is_temporary(error, None)

    def test_exponential_backoff_is_capped(self) -> None:
        policy = RetryConfig(
            max_attempts=5, base_delay_seconds=2, max_delay_seconds=10, jitter=False
        )
        assert [next_delay(policy, n, None) for n in range(1, 6)] == [2, 4, 8, 10, None]

    def test_jitter_stays_within_bounds(self) -> None:
        policy = RetryConfig(base_delay_seconds=4)
        assert next_delay(policy, 1, None, lambda: 0.0) == 2
        assert next_delay(policy, 1, None, lambda: 1.0) == 4

    def test_retry_after_is_respected_or_stops_the_retries(self) -> None:
        policy = RetryConfig(max_retry_after_seconds=60)
        assert next_delay(policy, 1, 45) == 45
        assert next_delay(policy, 1, 61) is None
        assert next_delay(policy, 3, 1) is None

    def test_retry_after_parsing(self) -> None:
        assert parse_retry_after("120", NOW) == 120
        assert parse_retry_after("Thu, 01 Jan 2026 12:01:00 GMT", NOW) == 60
        assert parse_retry_after("Thu, 01 Jan 2026 11:00:00 GMT", NOW) == 0
        for value in (None, "", "bientôt", "-5", "1.5"):
            assert parse_retry_after(value, NOW) is None


class TestIncidentDecisions:
    def test_opening_after_consecutive_failures(self) -> None:
        counters, decisions = Counters(), []
        for step, failing in enumerate([True, False, True, True]):
            counters, decision = decide(
                counters, failing=failing, active=False, open_after=2, resolve_after=1,
                now=NOW + timedelta(hours=step),
            )  # fmt: skip
            decisions.append(decision)
        assert decisions == [Decision.NONE, Decision.NONE, Decision.NONE, Decision.OPEN]
        assert counters.first_failure_at == NOW + timedelta(hours=2)
        assert counters.failures == 2

    def test_resolution_after_consecutive_successes(self) -> None:
        counters, decisions = Counters(3, 0, NOW), []
        for failing in (False, True, False, False):
            counters, decision = decide(
                counters, failing=failing, active=True, open_after=1, resolve_after=2, now=NOW
            )
            decisions.append(decision)
        assert decisions == [Decision.NONE, Decision.UPDATE, Decision.NONE, Decision.RESOLVE]


class TestLatency:
    config = LatencyCheckConfig(warning_ms=100, critical_ms=200)

    @pytest.mark.parametrize(
        ("value", "status", "severity"),
        [
            (100, CheckStatus.OK, None),
            (100.1, CheckStatus.WARNING, Severity.MEDIUM),
            (200, CheckStatus.WARNING, Severity.MEDIUM),
            (201, CheckStatus.FAILED, Severity.HIGH),
        ],
    )
    def test_thresholds(self, value: float, status: CheckStatus, severity: Severity | None) -> None:
        result = check_latency(self.config, value)
        assert result.verdict.status is status
        assert [defect.severity for defect in result.rules[0].defects] == (
            [severity] if severity else []
        )

    def test_unknown_duration_is_not_evaluable(self) -> None:
        result = check_latency(self.config, None)
        assert result.verdict.status is CheckStatus.NOT_EVALUABLE
        assert result.rules == []


class TestVolume:
    def test_zero_reference(self) -> None:
        assert compare_volume(10, 0).percent is None
        assert compare_volume(0, 0).absolute == 0
        config = VolumeCheckConfig(max_increase_percent=10)
        result = check_volume(config, Observation(record_count=10), [0])
        assert result.verdict.status is CheckStatus.OK
        assert "référence nulle" in result.verdict.message

    @pytest.mark.parametrize(
        ("count", "failing"),
        [
            (70, []),
            (69, ["volume.decrease"]),
            (120, []),
            (121, ["volume.increase"]),
            (4, ["volume.minimum", "volume.decrease"]),
            (500, ["volume.maximum", "volume.increase"]),
        ],
    )
    def test_limits(self, count: int, failing: list[str]) -> None:
        config = VolumeCheckConfig(
            min_records=5, max_records=400, max_decrease_percent=30, max_increase_percent=20
        )
        result = check_volume(config, Observation(record_count=count), [90, 100, 110])
        assert [rule.rule for rule in result.rules if rule.defects] == failing

    def test_unknown_volume(self) -> None:
        result = check_volume(VolumeCheckConfig(), Observation(), [100])
        assert result.verdict.status is CheckStatus.NOT_EVALUABLE
        announced = VolumeCheckConfig(measure="announced")
        result = check_volume(announced, Observation(record_count=20), [])
        assert "non annoncé" in result.verdict.message
        result = check_volume(announced, Observation(record_count=20, announced_total=480), [])
        assert result.verdict.details["announced_total"] == 480
        assert result.verdict.details["received"] == 20


class TestFreshness:
    config = FreshnessCheckConfig(
        enabled=True, method="field", path="d", warning_age_seconds="1h", critical_age_seconds="1d"
    )

    @pytest.mark.parametrize(
        ("hours", "status"),
        [(1, CheckStatus.OK), (2, CheckStatus.WARNING), (25, CheckStatus.FAILED)],
    )
    def test_thresholds(self, hours: int, status: CheckStatus) -> None:
        observation = Observation(data_timestamp=NOW - timedelta(hours=hours))
        assert check_freshness(self.config, observation, NOW).verdict.status is status

    def test_unreliable_dates_are_not_evaluable(self) -> None:
        for observation in (Observation(), Observation(data_timestamp=NOW + timedelta(days=1))):
            result = check_freshness(self.config, observation, NOW)
            assert result.verdict.status is CheckStatus.NOT_EVALUABLE
            assert result.rules == []
            assert data_age(observation, NOW) is None
        assert data_age(Observation(data_timestamp=NOW + timedelta(minutes=1)), NOW) == 0

    def test_without_threshold_the_age_is_only_reported(self) -> None:
        old = Observation(data_timestamp=datetime(2000, 1, 1, tzinfo=UTC))
        result = check_freshness(FreshnessCheckConfig(enabled=True), old, NOW)
        assert result.verdict.status is CheckStatus.OK
        assert result.rules == []

    def test_date_formats(self) -> None:
        expected = datetime(2026, 1, 1, 11, tzinfo=UTC)
        assert parse_timestamp("2026-01-01T12:00:00+01:00", "iso8601", "UTC") == expected
        assert parse_timestamp("2026-01-01T12:00:00", "iso8601", "Europe/Paris") == expected
        assert parse_timestamp("01/01/2026 12:00", "%d/%m/%Y %H:%M", "Europe/Paris") == expected
        assert parse_timestamp(expected.timestamp(), "unix", "UTC") == expected
        assert parse_timestamp(expected.timestamp() * 1000, "unix_ms", "UTC") == expected
        for value in (None, True, "", "hier", [], {}):
            assert parse_timestamp(value, "iso8601", "UTC") is None
        assert parse_timestamp(10**20, "unix", "UTC") is None
        assert parse_http_date("pas une date") is None


class TestContent:
    def test_states(self) -> None:
        assert content_state(None, "a", None, None) is None
        assert content_state("a", None, "s", None) is ContentState.FIRST_OBSERVATION
        assert content_state("a", "a", "s", "s") is ContentState.UNCHANGED
        assert content_state("b", "a", "s", "s") is ContentState.DATA_CHANGED
        assert content_state("b", "a", "t", "s") is ContentState.STRUCTURE_CHANGED

    def test_unchanged_content_is_not_an_incident_by_default(self) -> None:
        since = NOW - timedelta(days=30)
        result = check_content(
            ContentCheckConfig(), Observation(), ContentState.UNCHANGED, since, NOW
        )
        assert not any(rule.defects for rule in result.rules)
        config = ContentCheckConfig(unchanged_alert_after_seconds="7d")
        result = check_content(config, Observation(), ContentState.UNCHANGED, since, NOW)
        assert [rule.rule for rule in result.rules if rule.defects] == ["content.unchanged"]


class TestStatistics:
    def test_percentiles_use_linear_interpolation(self) -> None:
        values = [15, 20, 35, 40, 50]
        assert percentile(values, 40) == pytest.approx(29)  # reference value (type 7)
        assert percentile(values, 0) == 15
        assert percentile(values, 100) == 50
        assert percentile([7], 99) == 7
        assert percentile(list(range(1, 101)), 95) == pytest.approx(95.05)
        for arguments in (([], 50), ([1], 101)):
            with pytest.raises(ValueError):
                percentile(*arguments)

    def test_latency_statistics(self) -> None:
        stats = latency_stats([100, 200, 300, 400], warning_ms=250, critical_ms=400)
        assert (stats.count, stats.mean_ms, stats.median_ms) == (4, 250, 250)
        assert (stats.min_ms, stats.max_ms) == (100, 400)
        assert (stats.warning_ratio, stats.critical_ratio) == (0.5, 0)
        assert not stats.p95_reliable
        assert latency_stats([1.0] * 100).p99_reliable
        assert latency_stats([]).mean_ms is None

    def test_series(self) -> None:
        assert series_summary([]).last is None
        summary = series_summary([5, 1, 3])
        assert (summary.first, summary.last, summary.minimum, summary.maximum) == (5, 3, 1, 5)

    def test_downtime_bounds(self) -> None:
        sequence = [
            Outcome.AVAILABLE, Outcome.UNAVAILABLE, Outcome.NOT_PERFORMED, Outcome.UNAVAILABLE,
            Outcome.AVAILABLE_INVALID, Outcome.UNAVAILABLE,
        ]  # fmt: skip
        points = [(NOW + timedelta(minutes=10 * i), item) for i, item in enumerate(sequence)]
        first, second = find_downtimes(points)
        assert first.failed_checks == 2
        assert first.observed_seconds == 20 * 60
        assert first.maximum_seconds == 40 * 60
        assert second.recovered_at is None
        assert second.maximum_seconds is None

    def test_buckets_are_aligned_on_utc(self) -> None:
        moment = datetime(2026, 1, 1, 12, 34, tzinfo=UTC)  # a Thursday
        assert bucket_start(moment, "hour") == datetime(2026, 1, 1, 12, tzinfo=UTC)
        assert bucket_start(moment, "day") == datetime(2026, 1, 1, tzinfo=UTC)
        assert bucket_start(moment, "week") == datetime(2025, 12, 29, tzinfo=UTC)


def test_durations_and_slugs() -> None:
    assert [parse_duration(text) for text in ("30s", "5m", "2 h", "7d", "7j")] == [
        30, 300, 7200, 604800, 604800,
    ]  # fmt: skip
    assert parse_duration("bientôt") == "bientôt"
    assert [format_duration(value) for value in (None, 5, 90, 3600, 5400, 90000, 200000, -5)] == [
        "inconnue", "5 s", "1 min", "1 h", "1 h 30", "25 h", "2 j 7 h", "-5 s",
    ]  # fmt: skip
    assert slugify("  Météo & Évènements !") == "meteo-evenements"
