"""Commands ``report``, ``export`` and ``purge``."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal

import typer

from vigie.analytics.history import aggregate, summarize
from vigie.cli.context import opened, period_start, stderr, stdout
from vigie.cli.french import FrenchCommand
from vigie.cli.monitoring_commands import PeriodOption
from vigie.cli.render import plain
from vigie.cli.source_commands import SourceId
from vigie.errors import StorageError
from vigie.reporting.exports import Dataset, export_csv, export_json
from vigie.reporting.markdown import render_report
from vigie.storage.repository import Repository
from vigie.utils.clock import utc_now

OutputOption = Annotated[
    Path | None,
    typer.Option("--output", "-o", help="Fichier à créer. Sortie standard par défaut."),
]


def register(app: typer.Typer) -> None:
    app.command("report", cls=FrenchCommand)(report)
    app.command("export", cls=FrenchCommand)(export)
    app.command("purge", cls=FrenchCommand)(purge)


def _write(content: str, output: Path | None) -> None:
    if output is None:
        typer.echo(content, nl=False)
        return
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8", newline="\n")
    except OSError:
        raise StorageError(f"Le fichier {output} ne peut pas être écrit.") from None
    stderr().print(f"[ok]Fichier créé :[/] {plain(str(output))}")


def report(
    ctx: typer.Context,
    source_id: SourceId,
    period: PeriodOption = "7d",
    output: OutputOption = None,
) -> None:
    """Produire le rapport Markdown d'une source."""
    start, end = period_start(period), utc_now()
    by: Literal["hour", "day", "week"] = "day"
    if end - start <= timedelta(days=2):
        by = "hour"
    elif end - start > timedelta(days=60):
        by = "week"
    with opened(ctx) as engine:
        source = engine.registry.get(source_id).effective
        with engine.database.read() as session:
            repository = Repository(session)
            content = render_report(
                source,
                summarize(session, source, start, end),
                aggregate(session, source, start, end, by),
                repository.active_baseline(source_id),
                repository.mutations(source_id, active_only=True),
                repository.incidents(source_id, since=start),
            )
    _write(content, output)


def export(
    ctx: typer.Context,
    file_format: Annotated[
        Literal["json", "csv"], typer.Option("--format", help="Format du fichier.")
    ] = "json",
    dataset: Annotated[
        Dataset, typer.Option("--dataset", help="Données exportées en CSV.")
    ] = "checks",
    source: Annotated[str | None, typer.Option("--source", help="Limiter à une source.")] = None,
    period: Annotated[
        str | None, typer.Option("--period", help="Limiter à une période : 7d, 30d.")
    ] = None,
    output: OutputOption = None,
) -> None:
    """Exporter l'historique. Le JSON contient tout, le CSV un jeu de données à la fois."""
    since = period_start(period) if period else None
    with opened(ctx) as engine:
        if source:
            engine.registry.get(source)
        with engine.database.read() as session:
            content = (
                export_json(session, source, since)
                if file_format == "json"
                else export_csv(session, dataset, source, since)
            )
    _write(content, output)


def purge(
    ctx: typer.Context,
    compact: Annotated[
        bool, typer.Option("--compact", help="Réduire aussi la taille du fichier SQLite.")
    ] = False,
) -> None:
    """Supprimer les résultats plus anciens que la durée de conservation."""
    with opened(ctx) as engine:
        deleted = engine.purge()
        if compact:
            engine.database.compact()
        days = engine.settings.retention_days
    stdout().print(
        f"Conservation : {days} jours. Supprimés : {deleted['check_runs']} vérification(s), "
        f"{deleted['incidents']} incident(s) résolu(s), {deleted['schema_changes']} mutation(s)."
    )
