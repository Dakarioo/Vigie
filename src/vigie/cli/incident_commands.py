"""Commands ``vigie incidents``."""

from __future__ import annotations

from typing import Annotated

import typer

from vigie.cli.context import opened, stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import incident_view, incidents_table
from vigie.cli.schema_commands import NoteOption
from vigie.models.enums import IncidentState
from vigie.storage.repository import Repository

incidents = typer.Typer(cls=FrenchGroup, no_args_is_help=True, help="Suivre les incidents.")
IncidentId = Annotated[int, typer.Argument(help="Numéro de l'incident.", metavar="INCIDENT_ID")]


def register(app: typer.Typer) -> None:
    app.add_typer(incidents, name="incidents")


@incidents.command("list", cls=FrenchCommand)
def list_incidents(
    ctx: typer.Context,
    source: Annotated[str | None, typer.Option("--source", help="Limiter à une source.")] = None,
    every: Annotated[bool, typer.Option("--all", help="Inclure les incidents résolus.")] = False,
    limit: Annotated[int, typer.Option("--limit", min=1, max=1000, help="Nombre maximal.")] = 50,
) -> None:
    """Lister les incidents ouverts et acquittés."""
    states = None if every else [IncidentState.OPEN, IncidentState.ACKNOWLEDGED]
    with opened(ctx) as engine:
        if source:
            engine.registry.get(source)
        with engine.database.read() as session:
            items = Repository(session).incidents(source, states=states, limit=limit)
    stdout().print(incidents_table(items) if items else "Aucun incident.")


@incidents.command("show", cls=FrenchCommand)
def show_incident(ctx: typer.Context, incident_id: IncidentId) -> None:
    """Afficher un incident, ses preuves et son historique."""
    with opened(ctx) as engine, engine.database.read() as session:
        item = Repository(session).incident(incident_id)
    stdout().print(incident_view(item))


@incidents.command("acknowledge", cls=FrenchCommand)
def acknowledge(ctx: typer.Context, incident_id: IncidentId, note: NoteOption = "") -> None:
    """Acquitter un incident. Il reste actif tant que le défaut est observé."""
    with opened(ctx) as engine:
        engine.acknowledge_incident(incident_id, note)
    stdout().print(f"[ok]Incident acquitté :[/] {incident_id}")


@incidents.command("resolve", cls=FrenchCommand)
def resolve(ctx: typer.Context, incident_id: IncidentId, note: NoteOption = "") -> None:
    """Clôturer un incident. Un nouveau s'ouvrira si le défaut est encore observé."""
    with opened(ctx) as engine:
        engine.close_incident(incident_id, note)
    stdout().print(f"[ok]Incident clôturé :[/] {incident_id}")
