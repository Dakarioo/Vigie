"""Facts extracted from a payload, before any rule is applied."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from vigie.models.enums import ErrorKind
from vigie.models.results import SchemaSnapshot


class ContentError(Exception):
    """The payload cannot be used as data."""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


@dataclass(slots=True)
class Observation:
    raw_hash: str | None = None
    normalized_hash: str | None = None
    error: ErrorKind | None = None
    message: str = ""
    snapshot: SchemaSnapshot | None = None
    schema_issue: str | None = None
    record_count: int | None = None
    records_path: str | None = None
    announced_total: int | None = None
    column_count: int | None = None
    malformed_rows: int = 0
    data_timestamp: datetime | None = None
    timestamp_issue: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.error is None

    @property
    def empty(self) -> bool:
        """Valid but without any record: it must never become a schema reference."""
        return self.record_count == 0 or (self.snapshot is not None and not self.snapshot.fields)
