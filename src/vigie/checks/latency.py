"""Latency: fixed thresholds, with a number of consecutive breaches before an incident."""

from __future__ import annotations

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.models.config import LatencyCheckConfig
from vigie.models.enums import CheckStatus, IncidentCategory, Severity

RULE = "latency.threshold"


def check_latency(config: LatencyCheckConfig, latency_ms: float | None) -> CheckEvaluation:
    category = IncidentCategory.LATENCY
    if latency_ms is None:
        return evaluation(
            category, CheckStatus.NOT_EVALUABLE, "Aucune réponse complète : durée inconnue."
        )
    if config.critical_ms is not None and latency_ms > config.critical_ms:
        limit, severity, status = config.critical_ms, Severity.HIGH, CheckStatus.FAILED
        label = "critique"
    elif config.warning_ms is not None and latency_ms > config.warning_ms:
        limit, severity, status = config.warning_ms, Severity.MEDIUM, CheckStatus.WARNING
        label = "d'avertissement"
    else:
        return evaluation(
            category,
            CheckStatus.OK,
            f"Réponse en {latency_ms:.0f} ms.",
            [RuleOutcome.of(RULE, category, config)],
        )
    message = f"Réponse en {latency_ms:.0f} ms, au-delà du seuil {label} de {limit} ms."
    defect = Defect(
        identity="latency",
        severity=severity,
        title="Temps de réponse dégradé",
        description=message,
        recommendation="Comparer avec l'historique et adapter les délais des traitements.",
        evidence={"latency_ms": round(latency_ms, 1), "threshold_ms": limit},
    )
    return evaluation(category, status, message, [RuleOutcome.of(RULE, category, config, defect)])
