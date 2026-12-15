"""Freshness: age of the data according to a date provided by the source itself."""

from __future__ import annotations

from datetime import datetime, timedelta

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.collectors.observation import Observation
from vigie.models.config import FreshnessCheckConfig
from vigie.models.enums import CheckStatus, FreshnessMethod, IncidentCategory, Severity
from vigie.utils.clock import to_iso
from vigie.utils.durations import format_duration

RULE = "freshness.age"
CLOCK_TOLERANCE = timedelta(minutes=5)


def data_age(observation: Observation, now: datetime) -> float | None:
    """Age in seconds, or None when no plausible date is known."""
    moment = observation.data_timestamp
    if moment is None or moment > now + CLOCK_TOLERANCE:
        return None
    return max(0.0, (now - moment).total_seconds())


def check_freshness(
    config: FreshnessCheckConfig, observation: Observation, now: datetime
) -> CheckEvaluation:
    category = IncidentCategory.FRESHNESS
    moment = observation.data_timestamp
    if moment is None:
        reason = (
            observation.timestamp_issue or observation.message or "Aucune date fiable disponible."
        )
        return evaluation(category, CheckStatus.NOT_EVALUABLE, reason)
    age = data_age(observation, now)
    if age is None:
        return evaluation(
            category,
            CheckStatus.NOT_EVALUABLE,
            "La date fournie est dans le futur : l'ancienneté ne peut pas être calculée.",
            data_timestamp=to_iso(moment),
        )
    origin = (
        "date de modification HTTP"
        if config.method is FreshnessMethod.HTTP_HEADER
        else f"date des données ({config.path})"
    )
    details = {"data_timestamp": to_iso(moment), "origin": origin, "age_seconds": round(age)}
    message = f"Données âgées de {format_duration(age)}, selon la {origin}."
    if config.warning_age_seconds is None and config.critical_age_seconds is None:
        return evaluation(category, CheckStatus.OK, f"{message} Aucun seuil configuré.", **details)
    if config.critical_age_seconds is not None and age > config.critical_age_seconds:
        limit, severity, status = config.critical_age_seconds, Severity.HIGH, CheckStatus.FAILED
    elif config.warning_age_seconds is not None and age > config.warning_age_seconds:
        limit, severity = config.warning_age_seconds, Severity.MEDIUM
        status = CheckStatus.WARNING
    else:
        return evaluation(
            category, CheckStatus.OK, message, [RuleOutcome.of(RULE, category, config)], **details
        )
    message = f"{message} Seuil dépassé : {format_duration(limit)}."
    defect = Defect(
        identity="stale",
        severity=severity,
        title="Données anciennes",
        description=message,
        recommendation="Vérifier que la source est toujours alimentée avant usage.",
        evidence={**details, "threshold_seconds": limit},
    )
    rules = [RuleOutcome.of(RULE, category, config, defect)]
    return evaluation(category, status, message, rules, **details)
