"""Requests and responses. Results of the engine are reused as they are."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from vigie.analytics.journal import JournalEntry
from vigie.analytics.overview import Overview, SourceStatus
from vigie.analytics.timeline import SignalSeries, SlotState
from vigie.models.config import ProtocolConfig, SourceConfig
from vigie.models.enums import BaselineOrigin, DataFormat, ErrorKind, Outcome, SourceType
from vigie.models.results import (
    CheckResult,
    Incident,
    IncidentChange,
    MonitoringSummary,
    SchemaMutation,
    SchemaSnapshot,
)
from vigie.scheduling.lease import MonitorSession
from vigie_server.runtime.demo import DemoState
from vigie_server.runtime.monitor import MonitorState


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# Errors


class ErrorDetail(ApiModel):
    field: str
    message: str


class ErrorInfo(ApiModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(ApiModel):
    error: ErrorInfo


# System and monitoring


class Health(ApiModel):
    status: Literal["ok"] = "ok"
    version: str


class SystemInfo(ApiModel):
    version: str
    python: str
    demo: bool
    database: str = Field(description="File name only, never the whole path.")
    database_bytes: int
    retention_days: int
    max_concurrent_checks: int
    max_concurrent_per_host: int
    default_timeout_seconds: float
    max_response_size_mb: float
    started_at: datetime


class RunningCheck(ApiModel):
    source_id: str
    name: str


class PlannedCheck(ApiModel):
    source_id: str
    name: str
    next_run_at: datetime | None


class MonitoringStatus(ApiModel):
    state: MonitorState
    error: str | None
    started_at: datetime | None
    enabled_sources: int
    running: list[RunningCheck]
    sweeping: bool
    next_checks: list[PlannedCheck]
    last_check_at: datetime | None
    last_stopped_at: datetime | None
    external: MonitorSession | None = Field(description="Scheduler of another process.")
    active_incidents: int
    server_time: datetime


class SweepStarted(ApiModel):
    sources: int


# Sources


class CheckBrief(ApiModel):
    run_id: str
    at: datetime
    outcome: Outcome
    error: ErrorKind | None
    message: str
    http_status: int | None
    latency_ms: float | None


class CompactTimeline(ApiModel):
    start: datetime
    slot_seconds: float
    states: list[SlotState]
    checks: list[int]
    failures: list[int]
    evaluable: int
    reachable: int
    availability: float | None


class SourceView(ApiModel):
    id: str
    name: str
    description: str
    url: str = Field(description="Sensitive parameters are masked.")
    type: SourceType
    format: DataFormat
    protocol: str | None
    enabled: bool
    interval_seconds: int
    status: SourceStatus
    stale: bool
    running: bool
    active_incidents: int
    last_check: CheckBrief | None
    next_check_at: datetime | None
    timeline: CompactTimeline | None
    created_at: datetime
    updated_at: datetime


class SourcePage(ApiModel):
    items: list[SourceView]
    total: int
    configured: int


class SourceDetail(ApiModel):
    source: SourceView
    config: dict[str, Any] = Field(description="Values provided by the user, without secret.")
    effective: SourceConfig = Field(description="Complete values, protocol included.")


class OverviewPage(ApiModel):
    overview: Overview
    sources: list[SourceView]
    shown_timelines: int


# Signals


class VolumeReference(ApiModel):
    value: float | None
    samples: int


class ContentActivity(ApiModel):
    unchanged: int = 0
    data_changed: int = 0
    structure_changed: int = 0
    last_change_at: datetime | None = None


class SignalsView(ApiModel):
    source_id: str
    source_name: str
    format: DataFormat
    start: datetime
    end: datetime
    summary: MonitoringSummary
    series: SignalSeries
    timeline: CompactTimeline
    latest: CheckResult | None
    effective: SourceConfig
    volume_reference: VolumeReference
    content: ContentActivity


# Schemas


class VersionBrief(ApiModel):
    id: int
    fingerprint: str
    first_seen_at: datetime
    last_seen_at: datetime
    observations: int
    fields: int


class BaselineBrief(ApiModel):
    id: int
    origin: BaselineOrigin
    fingerprint: str
    approved_at: datetime
    superseded_at: datetime | None
    note: str
    fields: int


class StructureComparison(ApiModel):
    reference: Literal["baseline", "previous"]
    before: SchemaSnapshot
    before_at: datetime
    after: SchemaSnapshot
    after_at: datetime
    after_version_id: int
    mutations: list[SchemaMutation]


class SchemaView(ApiModel):
    source_id: str
    baseline: BaselineBrief | None
    observed: VersionBrief | None
    versions: list[VersionBrief]
    baselines: list[BaselineBrief]


class ApproveSchema(ApiModel):
    version_id: int = Field(description="Version displayed when the decision was taken.")
    note: str = Field("", max_length=500)


class SchemaApproved(ApiModel):
    baseline: BaselineBrief
    incident_changes: list[IncidentChange]


class VolumeApproved(ApiModel):
    value: int
    incident_changes: list[IncidentChange]


# History, mutations and incidents


class CheckPage(ApiModel):
    items: list[CheckResult]
    total: int


class CheckDetail(ApiModel):
    check: CheckResult
    mutations: list[SchemaMutation]


class MutationPage(ApiModel):
    items: list[SchemaMutation]
    total: int


class IncidentPage(ApiModel):
    items: list[Incident]
    total: int


class IncidentSummary(ApiModel):
    by_state: dict[str, int]
    by_category: dict[str, int]
    by_severity: dict[str, int]


class IncidentDecision(ApiModel):
    note: str = Field("", max_length=500)


class Journal(ApiModel):
    entries: list[JournalEntry]
    next_before: datetime | None


# Protocols


class ProtocolView(ApiModel):
    config: dict[str, Any] = Field(description="Values provided by the user, nothing inherited.")
    effective: ProtocolConfig = Field(description="Complete values, inherited ones included.")
    builtin: bool
    updated_at: datetime
    used_by: list[RunningCheck]
    extended_by: list[str]


# Configuration


class ConfigText(ApiModel):
    content: str = Field(max_length=1_000_000)


class ImportPreview(ApiModel):
    valid: bool
    message: str = ""
    problems: list[str] = []
    added: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    protocols: list[str] = []
    settings_ignored: bool = False


# Demonstration


class DemoEvent(ApiModel):
    id: str
    source_id: str
    label: str
    cancel_label: str
    description: str
    active: bool


class DemoStatus(ApiModel):
    state: DemoState
    error: str | None
    progress: float
    replayed_from: datetime | None
    events: list[DemoEvent]


class DemoEventChange(ApiModel):
    active: bool
