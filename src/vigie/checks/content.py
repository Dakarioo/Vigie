"""Content: usability of the payload, and changes between two observations.

A change is information, not an incident. An unchanged content only raises an incident when
a maximum duration has been configured.
"""

from __future__ import annotations

from datetime import datetime

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.collectors.observation import Observation
from vigie.models.config import ContentCheckConfig
from vigie.models.enums import CheckStatus, ContentState, ErrorKind, IncidentCategory, Severity
from vigie.utils.clock import to_iso
from vigie.utils.durations import format_duration

VALID_RULE = "content.valid"
UNCHANGED_RULE = "content.unchanged"

_TITLES = {
    ErrorKind.UNEXPECTED_FORMAT: "Format inattendu",
    ErrorKind.UNREADABLE: "Contenu illisible",
    ErrorKind.TOO_LARGE: "Réponse trop volumineuse",
}
_MESSAGES = {
    ContentState.FIRST_OBSERVATION: "Première observation du contenu.",
    ContentState.UNCHANGED: "Contenu identique à la dernière observation.",
    ContentState.DATA_CHANGED: "Les données ont changé, la structure est identique.",
    ContentState.STRUCTURE_CHANGED: "La structure des données a changé.",
}


def content_state(
    current_hash: str | None,
    previous_hash: str | None,
    current_schema: str | None,
    previous_schema: str | None,
) -> ContentState | None:
    if current_hash is None:
        return None
    if previous_hash is None:
        return ContentState.FIRST_OBSERVATION
    if current_hash == previous_hash:
        return ContentState.UNCHANGED
    if current_schema and previous_schema and current_schema != previous_schema:
        return ContentState.STRUCTURE_CHANGED
    return ContentState.DATA_CHANGED


def check_content(
    config: ContentCheckConfig,
    observation: Observation,
    state: ContentState | None,
    unchanged_since: datetime | None,
    now: datetime,
) -> CheckEvaluation:
    category = IncidentCategory.CONTENT
    if observation.error is not None:
        defect = Defect(
            identity="invalid",
            severity=Severity.HIGH,
            title=_TITLES.get(observation.error, "Contenu invalide"),
            description=observation.message,
            recommendation="Suspendre l'ingestion de cette source et examiner la réponse reçue.",
            evidence={"error": observation.error.value},
        )
        return evaluation(
            category,
            CheckStatus.FAILED,
            observation.message,
            [RuleOutcome.of(VALID_RULE, category, config, defect)],
        )
    rules = [RuleOutcome.of(VALID_RULE, category, config)]
    if state is None:
        return evaluation(
            category, CheckStatus.NOT_EVALUABLE, "Aucun contenu à comparer (HEAD).", rules
        )
    message = " ".join([_MESSAGES[state], *observation.notes])
    details = {
        "state": state.value,
        "unchanged_since": to_iso(unchanged_since),
        "malformed_rows": observation.malformed_rows or None,
    }
    status = CheckStatus.WARNING if observation.malformed_rows else CheckStatus.OK
    limit = config.unchanged_alert_after_seconds
    if limit is not None:
        unchanged = (now - unchanged_since).total_seconds() if unchanged_since else 0.0
        defects = []
        if state is ContentState.UNCHANGED and unchanged > limit:
            status = CheckStatus.WARNING
            message = (
                f"Contenu identique depuis {format_duration(unchanged)} : "
                "absence potentielle d'actualisation."
            )
            defects = [
                Defect(
                    identity="unchanged",
                    severity=Severity.MEDIUM,
                    title="Contenu inchangé",
                    description=message,
                    recommendation="Vérifier que la source est toujours alimentée.",
                    evidence={"unchanged_seconds": round(unchanged), "threshold_seconds": limit},
                )
            ]
        rules.append(RuleOutcome.of(UNCHANGED_RULE, category, config, *defects))
    return evaluation(category, status, message, rules, **details)
