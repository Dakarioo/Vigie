"""Vocabulary shared by the checks and the incident engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from vigie.models.config import RuleConfig
from vigie.models.enums import CheckStatus, IncidentCategory, Severity
from vigie.models.results import CheckVerdict


@dataclass(slots=True)
class Defect:
    """One problem. ``identity`` distinguishes the defects detected by the same rule."""

    identity: str
    severity: Severity
    title: str
    description: str
    recommendation: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RuleOutcome:
    """Result of a rule that could be evaluated.

    A rule that could not be evaluated is simply absent from the results: the absence of
    verification neither opens nor resolves an incident.
    """

    rule: str
    category: IncidentCategory
    open_after: int
    resolve_after: int
    defects: list[Defect] = field(default_factory=list)
    # Defects still observed but reported through another, grouped one.
    held: set[str] = field(default_factory=set)

    @classmethod
    def of(
        cls, rule: str, category: IncidentCategory, config: RuleConfig, *defects: Defect
    ) -> RuleOutcome:
        return cls(
            rule,
            category,
            config.consecutive_failures,
            config.consecutive_successes,
            list(defects),
        )


@dataclass(slots=True)
class CheckEvaluation:
    verdict: CheckVerdict
    rules: list[RuleOutcome] = field(default_factory=list)


def evaluation(
    check: IncidentCategory,
    status: CheckStatus,
    message: str,
    rules: list[RuleOutcome] | None = None,
    **details: Any,
) -> CheckEvaluation:
    verdict = CheckVerdict(
        check=check,
        status=status,
        message=message,
        details={key: value for key, value in details.items() if value is not None},
    )
    return CheckEvaluation(verdict, rules or [])
