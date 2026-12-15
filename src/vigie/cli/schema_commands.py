"""Commands ``vigie schemas`` and ``vigie volumes``."""

from __future__ import annotations

from typing import Annotated

import typer

from vigie.cli.context import EXIT_ANOMALY, opened, stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import mutations_table, plain, snapshot_table, table
from vigie.cli.source_commands import SourceId
from vigie.errors import NotFoundError
from vigie.reporting.labels import ORIGINS, format_date, format_number
from vigie.storage.repository import Repository

schemas = typer.Typer(
    cls=FrenchGroup, no_args_is_help=True, help="Consulter et approuver les structures observées."
)
volumes = typer.Typer(cls=FrenchGroup, no_args_is_help=True, help="Gérer les volumes de référence.")
NoteOption = Annotated[str, typer.Option("--note", help="Justification conservée.")]


def register(app: typer.Typer) -> None:
    app.add_typer(schemas, name="schemas")
    app.add_typer(volumes, name="volumes")


@schemas.command("list", cls=FrenchCommand)
def list_schemas(ctx: typer.Context, source_id: SourceId) -> None:
    """Lister les structures observées et les références successives."""
    with opened(ctx) as engine:
        engine.registry.get(source_id)
        with engine.database.read() as session:
            repository = Repository(session)
            versions, baselines = repository.versions(source_id), repository.baselines(source_id)
    active = next((item for item in baselines if item.superseded_at is None), None)
    seen = table(
        "Structures observées", "Version", "Empreinte", "Champs", "Première observation",
        "Dernière observation", "Observations", "Référence",
    )  # fmt: skip
    for item in versions:
        seen.add_row(
            str(item.id),
            item.fingerprint[:16],
            str(len(item.snapshot.fields)),
            format_date(item.first_seen_at),
            format_date(item.last_seen_at),
            str(item.observations),
            "oui" if active and active.fingerprint == item.fingerprint else "",
        )
    references = table("Références", "Origine", "Empreinte", "Depuis", "Remplacée le", "Note")
    for baseline in baselines:
        references.add_row(
            ORIGINS[baseline.origin],
            baseline.fingerprint[:16],
            format_date(baseline.approved_at),
            format_date(baseline.superseded_at) if baseline.superseded_at else "",
            plain(baseline.note),
        )
    stdout().print(seen, references)


@schemas.command("show", cls=FrenchCommand)
def show_schema(
    ctx: typer.Context,
    source_id: SourceId,
    version: Annotated[
        int | None,
        typer.Option("--version-id", help="Version observée. Référence active par défaut."),
    ] = None,
) -> None:
    """Afficher les champs d'une structure."""
    with opened(ctx) as engine:
        engine.registry.get(source_id)
        with engine.database.read() as session:
            repository = Repository(session)
            if version is None:
                found, title = repository.active_baseline(source_id), "Référence active"
            else:
                found = next((i for i in repository.versions(source_id) if i.id == version), None)
                title = f"Version {version}"
    if found is None:
        raise NotFoundError("Aucune structure correspondante pour cette source.")
    stdout().print(snapshot_table(found.snapshot, f"{title}, empreinte {found.fingerprint[:16]}"))


@schemas.command("diff", cls=FrenchCommand)
def diff_schema(ctx: typer.Context, source_id: SourceId) -> None:
    """Comparer la dernière observation à la référence. Code de sortie 1 en cas d'écart."""
    with opened(ctx) as engine:
        baseline, snapshot, mutations = engine.compare_with_baseline(source_id)
    console = stdout()
    console.print(
        f"Référence {ORIGINS[baseline.origin].lower()} {baseline.fingerprint[:16]}, "
        f"observation {snapshot.fingerprint[:16]}."
    )
    if not mutations:
        console.print("[ok]Aucun écart avec la référence.[/]")
        return
    console.print(mutations_table(mutations, f"{len(mutations)} écart(s)"))
    console.print(f"Pour accepter cette structure : vigie schemas approve {plain(source_id)}")
    raise typer.Exit(EXIT_ANOMALY)


@schemas.command("approve", cls=FrenchCommand)
def approve_schema(
    ctx: typer.Context,
    source_id: SourceId,
    version: Annotated[
        int | None,
        typer.Option("--version-id", help="Version à approuver. Dernière observation par défaut."),
    ] = None,
    note: NoteOption = "",
) -> None:
    """Faire d'une structure observée la nouvelle référence."""
    with opened(ctx) as engine:
        baseline, changes = engine.approve_schema(source_id, version_id=version, note=note)
    stdout().print(
        f"[ok]Nouvelle référence approuvée :[/] {baseline.fingerprint[:16]}. "
        f"{len(changes)} incident(s) résolu(s)."
    )


@volumes.command("approve", cls=FrenchCommand)
def approve_volume(ctx: typer.Context, source_id: SourceId) -> None:
    """Accepter le dernier volume observé comme nouvelle référence."""
    with opened(ctx) as engine:
        value, changes = engine.approve_volume(source_id)
    stdout().print(
        f"[ok]Nouveau volume de référence :[/] {format_number(value)}. "
        f"{len(changes)} incident(s) résolu(s)."
    )
