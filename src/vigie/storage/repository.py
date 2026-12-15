"""Reading and writing of monitoring results. Every method runs in the given session."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from vigie.errors import NotFoundError
from vigie.models.enums import BaselineOrigin, IncidentState
from vigie.models.results import (
    CheckResult,
    Incident,
    IncidentEvent,
    Metric,
    MonitoringGap,
    SchemaBaseline,
    SchemaMutation,
    SchemaSnapshot,
    SchemaVersion,
)
from vigie.storage.tables import (
    CheckRunRow,
    IncidentRow,
    MetricRow,
    MonitoringGapRow,
    MonitorSessionRow,
    SchemaBaselineRow,
    SchemaChangeRow,
    SchemaVersionRow,
    SourceRow,
    SourceStateRow,
)


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # Sources and engine state

    def require_source(self, source_id: str) -> SourceRow:
        row = self.session.get(SourceRow, source_id)
        if row is None:
            raise NotFoundError(f"La source « {source_id} » n'existe pas.")
        return row

    def state(self, source_id: str) -> SourceStateRow:
        self.require_source(source_id)
        row = self.session.get(SourceStateRow, source_id)
        if row is None:
            row = SourceStateRow(source_id=source_id, volume_window=[])
            self.session.add(row)
        return row

    # Verifications

    def add_run(self, result: CheckResult, schema_version_id: int | None) -> None:
        self.session.add(
            CheckRunRow(
                id=result.run_id,
                source_id=result.source_id,
                trigger=result.trigger.value,
                started_at=result.started_at,
                finished_at=result.finished_at,
                outcome=result.outcome.value,
                error=result.error.value if result.error else None,
                message=result.message,
                http_status=result.http_status,
                not_modified=result.not_modified,
                final_url=result.final_url,
                recovered=result.recovered_after_retry,
                attempts=[attempt.model_dump(mode="json") for attempt in result.attempts],
                content_state=result.content_state.value if result.content_state else None,
                schema_version_id=schema_version_id,
                checks=[verdict.model_dump(mode="json") for verdict in result.checks],
                metrics=[
                    MetricRow(name=metric.name, value=metric.value, unit=metric.unit)
                    for metric in result.metrics
                ],
            )
        )
        self.session.flush()

    def runs(
        self,
        source_id: str | None = None,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
    ) -> list[CheckResult]:
        """Most recent verifications first."""
        query = (
            select(CheckRunRow, SourceRow.name)
            .join(SourceRow)
            .options(selectinload(CheckRunRow.metrics), selectinload(CheckRunRow.schema_version))
            .order_by(CheckRunRow.started_at.desc(), CheckRunRow.id.desc())
        )
        if source_id:
            query = query.where(CheckRunRow.source_id == source_id)
        if since:
            query = query.where(CheckRunRow.started_at >= since)
        if until:
            query = query.where(CheckRunRow.started_at < until)
        if limit:
            query = query.limit(limit)
        return [to_result(row, name) for row, name in self.session.execute(query)]

    def latest_runs(self) -> dict[str, CheckResult]:
        """Last verification of every source."""
        latest = (
            select(CheckRunRow.id)
            .where(CheckRunRow.source_id == SourceRow.id)
            .order_by(CheckRunRow.started_at.desc(), CheckRunRow.id.desc())
            .limit(1)
            .correlate(SourceRow)
            .scalar_subquery()
        )
        query = (
            select(CheckRunRow, SourceRow.name)
            .join(SourceRow)
            .where(CheckRunRow.id.in_(select(latest).select_from(SourceRow)))
            .options(selectinload(CheckRunRow.metrics), selectinload(CheckRunRow.schema_version))
        )
        return {row.source_id: to_result(row, name) for row, name in self.session.execute(query)}

    # Schemas

    def record_version(
        self, source_id: str, snapshot: SchemaSnapshot, now: datetime
    ) -> SchemaVersionRow:
        row = self.session.scalar(
            select(SchemaVersionRow).filter_by(
                source_id=source_id, fingerprint=snapshot.fingerprint
            )
        )
        if row is None:
            row = SchemaVersionRow(
                source_id=source_id,
                fingerprint=snapshot.fingerprint,
                first_seen_at=now,
                observations=0,
            )
            self.session.add(row)
        row.last_seen_at = now
        row.observations += 1
        row.snapshot = snapshot.model_dump(mode="json")
        self.session.flush()
        return row

    def versions(self, source_id: str) -> list[SchemaVersion]:
        rows = self.session.scalars(
            select(SchemaVersionRow)
            .filter_by(source_id=source_id)
            .order_by(SchemaVersionRow.last_seen_at.desc(), SchemaVersionRow.id.desc())
        )
        return [SchemaVersion.model_validate(row) for row in rows]

    def active_baseline(self, source_id: str) -> SchemaBaseline | None:
        row = self._active_baseline_row(source_id)
        return SchemaBaseline.model_validate(row) if row else None

    def _active_baseline_row(self, source_id: str) -> SchemaBaselineRow | None:
        return self.session.scalar(
            select(SchemaBaselineRow)
            .filter_by(source_id=source_id)
            .where(SchemaBaselineRow.superseded_at.is_(None))
        )

    def baselines(self, source_id: str) -> list[SchemaBaseline]:
        rows = self.session.scalars(
            select(SchemaBaselineRow)
            .filter_by(source_id=source_id)
            .order_by(SchemaBaselineRow.id.desc())
        )
        return [SchemaBaseline.model_validate(row) for row in rows]

    def set_baseline(
        self,
        source_id: str,
        snapshot: SchemaSnapshot,
        origin: BaselineOrigin,
        now: datetime,
        note: str = "",
    ) -> SchemaBaseline:
        """Activate a reference. The previous one is kept in the history."""
        previous = self._active_baseline_row(source_id)
        if previous is not None:
            previous.superseded_at = now
            self.session.flush()
        row = SchemaBaselineRow(
            source_id=source_id,
            fingerprint=snapshot.fingerprint,
            origin=origin.value,
            approved_at=now,
            note=note,
            snapshot=snapshot.model_dump(mode="json"),
        )
        self.session.add(row)
        self.session.flush()
        return SchemaBaseline.model_validate(row)

    # Mutations

    def add_mutations(self, mutations: list[SchemaMutation], run_id: str) -> None:
        """Record the changes observed since the previous valid observation."""
        for mutation in mutations:
            row = _mutation_row(mutation, run_id, active=False)
            self.session.add(row)
            self.session.flush()
            mutation.id = row.id

    def active_mutations(self, source_id: str) -> list[SchemaChangeRow]:
        return list(
            self.session.scalars(
                select(SchemaChangeRow)
                .filter_by(source_id=source_id, active=True)
                .order_by(SchemaChangeRow.id)
            )
        )

    def sync_baseline_mutations(
        self,
        source_id: str,
        mutations: list[SchemaMutation],
        held: set[str],
        run_id: str | None,
        now: datetime,
    ) -> None:
        """Keep one active row per gap with the reference, instead of one per verification."""
        active = {row.identity: row for row in self.active_mutations(source_id)}
        for mutation in mutations:
            row = active.pop(mutation.identity, None)
            if row is None:
                row = _mutation_row(mutation, run_id, active=True)
                self.session.add(row)
                self.session.flush()
            else:
                mutation.detected_at = row.detected_at
                row.last_seen_at, row.severity = now, mutation.severity.value
                row.payload = _mutation_payload(mutation)
            mutation.id = row.id
        for identity, row in active.items():
            if identity not in held:
                row.active = False
        self.session.flush()

    def mutations(
        self,
        source_id: str | None = None,
        *,
        reference: str | None = None,
        active_only: bool = False,
        since: datetime | None = None,
        limit: int | None = None,
    ) -> list[SchemaMutation]:
        query = select(SchemaChangeRow).order_by(SchemaChangeRow.id.desc())
        if source_id:
            query = query.filter_by(source_id=source_id)
        if reference:
            query = query.filter_by(reference=reference)
        if active_only:
            query = query.filter_by(active=True)
        if since:
            query = query.where(SchemaChangeRow.detected_at >= since)
        if limit:
            query = query.limit(limit)
        return [to_mutation(row) for row in self.session.scalars(query)]

    # Incidents

    def incidents(
        self,
        source_id: str | None = None,
        *,
        states: list[IncidentState] | None = None,
        since: datetime | None = None,
        limit: int | None = None,
    ) -> list[Incident]:
        query = (
            select(IncidentRow)
            .options(selectinload(IncidentRow.events))
            .order_by(IncidentRow.id.desc())
        )
        if source_id:
            query = query.filter_by(source_id=source_id)
        if states:
            query = query.where(IncidentRow.state.in_([state.value for state in states]))
        if since:
            query = query.where(IncidentRow.last_observed_at >= since)
        if limit:
            query = query.limit(limit)
        return [to_incident(row) for row in self.session.scalars(query)]

    def incident(self, incident_id: int) -> Incident:
        row = self.session.get(IncidentRow, incident_id)
        if row is None:
            raise NotFoundError(f"L'incident {incident_id} n'existe pas.")
        return to_incident(row)

    # Periods without observation

    def add_gap(self, gap: MonitoringGap) -> None:
        self.session.add(MonitoringGapRow(**gap.model_dump()))

    def gaps(
        self, source_id: str, since: datetime | None = None, until: datetime | None = None
    ) -> list[MonitoringGap]:
        query = (
            select(MonitoringGapRow)
            .filter_by(source_id=source_id)
            .order_by(MonitoringGapRow.started_at)
        )
        if since:
            query = query.where(MonitoringGapRow.ended_at >= since)
        if until:
            query = query.where(MonitoringGapRow.started_at < until)
        return [
            MonitoringGap(
                source_id=row.source_id,
                started_at=row.started_at,
                ended_at=row.ended_at,
                missed_checks=row.missed_checks,
            )
            for row in self.session.scalars(query)
        ]

    # Retention

    def purge(self, before: datetime) -> dict[str, int]:
        """Delete old results. References, active gaps and open incidents are always kept."""
        protected = select(SourceStateRow.schema_version_id).where(
            SourceStateRow.schema_version_id.is_not(None)
        )
        statements: dict[str, Any] = {
            "check_runs": delete(CheckRunRow).where(CheckRunRow.started_at < before),
            "schema_changes": delete(SchemaChangeRow).where(
                SchemaChangeRow.last_seen_at < before, SchemaChangeRow.active.is_(False)
            ),
            "incidents": delete(IncidentRow).where(
                IncidentRow.state == IncidentState.RESOLVED.value,
                IncidentRow.resolved_at < before,
            ),
            "monitoring_gaps": delete(MonitoringGapRow).where(MonitoringGapRow.ended_at < before),
            "monitor_sessions": delete(MonitorSessionRow).where(
                MonitorSessionRow.active.is_(False), MonitorSessionRow.stopped_at < before
            ),
            "schema_versions": delete(SchemaVersionRow).where(
                SchemaVersionRow.last_seen_at < before, SchemaVersionRow.id.not_in(protected)
            ),
        }
        return {
            name: self.session.execute(
                statement, execution_options={"synchronize_session": False}
            ).rowcount
            for name, statement in statements.items()
        }


def to_incident(row: IncidentRow) -> Incident:
    values = {name: getattr(row, name) for name in Incident.model_fields if name != "events"}
    return Incident(**values, events=[IncidentEvent.model_validate(event) for event in row.events])


def to_mutation(row: SchemaChangeRow) -> SchemaMutation:
    return SchemaMutation.model_validate(
        {
            **row.payload,
            "id": row.id,
            "source_id": row.source_id,
            "detected_at": row.detected_at,
            "last_seen_at": row.last_seen_at,
            "active": row.active,
        }
    )


def _mutation_payload(mutation: SchemaMutation) -> dict[str, Any]:
    return mutation.model_dump(
        mode="json", exclude={"id", "source_id", "detected_at", "last_seen_at", "active"}
    )


def _mutation_row(mutation: SchemaMutation, run_id: str | None, *, active: bool) -> SchemaChangeRow:
    return SchemaChangeRow(
        source_id=mutation.source_id,
        run_id=run_id,
        reference=mutation.reference,
        identity=mutation.identity,
        kind=mutation.kind.value,
        field=mutation.field,
        severity=mutation.severity.value,
        detected_at=mutation.detected_at,
        last_seen_at=mutation.detected_at,
        active=active,
        payload=_mutation_payload(mutation),
    )


def to_result(row: CheckRunRow, source_name: str) -> CheckResult:
    metrics = [Metric.model_validate(metric) for metric in row.metrics]
    return CheckResult.model_validate(
        {
            "run_id": row.id,
            "source_id": row.source_id,
            "source_name": source_name,
            "trigger": row.trigger,
            "started_at": row.started_at,
            "finished_at": row.finished_at,
            "outcome": row.outcome,
            "error": row.error,
            "message": row.message,
            "http_status": row.http_status,
            "not_modified": row.not_modified,
            "latency_ms": next((m.value for m in metrics if m.name == "latency_ms"), None),
            "final_url": row.final_url,
            "attempts": row.attempts,
            "content_state": row.content_state,
            "schema_fingerprint": row.schema_version.fingerprint if row.schema_version else None,
            "checks": row.checks,
            "metrics": metrics,
        }
    )
