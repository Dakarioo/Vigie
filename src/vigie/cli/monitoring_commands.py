"""Commands ``check``, ``watch``, ``status`` and ``history``."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated, Literal

import typer

from vigie.analytics.history import aggregate, summarize
from vigie.cli.context import (
    EXIT_ANOMALY,
    EXIT_USAGE,
    opened,
    options,
    period_start,
    stderr,
    stdout,
)
from vigie.cli.french import FrenchCommand
from vigie.cli.render import check_view, history_table, periods_table, status_table, summary_view
from vigie.cli.source_commands import SourceId
from vigie.cli.watch import watch_sources
from vigie.engine import VigieEngine
from vigie.models.enums import IncidentState
from vigie.models.results import CheckResult
from vigie.storage.repository import Repository
from vigie.utils.clock import utc_now
from vigie.utils.logs import configure_logging

ACTIVE = [IncidentState.OPEN, IncidentState.ACKNOWLEDGED]
PeriodOption = Annotated[
    str, typer.Option("--period", help="Période analysée : 12h, 7d, 30d.", metavar="DURÉE")
]


def register(app: typer.Typer) -> None:
    app.command("check", cls=FrenchCommand)(check)
    app.command("watch", cls=FrenchCommand)(watch)
    app.command("status", cls=FrenchCommand)(status)
    app.command("history", cls=FrenchCommand)(history)


def check(
    ctx: typer.Context,
    source_id: Annotated[
        str | None, typer.Argument(help="Identifiant de la source.", metavar="SOURCE_ID")
    ] = None,
    every: Annotated[bool, typer.Option("--all", help="Vérifier toutes les sources.")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Afficher le résultat en JSON.")] = False,
) -> None:
    """Vérifier une source, ou toutes. Code de sortie 1 si une anomalie est constatée."""
    if every == (source_id is not None):
        stderr().print("[failure]Indiquez soit une source, soit --all.[/]")
        raise typer.Exit(EXIT_USAGE)
    current = options(ctx)
    settings = current.settings()
    configure_logging(settings.log_file, settings.log_level, current.verbose)

    async def execute() -> list[CheckResult]:
        async with VigieEngine.open(settings) as engine:
            if source_id is None:
                return await engine.check_all()
            return [await engine.check_source(source_id)]

    if as_json:
        results = asyncio.run(execute())
        typer.echo(
            json.dumps([item.model_dump(mode="json") for item in results], ensure_ascii=False)
        )
    else:
        with stderr().status("Vérification en cours"):
            results = asyncio.run(execute())
        if not results:
            stdout().print("Aucune source active à vérifier.")
        for result in results:
            stdout().print(check_view(result))
    if any(not result.healthy for result in results):
        raise typer.Exit(EXIT_ANOMALY)


def watch(
    ctx: typer.Context,
    simple: Annotated[
        bool, typer.Option("--simple", help="Une ligne par vérification, adaptée aux logs.")
    ] = False,
) -> None:
    """Surveiller en continu les sources actives, jusqu'à Ctrl+C."""
    current = options(ctx)
    settings = current.settings()
    configure_logging(settings.log_file, settings.log_level, current.verbose)
    asyncio.run(watch_sources(settings, simple=simple))


def status(ctx: typer.Context) -> None:
    """Afficher le dernier état connu de chaque source."""
    with opened(ctx) as engine:
        sources = engine.registry.all()
        with engine.database.read() as session:
            repository = Repository(session)
            latest = repository.latest_runs()
            incidents = repository.incidents(states=ACTIVE)
    if not sources:
        stdout().print("Aucune source. Ajoutez-en une avec « vigie sources add ».")
        return
    counts: dict[str, int] = {}
    for incident in incidents:
        counts[incident.source_id] = counts.get(incident.source_id, 0) + 1
    stdout().print(status_table(sources, latest, counts))


def history(
    ctx: typer.Context,
    source_id: SourceId,
    period: PeriodOption = "7d",
    by: Annotated[
        Literal["hour", "day", "week"] | None,
        typer.Option("--by", help="Regrouper par heure, jour ou semaine."),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=0, max=1000, help="Nombre de vérifications affichées.")
    ] = 20,
) -> None:
    """Afficher les indicateurs et l'historique d'une source."""
    start, end = period_start(period), utc_now()
    with opened(ctx) as engine:
        source = engine.registry.get(source_id).effective
        with engine.database.read() as session:
            summary = summarize(session, source, start, end)
            periods = aggregate(session, source, start, end, by) if by else []
            runs = Repository(session).runs(source_id, since=start, limit=limit) if limit else []
    console = stdout()
    console.print(summary_view(summary))
    if periods:
        console.print(periods_table(periods))
    if runs:
        console.print(history_table(runs))
