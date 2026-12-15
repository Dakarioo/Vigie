"""Markdown report of one source."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from vigie.analytics.history import Bucket, aggregate, summarize
from vigie.models.config import SourceConfig
from vigie.models.enums import IncidentState
from vigie.models.results import (
    Incident,
    MonitoringSummary,
    PeriodSummary,
    SchemaBaseline,
    SchemaMutation,
)
from vigie.reporting.labels import (
    CATEGORIES,
    INCIDENT_STATES,
    ORIGINS,
    SEVERITIES,
    format_date,
    format_ms,
    format_number,
    format_ratio,
)
from vigie.security.secrets import redact_url
from vigie.storage.repository import Repository
from vigie.utils.durations import format_duration
from vigie.utils.text import clean


def _cell(value: object) -> str:
    """Neutralize the characters able to break a table or to inject markup."""
    text = clean(value)
    for char in "\\`*_[]<>|":
        text = text.replace(char, f"\\{char}")
    return text


def _table(header: Iterable[str], rows: Iterable[Iterable[object]]) -> list[str]:
    columns = list(header)
    lines = [f"| {' | '.join(columns)} |", f"|{' --- |' * len(columns)}"]
    lines += [f"| {' | '.join(_cell(value) for value in row)} |" for row in rows]
    return [*lines, ""]


def percentile_label(value: float | None, reliable: bool, minimum: int) -> str:
    if value is None or reliable:
        return format_ms(value)
    return f"{format_ms(value)} (indicatif, moins de {minimum} mesures)"


def build_report(session: Session, source: SourceConfig, start: datetime, end: datetime) -> str:
    """Report of a source over a period, with a step adapted to its length."""
    by: Bucket = "day"
    if end - start <= timedelta(days=2):
        by = "hour"
    elif end - start > timedelta(days=60):
        by = "week"
    repository = Repository(session)
    return render_report(
        source,
        summarize(session, source, start, end),
        aggregate(session, source, start, end, by),
        repository.active_baseline(source.id),
        repository.mutations(source.id, active_only=True),
        repository.incidents(source.id, since=start),
    )


def render_report(
    source: SourceConfig,
    summary: MonitoringSummary,
    periods: list[PeriodSummary],
    baseline: SchemaBaseline | None,
    gaps_with_baseline: list[SchemaMutation],
    incidents: list[Incident],
) -> str:
    latency, volume = summary.latency, summary.volume
    lines = [
        f"# Rapport de surveillance : {_cell(source.name)}",
        "",
        f"Période : du {format_date(summary.start)} au {format_date(summary.end)}.",
        "",
        f"Source : `{redact_url(source.url)}` ({source.format.value}), vérifiée toutes les "
        f"{format_duration(source.interval_seconds)}.",
        "",
        "## Indicateurs",
        "",
        *_table(
            ("Indicateur", "Valeur"),
            [
                ("Vérifications", summary.checks),
                ("Vérifications évaluables", summary.evaluable),
                ("Vérifications non évaluables", summary.not_evaluable),
                ("Disponibilité observée", format_ratio(summary.availability)),
                ("Réponses au contenu invalide", summary.available_invalid),
                ("Réussites après nouvelle tentative", summary.recovered_after_retry),
                ("Mesures de latence", latency.count),
                ("Latence moyenne", format_ms(latency.mean_ms)),
                ("Latence médiane", format_ms(latency.median_ms)),
                ("Latence P95", percentile_label(latency.p95_ms, latency.p95_reliable, 20)),
                ("Latence P99", percentile_label(latency.p99_ms, latency.p99_reliable, 100)),
                (
                    "Volume, première et dernière mesure",
                    f"{format_number(volume.first)} et {format_number(volume.last)}",
                ),
                ("Changements de structure", summary.mutations),
                ("Écarts actuels avec la référence", summary.active_baseline_mutations),
                ("Incidents ouverts sur la période", summary.incidents_opened),
                ("Incidents non résolus", summary.incidents_active),
            ],
        ),
        "La disponibilité est calculée par sondage : elle décrit les vérifications effectuées, "
        "pas l'état de la source entre deux vérifications.",
        "",
        "## Évolution",
        "",
        *_table(
            ("Début (UTC)", "Vérifications", "Disponibilité", "Médiane", "Volume final"),
            [
                (
                    f"{period.start:%d/%m/%Y %H:%M}",
                    period.checks or "aucune observation",
                    format_ratio(period.availability),
                    format_ms(period.latency.median_ms),
                    format_number(period.volume.last),
                )
                for period in periods
            ],
        ),
    ]
    if summary.downtimes:
        lines += [
            "## Indisponibilités observées",
            "",
            "La durée réelle se situe entre la durée observée et la durée maximale.",
            "",
            *_table(
                ("Premier échec", "Rétablissement", "Échecs", "Durée observée", "Durée maximale"),
                [
                    (
                        format_date(item.started_at),
                        format_date(item.recovered_at) if item.recovered_at else "en cours",
                        item.failed_checks,
                        format_duration(item.observed_seconds),
                        format_duration(item.maximum_seconds),
                    )
                    for item in summary.downtimes
                ],
            ),
        ]
    if summary.gaps:
        lines += [
            "## Périodes sans observation",
            "",
            *_table(
                ("Début", "Fin", "Vérifications manquées"),
                [
                    (format_date(gap.started_at), format_date(gap.ended_at), gap.missed_checks)
                    for gap in summary.gaps
                ],
            ),
        ]
    lines += ["## Structure", ""]
    if baseline is None:
        lines += ["Aucune référence de structure n'est enregistrée.", ""]
    else:
        lines += [
            f"Référence {ORIGINS[baseline.origin].lower()} du {format_date(baseline.approved_at)}, "
            f"empreinte `{baseline.fingerprint[:16]}`.",
            "",
        ]
        if gaps_with_baseline:
            lines += _table(
                ("Champ", "Gravité", "Écart", "Recommandation"),
                [
                    (item.field, SEVERITIES[item.severity], item.description, item.recommendation)
                    for item in gaps_with_baseline
                ],
            )
        else:
            lines += ["Aucun écart avec la référence.", ""]
    lines += ["## Incidents", ""]
    if incidents:
        lines += _table(
            ("N°", "Catégorie", "Gravité", "État", "Première détection", "Titre"),
            [
                (
                    item.id,
                    CATEGORIES[item.category],
                    SEVERITIES[item.severity],
                    INCIDENT_STATES[item.state]
                    + (f" le {item.resolved_at:%d/%m/%Y}" if item.resolved_at else ""),
                    format_date(item.first_detected_at),
                    item.title,
                )
                for item in sorted(
                    incidents, key=lambda item: (item.state is IncidentState.RESOLVED, -item.id)
                )
            ],
        )
    else:
        lines += ["Aucun incident sur la période.", ""]
    return "\n".join(lines)
