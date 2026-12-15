"""Root command: global options and assembly of the sub-commands."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from vigie import __version__
from vigie.cli import (
    app_command,
    config_commands,
    demo_commands,
    incident_commands,
    monitoring_commands,
    output_commands,
    schema_commands,
    source_commands,
)
from vigie.cli.context import Options, options, stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import plain
from vigie.config.loader import DEFAULT_CONFIG_NAME
from vigie.engine import VigieEngine

app = typer.Typer(
    cls=FrenchGroup,
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
    subcommand_metavar="COMMANDE [ARGS]...",
    help="Vigie surveille vos sources de données : disponibilité, structure, volumétrie, "
    "fraîcheur et contenu.\n\nSurveiller. Détecter. Anticiper.",
)

_TEMPLATE = """\
# Configuration de Vigie. Référence : docs/configuration.md
version: 1

settings:
  database: {database}
  max_concurrent_checks: 5
  max_concurrent_per_host: 2
  default_timeout_seconds: 10
  max_response_size_mb: 10
  retention_days: 90

# Décommentez et adaptez cet exemple, puis lancez : vigie config import {name}
sources: []
#  - name: Catalogue produits
#    url: https://exemple.fr/api/produits
#    format: json
#    protocol: complet
#    interval_seconds: 1h
"""


def _version(requested: bool) -> None:
    if requested:
        stdout().print(f"Vigie {__version__}")
        raise typer.Exit


@app.callback()
def root(
    ctx: typer.Context,
    config: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="Fichier de configuration (vigie.yaml par défaut)."),
    ] = None,
    database: Annotated[
        Path | None, typer.Option("--database", help="Base SQLite à utiliser.")
    ] = None,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Afficher les logs détaillés.")
    ] = False,
    _show_version: Annotated[
        bool,
        typer.Option("--version", help="Afficher la version.", callback=_version, is_eager=True),
    ] = False,
) -> None:
    ctx.obj = Options(config, database, verbose)


@app.command(cls=FrenchCommand)
def init(ctx: typer.Context) -> None:
    """Créer le fichier de configuration et la base SQLite."""
    console, current = stdout(), options(ctx)
    path = current.config or Path(DEFAULT_CONFIG_NAME)
    if path.exists():
        console.print(f"Configuration existante conservée : {plain(str(path))}")
    else:
        database = (current.database or Path("data/vigie.db")).as_posix()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            _TEMPLATE.format(database=f'"{database}"', name=path.as_posix()), encoding="utf-8"
        )
        console.print(f"[ok]Configuration créée :[/] {plain(str(path))}")
    settings = Options(path, current.database, current.verbose).settings()
    existed = Path(settings.database).exists()
    VigieEngine.open(settings, create=True).database.close()
    state = "Base à jour" if existed else "[ok]Base créée[/]"
    console.print(f"{state} : {plain(settings.database)}")


app_command.register(app)
source_commands.register(app)
config_commands.register(app)
monitoring_commands.register(app)
schema_commands.register(app)
incident_commands.register(app)
output_commands.register(app)
demo_commands.register(app)
