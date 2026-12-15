"""Availability: did the source answer with an accepted status?"""

from __future__ import annotations

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.collectors.http import CollectionResult
from vigie.models.config import AvailabilityCheckConfig
from vigie.models.enums import CheckStatus, ErrorKind, IncidentCategory, Outcome

RULE = "availability.reachable"

_NOT_PERFORMED = frozenset(
    {
        ErrorKind.CONFIGURATION,
        ErrorKind.BLOCKED_DESTINATION,
        ErrorKind.OVERLAP,
        ErrorKind.DEFERRED,
        ErrorKind.INTERRUPTED,
    }
)
_INVALID_CONTENT = frozenset(
    {ErrorKind.TOO_LARGE, ErrorKind.UNREADABLE, ErrorKind.UNEXPECTED_FORMAT}
)


def outcome_for(error: ErrorKind | None) -> Outcome:
    if error is None:
        return Outcome.AVAILABLE
    if error in _NOT_PERFORMED:
        return Outcome.NOT_PERFORMED
    if error in _INVALID_CONTENT:
        return Outcome.AVAILABLE_INVALID
    if error is ErrorKind.BLOCKED_REDIRECT:
        # The source answered, but Vigie refuses to check the final destination.
        return Outcome.UNKNOWN
    return Outcome.UNAVAILABLE


def check_availability(
    config: AvailabilityCheckConfig, collection: CollectionResult
) -> CheckEvaluation:
    category = IncidentCategory.AVAILABILITY
    outcome = outcome_for(collection.error)
    attempts = len(collection.attempts)
    if not outcome.evaluable:
        return evaluation(category, CheckStatus.NOT_EVALUABLE, collection.message)
    if outcome.reachable:
        rules = [RuleOutcome.of(RULE, category, config)]
        failed = [attempt.error.value for attempt in collection.attempts if attempt.error]
        if collection.payload and failed:
            return evaluation(
                category,
                CheckStatus.WARNING,
                f"Source disponible après {attempts} tentatives.",
                rules,
                failed_attempts=failed,
            )
        return evaluation(category, CheckStatus.OK, "Source disponible.", rules)
    defect = Defect(
        identity="unreachable",
        severity=config.severity,
        title="Source indisponible",
        description=collection.message,
        recommendation="Vérifier l'état du service et suspendre les traitements qui en dépendent.",
        evidence={
            "error": collection.error.value if collection.error else None,
            "http_status": collection.http_status,
            "attempts": attempts,
        },
    )
    return evaluation(
        category,
        CheckStatus.FAILED,
        collection.message,
        [RuleOutcome.of(RULE, category, config, defect)],
        attempts=attempts,
    )
