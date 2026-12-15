"""Enumerations shared by the whole engine. Values are stable: they are persisted."""

from __future__ import annotations

from enum import StrEnum


class SourceType(StrEnum):
    REST_API = "rest_api"
    JSON_FILE = "json_file"
    CSV_FILE = "csv_file"
    HTTP_ENDPOINT = "http_endpoint"


class DataFormat(StrEnum):
    JSON = "json"
    CSV = "csv"
    HTTP = "http"


class Outcome(StrEnum):
    """Result of one verification, from the availability point of view."""

    AVAILABLE = "available"
    AVAILABLE_INVALID = "available_invalid"
    UNAVAILABLE = "unavailable"
    NOT_PERFORMED = "not_performed"
    UNKNOWN = "unknown"

    @property
    def evaluable(self) -> bool:
        return self in (Outcome.AVAILABLE, Outcome.AVAILABLE_INVALID, Outcome.UNAVAILABLE)

    @property
    def reachable(self) -> bool:
        return self in (Outcome.AVAILABLE, Outcome.AVAILABLE_INVALID)


class ErrorKind(StrEnum):
    CONNECTION = "connection"
    TIMEOUT = "timeout"
    DNS = "dns"
    TLS = "tls"
    HTTP_STATUS = "http_status"
    PROTOCOL = "protocol"
    TOO_LARGE = "too_large"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    UNEXPECTED_FORMAT = "unexpected_format"
    UNREADABLE = "unreadable"
    BLOCKED_DESTINATION = "blocked_destination"
    BLOCKED_REDIRECT = "blocked_redirect"
    CONFIGURATION = "configuration"
    OVERLAP = "overlap"
    DEFERRED = "deferred"
    INTERRUPTED = "interrupted"


class CheckStatus(StrEnum):
    OK = "ok"
    WARNING = "warning"
    FAILED = "failed"
    NOT_EVALUABLE = "not_evaluable"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return list(Severity).index(self)


class Trigger(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class MutationKind(StrEnum):
    FIELD_ADDED = "field_added"
    FIELD_REMOVED = "field_removed"
    FIELD_DISCOVERED = "field_discovered"
    TYPE_ADDED = "type_added"
    TYPE_REMOVED = "type_removed"
    TYPE_CHANGED = "type_changed"
    STRUCTURE_CHANGED = "structure_changed"
    NULLABILITY_CHANGED = "nullability_changed"
    PRESENCE_CHANGED = "presence_changed"
    COLUMN_ORDER_CHANGED = "column_order_changed"
    RENAME_SUSPECTED = "rename_suspected"
    FORMAT_CHANGED = "format_changed"


class ContentState(StrEnum):
    FIRST_OBSERVATION = "first_observation"
    UNCHANGED = "unchanged"
    DATA_CHANGED = "data_changed"
    STRUCTURE_CHANGED = "structure_changed"


class IncidentCategory(StrEnum):
    AVAILABILITY = "availability"
    LATENCY = "latency"
    SCHEMA = "schema"
    VOLUME = "volume"
    FRESHNESS = "freshness"
    CONTENT = "content"


class IncidentState(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class IncidentEventKind(StrEnum):
    OPENED = "opened"
    SEVERITY_CHANGED = "severity_changed"
    ACKNOWLEDGED = "acknowledged"
    REOPENED = "reopened"
    RESOLVED = "resolved"


class BaselineOrigin(StrEnum):
    INITIAL = "initial"
    APPROVED = "approved"


class FreshnessMethod(StrEnum):
    HTTP_HEADER = "http_header"
    FIELD = "field"
    RECORDS_MAX = "records_max"
