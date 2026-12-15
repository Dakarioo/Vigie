"""Commands ``vigie config``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from vigie.cli.context import opened, options, stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import plain
from vigie.config.loader import DEFAULT_CONFIG_NAME, load_config

config = typer.Typer(
    cls=FrenchGroup, no_args_is_help=True, help="Valider et importer une configuration YAML."
)
ConfigFile = Annotated[Path, typer.Argument(help="Fichier YAML.", metavar="FICHIER")]


def register(app: typer.Typer) -> None:
    app.add_typer(config, name="config")


@config.command("validate", cls=FrenchCommand)
def validate(file: ConfigFile) -> None:
    """Vérifier un fichier sans rien enregistrer."""
    content = load_config(file)
    stdout().print(
        f"[ok]Configuration valide :[/] {len(content.sources)} source(s), "
        f"{len(content.protocols)} protocole(s) personnalisé(s)."
    )


@config.command("import", cls=FrenchCommand)
def import_file(ctx: typer.Context, file: ConfigFile) -> None:
    """Créer ou mettre à jour les sources et protocoles déclarés. Rien n'est supprimé."""
    content = load_config(file)
    with opened(ctx) as engine:
        report = engine.registry.import_config(content)
    console = stdout()
    for label, items in (
        ("Protocoles enregistrés", report.protocols),
        ("Sources ajoutées", report.added),
        ("Sources modifiées", report.updated),
        ("Sources inchangées", report.unchanged),
    ):
        if items:
            console.print(f"{label} : {', '.join(items)}")
    active = options(ctx).config or Path(DEFAULT_CONFIG_NAME)
    if "settings" in content.model_fields_set and file.resolve() != active.resolve():
        console.print(
            f"[warning]La section settings de {plain(str(file))} n'est pas importée.[/] "
            f"Les réglages généraux viennent de {plain(str(active))}."
        )
