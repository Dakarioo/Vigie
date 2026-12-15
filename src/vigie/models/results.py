"""Results produced by the engine. Every model is serializable to JSON."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vigie.models.enums import (
    BaselineOrigin,
    CheckStatus,
    ContentState,
    DataFormat,
    ErrorKind,
    IncidentCategory,
    IncidentEventKind,
    IncidentState,
    MutationKind,
    Outcome,
    Severity,
    Trigger,
)


class ResultModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Attempt(ResultModel):
    """One HTTP attempt. A successful retry never hides the attempts that failed before."""

    number: int
    started_at: datetime
    duration_ms: float
    http_status: int | None = None
    error: ErrorKind | None = None
    message: str | None = None
    waited_seconds: float = 0.0


class Metric(ResultModel):
    name: str
    value: float
    unit: str


class FieldProfile(ResultModel):
    """Observed facts about a field. They never prove that a field is officially required."""

    path: str
    types: list[str]
    inferred: bool = Field(False, description="True when types are guessed from text (CSV).")
    observations: int = Field(description="Parent objects or rows examined.")
    present: int
    nulls: int

    @property
    def presence_ratio(self) -> float:
        return self.present / self.observations if self.observations else 0.0

    @property
    def null_ratio(self) -> float:
        return self.nulls / self.present if self.present else 0.0

    @property
    def always_present(self) -> bool:
        return self.observations > 0 and self.present == self.observations


class SchemaSnapshot(ResultModel):
    format: DataFormat
    fingerprint: str
    fields: list[FieldProfile]
    containers: dict[str, int] = Field(
        default_factory=dict, description="Objects observed at each path, to judge absences."
    )
    attributes: dict[str, str] = Field(default_factory=dict)
    column_order: list[str] | None = None
    record_count: int | None = None
    depth_limited: bool = False

    def field_map(self) -> dict[str, FieldProfile]:
        return {field.path: field for field in self.fields}


class SchemaMutation(ResultModel):
    id: int | None = None
    source_id: str
    detected_at: datetime
    reference: str = Field(description="baseline (approved reference) or previous observation")
    kind: MutationKind
    field: str
    previous: dict[str, Any] = Field(default_factory=dict)
    current: dict[str, Any] = Field(default_factory=dict)
    severity: Severity
    hypothesis: bool = False
    last_seen_at: datetime | None = Field(None, description="Last verification showing it.")
    active: bool = Field(False, description="Gap with the reference that still lasts.")
    description: str
    potential_impact: str
    recommendation: str

    @property
    def identity(self) -> str:
        return f"{self.kind.value}:{self.field}"


class CheckVerdict(ResultModel):
    """Conclusion of one check. There is deliberately no global score."""

    check: IncidentCategory
    status: CheckStatus
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class IncidentEvent(ResultModel):
    kind: IncidentEventKind
    occurred_at: datetime
    from_state: IncidentState | None = None
    to_state: IncidentState
    note: str = ""


class Incident(ResultModel):
    id: int
    source_id: str
    rule: str
    identity: str
    category: IncidentCategory
    severity: Severity
    title: str
    description: str
    recommendation: str
    state: IncidentState
    first_detected_at: datetime
    last_observed_at: datetime
    occurrences: int
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    events: list[IncidentEvent] = Field(default_factory=list)


class IncidentChange(ResultModel):
    """What a verification did to an incident."""

    incident_id: int
    action: IncidentEventKind | None = Field(None, description="None for a simple new occurrence.")
    severity: Severity
    title: str


class CheckResult(ResultModel):
    run_id: str
    source_id: str
    source_name: str
    trigger: Trigger
    started_at: datetime
    finished_at: datetime
    outcome: Outcome
    error: ErrorKind | None = None
    message: str = ""
    http_status: int | None = None
    not_modified: bool = False
    latency_ms: float | None = None
    final_url: str | None = None
    attempts: list[Attempt] = Field(default_factory=list)
    content_state: ContentState | None = None
    schema_fingerprint: str | None = None
    checks: list[CheckVerdict] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    recent_mutations: list[SchemaMutation] = Field(default_factory=list)
    baseline_mutations: list[SchemaMutation] = Field(default_factory=list)
    incident_changes: list[IncidentChange] = Field(default_factory=list)

    @property
    def recovered_after_retry(self) -> bool:
        return self.outcome.reachable and any(attempt.error for attempt in self.attempts)

    @property
    def healthy(self) -> bool:
        return self.outcome is Outcome.AVAILABLE and not any(
            verdict.status in (CheckStatus.WARNING, CheckStatus.FAILED) for verdict in self.checks
        )

    def metric(self, name: str) -> float | None:
        return next((metric.value for metric in self.metrics if metric.name == name), None)


class ProbeResult(ResultModel):
    """Single trial of a configuration. Nothing is recorded."""

    outcome: Outcome
    error: ErrorKind | None = None
    message: str = ""
    http_status: int | None = None
    latency_ms: float | None = None
    final_url: str | None = None
    response_bytes: int | None = None
    record_count: int | None = None
    records_path: str | None = None
    announced_total: int | None = None
    data_timestamp: datetime | None = None
    notes: list[str] = Field(default_factory=list)
    fields: list[FieldProfile] = Field(default_factory=list)


class SchemaBaseline(ResultModel):
    id: int
    source_id: str
    origin: BaselineOrigin
    fingerprint: str
    approved_at: datetime
    superseded_at: datetime | None = None
    note: str = ""
    snapshot: SchemaSnapshot


class SchemaVersion(ResultModel):
    id: int
    source_id: str
    fingerprint: str
    first_seen_at: datetime
    last_seen_at: datetime
    observations: int
    snapshot: SchemaSnapshot


class MonitoringGap(ResultModel):
    """Period without any observation. It is neither an availability nor an outage."""

    source_id: str
    started_at: datetime
    ended_at: datetime
    missed_checks: int


class LatencyStats(ResultModel):
    count: int = 0
    mean_ms: float | None = None
    median_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None
    p95_ms: float | None = None
    p99_ms: float | None = None
    warning_ratio: float | None = None
    critical_ratio: float | None = None
    p95_reliable: bool = False
    p99_reliable: bool = False


class SeriesSummary(ResultModel):
    """Evolution of a measure over the period."""

    count: int = 0
    first: float | None = None
    last: float | None = None
    minimum: float | None = None
    maximum: float | None = None


class Downtime(ResultModel):
    """Outage episode deduced from polling: the real duration lies between both bounds."""

    started_at: datetime
    last_failure_at: datetime
    recovered_at: datetime | None
    failed_checks: int
    observed_seconds: float
    maximum_seconds: float | None


class PeriodSummary(ResultModel):
    start: datetime
    end: datetime
    checks: int = 0
    evaluable: int = 0
    reachable: int = 0
    available: int = 0
    available_invalid: int = 0
    unavailable: int = 0
    not_evaluable: int = 0
    recovered_after_retry: int = 0
    availability: float | None = Field(None, description="reachable / evaluable")
    latency: LatencyStats = Field(default_factory=LatencyStats)
    volume: SeriesSummary = Field(default_factory=SeriesSummary)
    data_age_seconds: SeriesSummary = Field(default_factory=SeriesSummary)

    @property
    def observed(self) -> bool:
        return self.evaluable > 0


class MonitoringSummary(PeriodSummary):
    source_id: str
    source_name: str
    mutations: int = 0
    active_baseline_mutations: int = 0
    incidents_opened: int = 0
    incidents_active: int = 0
    downtimes: list[Downtime] = Field(default_factory=list)
    gaps: list[MonitoringGap] = Field(default_factory=list)
