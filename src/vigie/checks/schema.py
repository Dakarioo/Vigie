"""Schema: gaps between the observed structure and the approved reference."""

from __future__ import annotations

from vigie.checks.base import CheckEvaluation, Defect, RuleOutcome, evaluation
from vigie.collectors.observation import Observation
from vigie.models.config import SchemaCheckConfig
from vigie.models.enums import CheckStatus, IncidentCategory, MutationKind, Severity
from vigie.models.results import SchemaMutation

RULE = "schema.drift"
GROUPED = "grouped"

TITLES = {
    MutationKind.FIELD_ADDED: "Champ ajouté",
    MutationKind.FIELD_REMOVED: "Champ supprimé",
    MutationKind.FIELD_DISCOVERED: "Champ observé pour la première fois",
    MutationKind.TYPE_ADDED: "Type supplémentaire",
    MutationKind.TYPE_REMOVED: "Type disparu",
    MutationKind.TYPE_CHANGED: "Type modifié",
    MutationKind.STRUCTURE_CHANGED: "Structure modifiée",
    MutationKind.NULLABILITY_CHANGED: "Valeurs nulles",
    MutationKind.PRESENCE_CHANGED: "Présence modifiée",
    MutationKind.COLUMN_ORDER_CHANGED: "Ordre des colonnes modifié",
    MutationKind.RENAME_SUSPECTED: "Renommage possible",
    MutationKind.FORMAT_CHANGED: "Format modifié",
}


def check_schema(
    config: SchemaCheckConfig,
    observation: Observation,
    mutations: list[SchemaMutation] | None,
    held: set[str] | None = None,
) -> CheckEvaluation:
    """``mutations`` is None when no reference is available yet.

    ``held`` contains the earlier gaps on which this observation is not conclusive.
    """
    category = IncidentCategory.SCHEMA
    if observation.snapshot is None:
        reason = observation.schema_issue or observation.message or "Structure non observée."
        return evaluation(category, CheckStatus.NOT_EVALUABLE, reason)
    if mutations is None:
        message = (
            "Aucun enregistrement : la référence initiale attend une réponse non vide."
            if observation.empty or not observation.valid
            else "Référence initiale créée."
        )
        status = CheckStatus.NOT_EVALUABLE if observation.empty else CheckStatus.OK
        return evaluation(category, status, message)

    relevant = [
        mutation
        for mutation in mutations
        if mutation.severity.rank >= config.incident_min_severity.rank
    ]
    rule = RuleOutcome.of(RULE, category, config)
    rule.held = set(held or ())
    if len(relevant) > config.max_individual_incidents:
        rule.defects = [_grouped(relevant)]
        rule.held |= {mutation.identity for mutation in relevant}
    else:
        rule.defects = [_defect(mutation) for mutation in relevant]

    if not mutations:
        return evaluation(category, CheckStatus.OK, "Structure conforme à la référence.", [rule])
    worst = max((mutation.severity for mutation in mutations), key=lambda item: item.rank)
    status = CheckStatus.OK
    if relevant:
        failed = worst.rank >= Severity.HIGH.rank
        status = CheckStatus.FAILED if failed else CheckStatus.WARNING
    return evaluation(
        category,
        status,
        f"{len(mutations)} écart(s) avec la référence, dont {len(relevant)} à traiter.",
        [rule],
        mutations=len(mutations),
        worst_severity=worst.value,
    )


def _defect(mutation: SchemaMutation) -> Defect:
    return Defect(
        identity=mutation.identity,
        severity=mutation.severity,
        title=f"{TITLES[mutation.kind]} : {mutation.field}",
        description=f"{mutation.description} {mutation.potential_impact}",
        recommendation=mutation.recommendation,
        evidence={
            "kind": mutation.kind.value,
            "field": mutation.field,
            "previous": mutation.previous,
            "current": mutation.current,
        },
    )


def _grouped(mutations: list[SchemaMutation]) -> Defect:
    worst = max(mutations, key=lambda mutation: mutation.severity.rank)
    return Defect(
        identity=GROUPED,
        severity=worst.severity,
        title=f"Modification étendue du schéma : {len(mutations)} écarts",
        description="La structure observée s'éloigne fortement de la référence approuvée.",
        recommendation="Consulter « vigie schemas diff » avant toute nouvelle ingestion.",
        evidence={"mutations": [mutation.identity for mutation in mutations[:50]]},
    )
