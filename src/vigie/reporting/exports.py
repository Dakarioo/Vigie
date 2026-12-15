"""JSON and CSV exports. They contain results and structures, never response contents."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, Literal

from sqlalchemy.orm import Session

from vigie.models.results import CheckResult, Incident, SchemaMutation
from vigie.storage.repository import Repository
from vigie.utils.clock import to_iso

Dataset = Literal["checks", "metrics", "mutations", "incidents"]
EXPORT_VERSION = 1

_COLUMNS: dict[Dataset, tuple[str, ...]] = {
    "checks": (
        "run_id", "source_id", "trigger", "started_at", "finished_at", "outcome", "error",
        "message", "http_status", "not_modified", "latency_ms", "attempts", "content_state",
        "schema_fingerprint", "final_url",
    ),
    "metrics": ("run_id", "source_id", "started_at", "name", "value", "unit"),
    "mutations": (
        "id", "source_id", "detected_at", "reference", "kind", "field", "severity",
        "hypothesis", "previous", "current", "description", "recommendation",
    ),
    "incidents": (
        "id", "source_id", "rule", "category", "severity", "state", "title", "description",
        "first_detected_at", "last_observed_at", "occurrences", "acknowledged_at",
        "resolved_at", "recommendation",
    ),
}  # fmt: skip


def export_json(session: Session, source_id: str | None, since: datetime | None) -> str:
    """One document with every dataset."""
    repository = Repository(session)
    checks = repository.runs(source_id, since=since)
    document = {
        "export_version": EXPORT_VERSION,
        "source_id": source_id,
        "since": to_iso(since),
        "checks": [
            check.model_dump(
                mode="json", exclude={"recent_mutations", "baseline_mutations", "incident_changes"}
            )
            for check in checks
        ],
        "mutations": [
            mutation.model_dump(mode="json")
            for mutation in repository.mutations(source_id, since=since)
        ],
        "incidents": [
            incident.model_dump(mode="json")
            for incident in repository.incidents(source_id, since=since)
        ],
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def export_csv(
    session: Session, dataset: Dataset, source_id: str | None, since: datetime | None
) -> str:
    repository = Repository(session)
    items: Sequence[CheckResult | SchemaMutation | Incident]
    if dataset in ("checks", "metrics"):
        items = repository.runs(source_id, since=since)
    elif dataset == "mutations":
        items = repository.mutations(source_id, since=since)
    else:
        items = repository.incidents(source_id, since=since)
    return to_csv(dataset, items)


def to_csv(dataset: Dataset, items: Iterable[CheckResult | SchemaMutation | Incident]) -> str:
    """CSV of results that were already selected, so that a filter applies to the export."""
    rows: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, CheckResult):
            rows.append(item.model_dump())
        elif dataset == "metrics":
            context = {
                "run_id": item.run_id,
                "source_id": item.source_id,
                "started_at": item.started_at,
            }
            rows += [{**context, **metric.model_dump()} for metric in item.metrics]
        else:
            rows.append({**item.model_dump(), "attempts": len(item.attempts)})
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    columns = _COLUMNS[dataset]
    writer.writerow(columns)
    writer.writerows([[_cell(row.get(column)) for column in columns] for row in rows])
    return output.getvalue()


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return to_iso(value)
    if isinstance(value, dict | list):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        # Names chosen by a remote source must not become formulas in a spreadsheet.
        return f"'{value}"
    return value
