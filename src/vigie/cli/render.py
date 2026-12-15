"""Rich rendering. Remote texts go through ``remote`` and can never be read as markup."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime

from rich.console import Group, RenderableType
from rich.markup import escape
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from vigie.models.enums import CheckStatus, IncidentState, Outcome, Severity
from vigie.models.results import (
    CheckResult,
    Incident,
    MonitoringSummary,
    PeriodSummary,
    SchemaMutation,
    SchemaSnapshot,
)
from vigie.mutations.schema_diff import type_label
from vigie.reporting.labels import (
    CATEGORIES,
    CONTENT_STATES,
    ERRORS,
    INCIDENT_EVENTS,
    INCIDENT_STATES,
    OUTCOMES,
    SEVERITIES,
    STATUSES,
    TRIGGERS,
    format_date,
    format_ms,
    format_number,
    format_ratio,
)
from vigie.reporting.markdown import percentile_label
from vigie.sources.registry import RegisteredSource
from vigie.utils.durations import format_duration
from vigie.utils.text import clean

_OUTCOME_STYLES = {
    Outcome.AVAILABLE: "ok",
    Outcome.AVAILABLE_INVALID: "warning",
    Outcome.UNAVAILABLE: "failure",
    Outcome.NOT_PERFORMED: "muted",
    Outcome.UNKNOWN: "muted",
}
_STATUS_STYLES = {
    CheckStatus.OK: "ok",
    CheckStatus.WARNING: "warning",
    CheckStatus.FAILED: "failure",
    CheckStatus.NOT_EVALUABLE: "muted",
}
_SEVERITY_STYLES = {
    Severity.INFO: "muted",
    Severity.LOW: "accent",
    Severity.MEDIUM: "warning",
    Severity.HIGH: "failure",
    Severity.CRITICAL: "bold failure",
}
_STATE_STYLES = {
    IncidentState.OPEN: "failure",
    IncidentState.ACKNOWLEDGED: "warning",
    IncidentState.RESOLVED: "ok",
}


def remote(value: object, style: str = "") -> Text:
    return Text(clean(value), style=style)


def outcome_text(outcome: Outcome) -> Text:
    return Text(OUTCOMES[outcome], style=_OUTCOME_STYLES[outcome])


def severity_text(severity: Severity) -> Text:
    return Text(SEVERITIES[severity], style=_SEVERITY_STYLES[severity])


def table(title: str | None, *columns: str) -> Table:
    result = Table(title=title, title_justify="left", title_style="bold", header_style="accent")
    for column in columns:
        result.add_column(column, overflow="fold")
    return result


def _facts(rows: Iterable[tuple[str, object]]) -> Table:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="accent", no_wrap=True)
    grid.add_column(overflow="fold")
    for label, value in rows:
        grid.add_row(label, value if isinstance(value, Text) else remote(value))
    return grid


def sources_table(sources: list[RegisteredSource]) -> Table:
    result = table("Sources", "Identifiant", "Nom", "Format", "Protocole", "Fréquence", "État")
    for source in sources:
        config = source.effective
        result.add_row(
            config.id,
            remote(config.name),
            config.format.value,
            config.protocol or "aucun",
            format_duration(config.interval_seconds),
            Text("Active", "ok") if config.enabled else Text("Inactive", "muted"),
        )
    return result


def status_table(
    sources: list[RegisteredSource],
    latest: dict[str, CheckResult],
    active: dict[str, int],
) -> Table:
    result = table(
        "État des sources", "Source", "Dernier résultat", "Réponse", "Vérifiée le", "Incidents"
    )
    for source in sources:
        check = latest.get(source.config.id)
        count = active.get(source.config.id, 0)
        result.add_row(
            remote(source.config.id if source.config.enabled else f"{source.config.id} (inactive)"),
            outcome_text(check.outcome) if check else Text("Jamais vérifiée", "muted"),
            format_ms(check.latency_ms) if check and check.latency_ms is not None else "",
            format_date(check.started_at) if check else "",
            Text(str(count), "failure" if count else "ok"),
        )
    return result


def check_view(result: CheckResult) -> RenderableType:
    """Complete result of one verification."""
    head = Text.assemble((clean(result.source_name), "bold"), "  ", outcome_text(result.outcome))
    details = []
    if result.http_status:
        details.append(f"HTTP {result.http_status}")
    if result.latency_ms is not None:
        details.append(format_ms(result.latency_ms))
    if result.content_state:
        details.append(CONTENT_STATES[result.content_state].lower())
    if details:
        head.append("  " + ", ".join(details), style="muted")
    parts: list[RenderableType] = [head]
    if result.error:
        parts.append(_indent(remote(f"{ERRORS[result.error]} : {result.message}", "failure")))
    grid = Table.grid(padding=(0, 2))
    for verdict in result.checks:
        grid.add_row(
            CATEGORIES[verdict.check],
            Text(STATUSES[verdict.status], _STATUS_STYLES[verdict.status]),
            remote(verdict.message),
        )
    if result.checks:
        parts.append(_indent(grid))
    if result.baseline_mutations:
        parts.append(
            _indent(mutations_table(result.baseline_mutations, "Écarts avec la référence"))
        )
    for change in result.incident_changes:
        if change.action:
            parts.append(
                _indent(
                    Text.assemble(
                        (f"Incident {change.incident_id} ", "bold"),
                        f"{INCIDENT_EVENTS[change.action].lower()} : ",
                        remote(change.title),
                    )
                )
            )
    return Group(*parts)


def _indent(item: RenderableType) -> Padding:
    return Padding(item, (0, 0, 0, 2))


def result_line(result: CheckResult) -> str:
    """Single line for log-friendly output."""
    fields = [
        f"{result.finished_at:%Y-%m-%dT%H:%M:%SZ}",
        result.source_id,
        OUTCOMES[result.outcome],
    ]
    if result.http_status:
        fields.append(f"HTTP {result.http_status}")
    if result.latency_ms is not None:
        fields.append(format_ms(result.latency_ms))
    if result.message:
        fields.append(clean(result.message))
    for change in result.incident_changes:
        if change.action:
            fields.append(
                f"incident {change.incident_id} {INCIDENT_EVENTS[change.action].lower()} : "
                f"{clean(change.title)}"
            )
    return " | ".join(fields)


def mutations_table(mutations: list[SchemaMutation], title: str) -> Table:
    result = table(title, "Champ", "Gravité", "Constat", "Recommandation")
    for mutation in sorted(mutations, key=lambda item: -item.severity.rank):
        result.add_row(
            remote(mutation.field),
            severity_text(mutation.severity),
            remote(mutation.description),
            remote(mutation.recommendation),
        )
    return result


def snapshot_table(snapshot: SchemaSnapshot, title: str) -> Table:
    result = table(title, "Champ", "Types", "Présence", "Valeurs nulles", "Observations")
    for item in snapshot.fields:
        suffix = " (inféré)" if item.inferred and item.types else ""
        result.add_row(
            remote(item.path),
            type_label(item.types) + suffix,
            format_ratio(item.presence_ratio),
            format_ratio(item.null_ratio) if item.present else "",
            str(item.observations),
        )
    return result


def history_table(results: list[CheckResult]) -> Table:
    result = table(
        "Dernières vérifications", "Date", "Résultat", "HTTP", "Réponse", "Volume", "Origine",
        "Détail",
    )  # fmt: skip
    for check in results:
        records = check.metric("record_count")
        detail = check.message or (
            CONTENT_STATES[check.content_state] if check.content_state else ""
        )
        result.add_row(
            format_date(check.started_at),
            outcome_text(check.outcome),
            str(check.http_status or ""),
            format_ms(check.latency_ms) if check.latency_ms is not None else "",
            format_number(records) if records is not None else "",
            TRIGGERS[check.trigger],
            remote(detail),
        )
    return result


def summary_view(summary: MonitoringSummary) -> RenderableType:
    latency = summary.latency
    rows: list[tuple[str, object]] = [
        ("Période", f"{format_date(summary.start)} au {format_date(summary.end)}"),
        (
            "Vérifications",
            f"{summary.checks}, dont {summary.evaluable} évaluables et "
            f"{summary.unavailable} en échec",
        ),
        (
            "Disponibilité observée",
            f"{format_ratio(summary.availability)} ({summary.reachable}/{summary.evaluable})",
        ),
        ("Contenus invalides", summary.available_invalid),
        ("Réussites après nouvelle tentative", summary.recovered_after_retry),
        (
            "Latence",
            f"moyenne {format_ms(latency.mean_ms)}, médiane {format_ms(latency.median_ms)}, "
            f"de {format_ms(latency.min_ms)} à {format_ms(latency.max_ms)} "
            f"({latency.count} mesures)"
            if latency.count
            else "aucune mesure",
        ),
    ]
    if latency.count:
        rows += [
            ("P95", percentile_label(latency.p95_ms, latency.p95_reliable, 20)),
            ("P99", percentile_label(latency.p99_ms, latency.p99_reliable, 100)),
        ]
    rows += [
        (
            "Volume",
            f"{format_number(summary.volume.first)} puis {format_number(summary.volume.last)} "
            "enregistrements"
            if summary.volume.count
            else "aucune mesure",
        ),
        ("Changements de structure", summary.mutations),
        ("Écarts avec la référence", summary.active_baseline_mutations),
        (
            "Incidents",
            f"{summary.incidents_opened} sur la période, {summary.incidents_active} actifs",
        ),
    ]
    for downtime in summary.downtimes:
        end = format_date(downtime.recovered_at) if downtime.recovered_at else "en cours"
        rows.append(
            (
                "Indisponibilité",
                f"{format_date(downtime.started_at)}, rétablissement : {end}, "
                f"durée observée {format_duration(downtime.observed_seconds)}, "
                f"maximale {format_duration(downtime.maximum_seconds)}",
            )
        )
    for gap in summary.gaps:
        rows.append(
            (
                "Sans observation",
                f"{format_date(gap.started_at)} au {format_date(gap.ended_at)} "
                f"({gap.missed_checks} vérification(s) manquée(s))",
            )
        )
    return _facts(rows)


def periods_table(periods: list[PeriodSummary]) -> Table:
    result = table(
        "Évolution (UTC)", "Début", "Vérifications", "Disponibilité", "Médiane", "P95", "Volume"
    )
    for period in periods:
        if not period.checks:
            result.add_row(
                f"{period.start:%d/%m/%Y %H:%M}",
                Text("aucune observation", "muted"),
                "",
                "",
                "",
                "",
            )
            continue
        result.add_row(
            f"{period.start:%d/%m/%Y %H:%M}",
            str(period.checks),
            format_ratio(period.availability),
            format_ms(period.latency.median_ms),
            format_ms(period.latency.p95_ms),
            format_number(period.volume.last),
        )
    return result


def incidents_table(incidents: list[Incident]) -> Table:
    result = table(
        "Incidents", "N°", "Source", "Catégorie", "Gravité", "État", "Occurrences",
        "Dernière observation", "Titre",
    )  # fmt: skip
    for incident in incidents:
        result.add_row(
            str(incident.id),
            incident.source_id,
            CATEGORIES[incident.category],
            severity_text(incident.severity),
            Text(INCIDENT_STATES[incident.state], _STATE_STYLES[incident.state]),
            str(incident.occurrences),
            format_date(incident.last_observed_at),
            remote(incident.title),
        )
    return result


def incident_view(incident: Incident) -> RenderableType:
    facts = _facts(
        [
            ("Source", incident.source_id),
            ("Règle", incident.rule),
            ("Catégorie", CATEGORIES[incident.category]),
            ("Gravité", severity_text(incident.severity)),
            ("État", Text(INCIDENT_STATES[incident.state], _STATE_STYLES[incident.state])),
            ("Première détection", format_date(incident.first_detected_at)),
            ("Dernière observation", format_date(incident.last_observed_at)),
            ("Occurrences", incident.occurrences),
            ("Description", incident.description),
            ("Recommandation", incident.recommendation),
            *[
                (
                    f"Preuve : {key}",
                    json.dumps(value, ensure_ascii=False)
                    if isinstance(value, dict | list)
                    else value,
                )
                for key, value in incident.evidence.items()
                if value not in (None, {}, [])
            ],
        ]
    )
    events = table("Historique", "Date", "Événement", "État", "Note")
    for event in incident.events:
        events.add_row(
            format_date(event.occurred_at),
            INCIDENT_EVENTS[event.kind],
            INCIDENT_STATES[event.to_state],
            remote(event.note),
        )
    return Group(
        Text(f"Incident {incident.id} : {clean(incident.title)}", style="bold"), facts, events
    )


def relative(moment: datetime | None, now: datetime) -> str:
    if moment is None:
        return ""
    seconds = (moment - now).total_seconds()
    return "imminente" if seconds <= 0 else f"dans {format_duration(seconds)}"


def plain(text: str) -> str:
    """Escape a text inserted in a string that contains Rich markup."""
    return escape(clean(text))
