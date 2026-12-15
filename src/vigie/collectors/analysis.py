"""Turn a payload into an observation. Pure and synchronous: it runs in a worker thread."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from zoneinfo import ZoneInfo

from vigie.collectors.csv_parser import analyze_csv, parse_csv
from vigie.collectors.http import Payload
from vigie.collectors.json_parser import (
    analyze_json,
    announced_total,
    decode_json,
    locate_records,
)
from vigie.collectors.observation import ContentError, Observation
from vigie.errors import StructureLimitError
from vigie.models.config import FreshnessCheckConfig, SourceConfig
from vigie.models.enums import DataFormat, ErrorKind, FreshnessMethod
from vigie.mutations.fingerprints import json_fingerprint, rows_fingerprint, sha256
from vigie.utils.paths import select


def parse_timestamp(value: Any, date_format: str, timezone: str) -> datetime | None:
    """Parse a source date. Dates without offset use the configured time zone."""
    if isinstance(value, bool) or not isinstance(value, int | float | str) or value == "":
        return None
    try:
        if date_format in ("unix", "unix_ms"):
            seconds = float(value) / (1000 if date_format == "unix_ms" else 1)
            return datetime.fromtimestamp(seconds, UTC)
        text = str(value).strip()
        moment = (
            datetime.fromisoformat(text)
            if date_format == "iso8601"
            else datetime.strptime(text, date_format)
        )
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=ZoneInfo(timezone))
        return moment.astimezone(UTC)
    except (ValueError, OverflowError, OSError):
        return None


def parse_http_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(UTC)


def _latest(
    values: Iterable[Any], config: FreshnessCheckConfig
) -> tuple[datetime | None, str | None]:
    latest: datetime | None = None
    seen = unreadable = 0
    for value in values:
        if value is None or value == "":
            continue
        seen += 1
        moment = parse_timestamp(value, config.date_format, config.timezone)
        if moment is None:
            unreadable += 1
        elif latest is None or moment > latest:
            latest = moment
    if not seen:
        return None, f"Aucune date trouvée à l'emplacement {config.path}."
    if latest is None:
        return None, f"Les dates de {config.path} ne respectent pas le format {config.date_format}."
    return latest, f"{unreadable} date(s) illisible(s) ignorée(s)." if unreadable else None


def analyze_payload(source: SourceConfig, payload: Payload) -> Observation:
    """Never raises for a content problem: the observation then carries the error."""
    observation = Observation()
    freshness = source.checks.freshness
    if freshness.enabled and freshness.method is FreshnessMethod.HTTP_HEADER:
        observation.data_timestamp = parse_http_date(payload.headers.get("last-modified"))
        if observation.data_timestamp is None:
            observation.timestamp_issue = "La source ne fournit pas d'en-tête Last-Modified."
    if source.method == "HEAD":
        return observation
    observation.raw_hash = sha256(payload.body)
    try:
        if source.format is DataFormat.JSON:
            _analyze_json(source, payload, observation)
        elif source.format is DataFormat.CSV:
            _analyze_csv(source, payload, observation)
    except ContentError as error:
        observation.error, observation.message = error.kind, error.message
    except StructureLimitError as error:
        observation.schema_issue = error.message
    return observation


def _analyze_json(source: SourceConfig, payload: Payload, observation: Observation) -> None:
    document = decode_json(payload.body, payload.headers.encoding)
    checks, parsing = source.checks, source.parsing
    observation.normalized_hash = json_fingerprint(document, checks.content.volatile_paths)
    observation.announced_total = announced_total(document, parsing)
    if checks.freshness.enabled and checks.freshness.path:
        values = select(document, checks.freshness.path)
        observation.data_timestamp, observation.timestamp_issue = _latest(values, checks.freshness)
    missing_records: ContentError | None = None
    try:
        observation.records_path, observation.record_count = locate_records(document, parsing)
    except ContentError as error:
        missing_records = error  # the structure remains worth comparing
    if checks.structure.enabled:
        observation.snapshot = analyze_json(document, parsing, observation.record_count)
    if missing_records:
        raise missing_records


def _analyze_csv(source: SourceConfig, payload: Payload, observation: Observation) -> None:
    checks, parsing = source.checks, source.parsing
    table = parse_csv(payload.body, parsing, payload.headers.encoding)
    observation.notes = list(dict.fromkeys(table.notes))
    observation.record_count = len(table.rows)
    observation.column_count = len(table.header)
    observation.malformed_rows = table.malformed_rows
    observation.normalized_hash = rows_fingerprint(
        table.header, table.rows, checks.content.volatile_paths
    )
    if checks.freshness.enabled and checks.freshness.path:
        _read_csv_dates(table.header, table.rows, checks.freshness, observation)
    if checks.structure.enabled:
        observation.snapshot = analyze_csv(table, parsing)
    total = len(table.rows) + table.malformed_rows
    if total and table.malformed_rows * 100 / total > parsing.csv.max_malformed_percent:
        raise ContentError(
            ErrorKind.UNREADABLE,
            f"{table.malformed_rows} ligne(s) mal formée(s) sur {total}, au-delà de la limite de "
            f"{parsing.csv.max_malformed_percent:g} %.",
        )


def _read_csv_dates(
    header: list[str],
    rows: list[list[str]],
    config: FreshnessCheckConfig,
    observation: Observation,
) -> None:
    if config.path not in header:
        observation.timestamp_issue = f"La colonne {config.path} est absente."
        return
    index = header.index(config.path)
    values = (row[index].strip() for row in rows)
    observation.data_timestamp, observation.timestamp_issue = _latest(values, config)
