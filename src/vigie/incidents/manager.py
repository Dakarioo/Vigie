"""Apply rule outcomes to the stored incidents, within the caller's transaction."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from vigie.checks.base import Defect, RuleOutcome
from vigie.errors import ConflictError, NotFoundError
from vigie.incidents.lifecycle import Counters, Decision, decide
from vigie.models.enums import IncidentEventKind, IncidentState, Severity
from vigie.models.results import IncidentChange
from vigie.storage.tables import IncidentEventRow, IncidentRow, RuleStateRow
from vigie.utils.logs import log_event

logger = logging.getLogger("vigie.incidents")


class IncidentManager:
    def __init__(self, session: Session, now: datetime) -> None:
        self._session = session
        self._now = now

    def apply(self, source_id: str, outcomes: list[RuleOutcome]) -> list[IncidentChange]:
        changes: list[IncidentChange] = []
        for outcome in outcomes:
            changes.extend(self._apply_rule(source_id, outcome))
        return changes

    def _apply_rule(self, source_id: str, outcome: RuleOutcome) -> list[IncidentChange]:
        active = {row.identity: row for row in self._active(source_id, outcome.rule)}
        states = {
            row.identity: row
            for row in self._session.scalars(
                select(RuleStateRow).filter_by(source_id=source_id, rule=outcome.rule)
            )
        }
        failing = {defect.identity: defect for defect in outcome.defects}
        changes: list[IncidentChange] = []
        for identity in dict.fromkeys([*failing, *active, *states]):
            if identity in outcome.held and identity not in failing:
                continue
            incident, state = active.get(identity), states.get(identity)
            counters, decision = decide(
                Counters(state.failures, state.successes, state.first_failure_at)
                if state
                else Counters(),
                failing=identity in failing,
                active=incident is not None,
                open_after=outcome.open_after,
                resolve_after=outcome.resolve_after,
                now=self._now,
            )
            if decision is Decision.OPEN:
                changes.append(self._open(source_id, outcome, failing[identity], counters))
            elif incident is not None and decision is Decision.UPDATE:
                changes.append(self._update(incident, failing[identity]))
            elif incident is not None and decision is Decision.RESOLVE:
                note = "La règle est de nouveau respectée."
                changes.append(self._resolve(incident, note))
            still_active = incident is not None and decision is not Decision.RESOLVE
            pending = counters.failures > 0 or still_active
            self._store(source_id, outcome.rule, identity, state, counters, pending)
        return changes

    def _store(
        self,
        source_id: str,
        rule: str,
        identity: str,
        state: RuleStateRow | None,
        counters: Counters,
        pending: bool,
    ) -> None:
        if not pending:
            if state is not None:
                self._session.delete(state)
            return
        if state is None:
            state = RuleStateRow(source_id=source_id, rule=rule, identity=identity)
            self._session.add(state)
        state.failures, state.successes = counters.failures, counters.successes
        state.first_failure_at = counters.first_failure_at or self._now

    def _active(self, source_id: str, rule: str) -> list[IncidentRow]:
        return list(
            self._session.scalars(
                select(IncidentRow)
                .filter_by(source_id=source_id, rule=rule)
                .where(IncidentRow.state != IncidentState.RESOLVED)
            )
        )

    def _open(
        self, source_id: str, outcome: RuleOutcome, defect: Defect, counters: Counters
    ) -> IncidentChange:
        row = IncidentRow(
            source_id=source_id,
            rule=outcome.rule,
            identity=defect.identity,
            category=outcome.category.value,
            severity=defect.severity.value,
            title=defect.title,
            description=defect.description,
            recommendation=defect.recommendation,
            state=IncidentState.OPEN.value,
            first_detected_at=counters.first_failure_at or self._now,
            last_observed_at=self._now,
            occurrences=counters.failures,
            evidence=defect.evidence,
        )
        self._event(row, IncidentEventKind.OPENED, None, IncidentState.OPEN)
        self._session.add(row)
        self._session.flush()
        return self._change(row, IncidentEventKind.OPENED)

    def _update(self, row: IncidentRow, defect: Defect) -> IncidentChange:
        previous = Severity(row.severity)
        row.last_observed_at = self._now
        row.occurrences += 1
        row.severity = defect.severity.value
        row.title, row.description = defect.title, defect.description
        row.recommendation, row.evidence = defect.recommendation, defect.evidence
        if defect.severity is previous:
            return self._change(row, None)
        state = IncidentState(row.state)
        worse = defect.severity.rank > previous.rank
        # An acknowledgement covers the known severity, not a later aggravation.
        target = IncidentState.OPEN if worse else state
        row.state = target.value
        reopened = state is not target
        if reopened:
            row.acknowledged_at = None
        kind = IncidentEventKind.REOPENED if reopened else IncidentEventKind.SEVERITY_CHANGED
        note = f"Gravité : {previous.value} puis {defect.severity.value}."
        self._event(row, kind, state, target, note)
        return self._change(row, kind)

    def _resolve(self, row: IncidentRow, note: str) -> IncidentChange:
        previous = IncidentState(row.state)
        row.state, row.resolved_at = IncidentState.RESOLVED.value, self._now
        self._event(row, IncidentEventKind.RESOLVED, previous, IncidentState.RESOLVED, note)
        self._session.flush()
        return self._change(row, IncidentEventKind.RESOLVED)

    def _change(self, row: IncidentRow, action: IncidentEventKind | None) -> IncidentChange:
        if action is not None:
            log_event(
                logger,
                logging.INFO if action is IncidentEventKind.RESOLVED else logging.WARNING,
                f"incident.{action.value}",
                incident_id=row.id,
                source_id=row.source_id,
                rule=row.rule,
                severity=row.severity,
            )
        return IncidentChange(
            incident_id=row.id, action=action, severity=Severity(row.severity), title=row.title
        )

    def _event(
        self,
        row: IncidentRow,
        kind: IncidentEventKind,
        before: IncidentState | None,
        after: IncidentState,
        note: str = "",
    ) -> None:
        row.events.append(
            IncidentEventRow(
                kind=kind.value,
                occurred_at=self._now,
                from_state=before.value if before else None,
                to_state=after.value,
                note=note,
            )
        )

    # Operations requested by the user.

    def acknowledge(self, incident_id: int, note: str = "") -> IncidentRow:
        row = self._get(incident_id)
        if row.state != IncidentState.OPEN:
            label = "déjà acquitté" if row.state == IncidentState.ACKNOWLEDGED else "déjà résolu"
            raise ConflictError(f"L'incident {incident_id} est {label}.")
        row.state, row.acknowledged_at = IncidentState.ACKNOWLEDGED.value, self._now
        self._event(
            row,
            IncidentEventKind.ACKNOWLEDGED,
            IncidentState.OPEN,
            IncidentState.ACKNOWLEDGED,
            note,
        )
        return row

    def close(self, incident_id: int, note: str = "") -> IncidentRow:
        """Manual resolution. The incident opens again if the defect is still observed."""
        row = self._get(incident_id)
        if row.state == IncidentState.RESOLVED:
            raise ConflictError(f"L'incident {incident_id} est déjà résolu.")
        self._resolve(row, note or "Clôture manuelle.")
        state = self._session.get(RuleStateRow, (row.source_id, row.rule, row.identity))
        if state is not None:
            self._session.delete(state)
        return row

    def resolve_missing(
        self, source_id: str, rule: str, remaining: set[str], note: str
    ) -> list[IncidentChange]:
        """Resolve the incidents of a rule whose defect is no longer in ``remaining``."""
        changes = []
        for row in self._active(source_id, rule):
            if row.identity not in remaining:
                changes.append(self._resolve(row, note))
        for state in self._session.scalars(
            select(RuleStateRow).filter_by(source_id=source_id, rule=rule)
        ):
            if state.identity not in remaining:
                self._session.delete(state)
        return changes

    def _get(self, incident_id: int) -> IncidentRow:
        row = self._session.get(IncidentRow, incident_id)
        if row is None:
            raise NotFoundError(f"L'incident {incident_id} n'existe pas.")
        return row
