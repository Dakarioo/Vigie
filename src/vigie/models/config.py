"""Declarative configuration models, validated with Pydantic.

Only explicitly provided values are persisted (``exclude_unset``). A source can therefore
override the values inherited from its protocol, and nothing else.
"""

from __future__ import annotations

import codecs
import re
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from vigie.models.enums import DataFormat, FreshnessMethod, MutationKind, Severity, SourceType
from vigie.security.secrets import check_headers, check_url_secrets
from vigie.security.urls import validate_url
from vigie.utils.durations import Duration
from vigie.utils.paths import normalize_path, parse_path
from vigie.utils.text import slugify

DEFAULT_INTERVAL_SECONDS = 300
MIN_INTERVAL_SECONDS = 10
MAX_INTERVAL_SECONDS = 30 * 86400

Identifier = Annotated[str, Field(pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")]
JsonPath = Annotated[str, AfterValidator(normalize_path)]
Interval = Annotated[Duration, Field(ge=MIN_INTERVAL_SECONDS, le=MAX_INTERVAL_SECONDS)]
Age = Annotated[Duration, Field(gt=0)]


class ConfigModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )

    def explicit(self) -> dict[str, Any]:
        """JSON-compatible dump limited to the values the user actually provided."""
        return self.model_dump(mode="json", exclude_unset=True)


class RuleConfig(ConfigModel):
    """Opening and closing conditions shared by every check."""

    enabled: bool = True
    consecutive_failures: int = Field(1, ge=1, le=100)
    consecutive_successes: int = Field(1, ge=1, le=100)


class AvailabilityCheckConfig(RuleConfig):
    consecutive_failures: int = Field(2, ge=1, le=100)
    # None means the whole 2xx class.
    accepted_statuses: list[Annotated[int, Field(ge=200, le=599)]] | None = None
    severity: Severity = Severity.CRITICAL

    def accepts(self, status: int) -> bool:
        if self.accepted_statuses:
            return status in self.accepted_statuses
        return 200 <= status < 300


class LatencyCheckConfig(RuleConfig):
    consecutive_failures: int = Field(3, ge=1, le=100)
    warning_ms: int | None = Field(2000, gt=0)
    critical_ms: int | None = Field(5000, gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.warning_ms and self.critical_ms and self.warning_ms > self.critical_ms:
            raise ValueError("warning_ms doit être inférieur ou égal à critical_ms")
        return self


class SchemaCheckConfig(RuleConfig):
    incident_min_severity: Severity = Severity.MEDIUM
    max_individual_incidents: int = Field(10, ge=1, le=100)
    presence_tolerance: float = Field(0.2, ge=0, le=1)
    severities: dict[MutationKind, Severity] = Field(default_factory=dict)


class VolumeCheckConfig(RuleConfig):
    measure: Literal["received", "announced"] = "received"
    min_records: int | None = Field(None, ge=0)
    max_records: int | None = Field(None, ge=0)
    max_decrease_percent: float | None = Field(50, ge=0, le=100)
    max_increase_percent: float | None = Field(None, ge=0)
    reference_window: int = Field(5, ge=1, le=100)
    severity: Severity = Severity.HIGH

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        low, high = self.min_records, self.max_records
        if low is not None and high is not None and low > high:
            raise ValueError("min_records doit être inférieur ou égal à max_records")
        return self


class FreshnessCheckConfig(RuleConfig):
    enabled: bool = False
    method: FreshnessMethod = FreshnessMethod.HTTP_HEADER
    path: str | None = None
    date_format: str = "iso8601"
    timezone: str = "UTC"
    warning_age_seconds: Age | None = None
    critical_age_seconds: Age | None = None

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError, OSError):
            raise ValueError("fuseau horaire inconnu, exemple attendu : Europe/Paris") from None
        return value

    @field_validator("date_format")
    @classmethod
    def _known_format(cls, value: str) -> str:
        if value not in ("iso8601", "unix", "unix_ms") and "%" not in value:
            raise ValueError("utilisez iso8601, unix, unix_ms ou un format comme %d/%m/%Y")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.enabled and self.method is not FreshnessMethod.HTTP_HEADER and not self.path:
            raise ValueError("path est obligatoire avec les méthodes field et records_max")
        warning, critical = self.warning_age_seconds, self.critical_age_seconds
        if warning and critical and warning > critical:
            raise ValueError(
                "warning_age_seconds doit être inférieur ou égal à critical_age_seconds"
            )
        return self


class ContentCheckConfig(RuleConfig):
    volatile_paths: list[str] = Field(default_factory=list, max_length=100)
    unchanged_alert_after_seconds: Age | None = None


class ChecksConfig(ConfigModel):
    availability: AvailabilityCheckConfig = Field(default_factory=AvailabilityCheckConfig)
    latency: LatencyCheckConfig = Field(default_factory=LatencyCheckConfig)
    # "schema" is a reserved attribute of Pydantic models, hence the alias.
    structure: SchemaCheckConfig = Field(default_factory=SchemaCheckConfig, alias="schema")
    volume: VolumeCheckConfig = Field(default_factory=VolumeCheckConfig)
    freshness: FreshnessCheckConfig = Field(default_factory=FreshnessCheckConfig)
    content: ContentCheckConfig = Field(default_factory=ContentCheckConfig)


class RetryConfig(ConfigModel):
    max_attempts: int = Field(3, ge=1, le=5)
    base_delay_seconds: float = Field(1.0, ge=0, le=60)
    max_delay_seconds: float = Field(30.0, ge=0, le=300)
    jitter: bool = True
    max_retry_after_seconds: Annotated[Duration, Field(ge=0, le=300)] = 60


class CsvParsingConfig(ConfigModel):
    # A tabulation is a legitimate delimiter: it must survive validation.
    model_config = ConfigDict(str_strip_whitespace=False)

    delimiter: str | None = Field(None, min_length=1, max_length=1)
    encoding: str | None = None
    has_header: bool = True
    null_values: list[str] = Field(default_factory=lambda: ["", "null", "NULL", "NaN"])
    decimal: Literal[".", ","] = "."
    max_malformed_percent: float = Field(5.0, ge=0, le=100)

    @field_validator("delimiter", mode="before")
    @classmethod
    def _tabulation(cls, value: Any) -> Any:
        return "\t" if value in ("\\t", "tab") else value

    @field_validator("encoding")
    @classmethod
    def _known_encoding(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                codecs.lookup(value)
            except LookupError:
                raise ValueError("encodage inconnu") from None
        return value


class ParsingConfig(ConfigModel):
    records_path: JsonPath | None = None
    total_path: JsonPath | None = None
    map_paths: list[JsonPath] = Field(default_factory=list, max_length=50)
    ignored_paths: list[JsonPath] = Field(default_factory=list, max_length=100)
    max_depth: int = Field(20, ge=1, le=50)
    max_fields: int = Field(2000, ge=1, le=10_000)
    csv: CsvParsingConfig = Field(default_factory=CsvParsingConfig)


_TYPE_FOR_FORMAT = {
    "json": SourceType.REST_API,
    "csv": SourceType.CSV_FILE,
    "http": SourceType.HTTP_ENDPOINT,
}
_FORMAT_FOR_TYPE = {
    "rest_api": DataFormat.JSON,
    "json_file": DataFormat.JSON,
    "csv_file": DataFormat.CSV,
    "http_endpoint": DataFormat.HTTP,
}


class SourceConfig(ConfigModel):
    id: Identifier
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000)
    url: str = Field(max_length=2048)
    type: SourceType
    format: DataFormat
    method: Literal["GET", "HEAD"] = "GET"
    enabled: bool = True
    protocol: Identifier | None = None
    interval_seconds: Interval | None = None
    timeout_seconds: float | None = Field(None, gt=0, le=300)
    headers: dict[str, str] = Field(default_factory=dict, max_length=30)
    conditional_requests: bool = True
    retry: RetryConfig = Field(default_factory=RetryConfig)
    parsing: ParsingConfig = Field(default_factory=ParsingConfig)
    checks: ChecksConfig = Field(default_factory=ChecksConfig)

    @model_validator(mode="before")
    @classmethod
    def _derive(cls, data: Any) -> Any:
        """Derive the identifier from the name, and type or format from one another."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        if not data.get("id") and isinstance(data.get("name"), str):
            data["id"] = slugify(data["name"])
        kind, data_format = data.get("type"), data.get("format")
        if kind is None and isinstance(data_format, str) and data_format in _TYPE_FOR_FORMAT:
            data["type"] = _TYPE_FOR_FORMAT[data_format]
        elif data_format is None and isinstance(kind, str) and kind in _FORMAT_FOR_TYPE:
            data["format"] = _FORMAT_FOR_TYPE[kind]
        return data

    @field_validator("url")
    @classmethod
    def _safe_url(cls, value: str) -> str:
        validate_url(value)
        check_url_secrets(value)
        return value

    @field_validator("headers")
    @classmethod
    def _safe_headers(cls, value: dict[str, str]) -> dict[str, str]:
        check_headers(value)
        return value

    @model_validator(mode="after")
    def _compatible(self) -> Self:
        if _FORMAT_FOR_TYPE[self.type] is not self.format:
            raise ValueError(f"le type {self.type} est incompatible avec le format {self.format}")
        if self.format is not DataFormat.HTTP:
            if self.method == "HEAD":
                raise ValueError("HEAD ne renvoie pas de données : réservez-la au format http")
        elif (
            self.checks.freshness.enabled
            and self.checks.freshness.method is not FreshnessMethod.HTTP_HEADER
        ):
            raise ValueError("le format http ne permet que la méthode de fraîcheur http_header")
        if self.format is DataFormat.JSON:  # CSV checks use plain column names instead
            for path in [*self.checks.content.volatile_paths, self.checks.freshness.path or "$"]:
                parse_path(path)
        return self


class ProtocolConfig(ConfigModel):
    """A reusable set of monitoring rules."""

    id: Identifier
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000)
    extends: Identifier | None = None
    interval_seconds: Interval | None = None
    retry: RetryConfig = Field(default_factory=RetryConfig)
    checks: ChecksConfig = Field(default_factory=ChecksConfig)


class Settings(ConfigModel):
    database: str = "data/vigie.db"
    max_concurrent_checks: int = Field(5, ge=1, le=200)
    max_concurrent_per_host: int = Field(2, ge=1, le=200)
    default_timeout_seconds: float = Field(10, gt=0, le=300)
    max_response_size_mb: float = Field(10, gt=0, le=500)
    max_redirects: int = Field(5, ge=0, le=20)
    retention_days: int = Field(90, ge=1, le=3650)
    user_agent: str = Field("Vigie/0.2", min_length=1, max_length=200)
    log_file: str | None = "data/logs/vigie.log"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Authorizes 127.0.0.1 on this port only, for the local demonstration server.
    demo_server_port: int | None = Field(None, ge=1024, le=65535)

    @field_validator("user_agent")
    @classmethod
    def _header_safe(cls, value: str) -> str:
        if not re.fullmatch(r"[\x20-\x7e]+", value):
            raise ValueError("caractères ASCII imprimables uniquement")
        return value

    @property
    def max_response_bytes(self) -> int:
        return int(self.max_response_size_mb * 1024 * 1024)


class ConfigFile(ConfigModel):
    version: Literal[1]
    settings: Settings = Field(default_factory=Settings)
    protocols: list[ProtocolConfig] = Field(default_factory=list, max_length=200)
    sources: list[SourceConfig] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def _unique(self) -> Self:
        for label, items in (("source", self.sources), ("protocole", self.protocols)):
            seen: set[str] = set()
            for item in items:
                if item.id in seen:
                    raise ValueError(f"identifiant de {label} en double : {item.id}")
                seen.add(item.id)
        return self
