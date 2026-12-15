"""Volume: number of records against fixed limits and against a stable reference.

The reference is the median of the last accepted observations. An observation in breach
does not enter this window, so an abnormal drop remains visible as long as it lasts.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.collectors.observation import Observation
from vigie.models.config import VolumeCheckConfig
from vigie.models.enums import CheckStatus, IncidentCategory
from vigie.utils.text import format_percent

_RECOMMENDATION = (
    "Vérifier l'exhaustivité de la source. Si ce volume est normal, "
    "l'accepter avec « vigie volumes approve »."
)


@dataclass(frozen=True, slots=True)
class Variation:
    absolute: float
    percent: float | None  # None when the reference is zero


def compare_volume(value: float, reference: float) -> Variation:
    absolute = value - reference
    return Variation(absolute, None if reference == 0 else absolute * 100 / reference)


def measured_volume(config: VolumeCheckConfig, observation: Observation) -> int | None:
    if config.measure == "announced":
        return observation.announced_total
    return observation.record_count


def check_volume(
    config: VolumeCheckConfig, observation: Observation, window: list[int]
) -> CheckEvaluation:
    category = IncidentCategory.VOLUME
    value = measured_volume(config, observation)
    if value is None:
        reason = observation.message or (
            "Total non annoncé par la source."
            if config.measure == "announced"
            else "Nombre d'enregistrements inconnu. Précisez parsing.records_path."
        )
        return evaluation(category, CheckStatus.NOT_EVALUABLE, reason)

    label = "annoncés" if config.measure == "announced" else "reçus"
    reference = float(median(window)) if window else None
    variation = compare_volume(value, reference) if reference is not None else None
    rules: list[RuleOutcome] = []
    problems: list[str] = []

    def apply(rule: str, title: str, failure: str | None) -> None:
        defects = []
        if failure:
            problems.append(failure)
            evidence = {
                "records": value,
                "reference": reference,
                "change_percent": round(variation.percent, 2)
                if variation and variation.percent is not None
                else None,
            }
            defects = [
                Defect("records", config.severity, title, failure, _RECOMMENDATION, evidence)
            ]
        rules.append(RuleOutcome.of(rule, category, config, *defects))

    if config.min_records is not None:
        failure = f"{value} enregistrements {label}, minimum attendu : {config.min_records}."
        apply(
            "volume.minimum", "Volume trop faible", failure if value < config.min_records else None
        )
    if config.max_records is not None:
        failure = f"{value} enregistrements {label}, maximum attendu : {config.max_records}."
        apply(
            "volume.maximum", "Volume trop élevé", failure if value > config.max_records else None
        )
    if variation is not None and reference is not None:
        percent = variation.percent
        change = f"{value} enregistrements {label} pour une référence de {reference:g}"
        if config.max_decrease_percent is not None:
            # From a zero reference, no decrease is possible: the rule is satisfied.
            breach = percent is not None and -percent > config.max_decrease_percent
            apply(
                "volume.decrease",
                "Baisse anormale du volume",
                f"{change}, soit une baisse de {format_percent(-percent)}."
                if breach and percent is not None
                else None,
            )
        if config.max_increase_percent is not None and percent is not None:
            breach = percent > config.max_increase_percent
            apply(
                "volume.increase",
                "Hausse anormale du volume",
                f"{change}, soit une hausse de {format_percent(percent)}." if breach else None,
            )

    details = {
        "received": observation.record_count,
        "announced_total": observation.announced_total,
        "reference": reference,
        "change": variation.absolute if variation else None,
        "change_percent": round(variation.percent, 2)
        if variation and variation.percent is not None
        else None,
    }
    if problems:
        return evaluation(category, CheckStatus.FAILED, " ".join(problems), rules, **details)
    message = f"{value} enregistrements {label}"
    if reference is None:
        message += ", première mesure de référence."
    elif variation is not None and variation.percent is None:
        message += f", référence nulle ({variation.absolute:+g})."
    elif variation is not None:
        message += (
            f" ({format_percent(variation.percent, signed=True)} par rapport à la référence)."
        )
    return evaluation(category, CheckStatus.OK, message, rules, **details)
