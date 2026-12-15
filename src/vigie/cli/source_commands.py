"""Commands ``vigie sources`` and ``vigie protocols``."""

from __future__ import annotations

from typing import Annotated, Any

import typer
import yaml
from pydantic import ValidationError

from vigie.cli.context import opened, stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import plain, sources_table, table
from vigie.config.messages import describe_errors
from vigie.errors import ConfigurationError
from vigie.models.config import SourceConfig
from vigie.models.enums import DataFormat
from vigie.protocols.presets import deep_merge
from vigie.reporting.labels import format_date

sources = typer.Typer(cls=FrenchGroup, no_args_is_help=True, help="Gérer les sources surveillées.")
protocols = typer.Typer(cls=FrenchGroup, no_args_is_help=True, help="Consulter les protocoles.")

SourceId = Annotated[str, typer.Argument(help="Identifiant de la source.", metavar="SOURCE_ID")]
SetOption = Annotated[
    list[str] | None,
    typer.Option(
        "--set",
        help="Autre réglage, par exemple checks.volume.min_records=10. Option répétable.",
        metavar="CHEMIN=VALEUR",
    ),
]
HeaderOption = Annotated[
    list[str] | None,
    typer.Option(
        "--header",
        help="En-tête HTTP, par exemple 'Authorization: Bearer ${MON_TOKEN}'. Option répétable.",
        metavar="NOM:VALEUR",
    ),
]


def register(app: typer.Typer) -> None:
    app.add_typer(sources, name="sources")
    app.add_typer(protocols, name="protocols")


def _settings_from(values: list[str] | None) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for item in values or []:
        path, separator, text = item.partition("=")
        keys = path.strip().split(".")
        if not separator or not all(keys):
            raise ConfigurationError("Réglage illisible. Forme attendue : chemin=valeur.")
        try:
            value: Any = yaml.safe_load(text)
        except yaml.YAMLError:
            raise ConfigurationError(f"Valeur illisible pour {path}.") from None
        for key in reversed(keys):
            value = {key: value}
        merged = deep_merge(merged, value)
    return merged


def _changes(
    values: dict[str, Any],
    records_path: str | None,
    headers: list[str] | None,
    extra: list[str] | None,
) -> dict[str, Any]:
    changes = {key: value for key, value in values.items() if value is not None}
    if records_path is not None:
        changes["parsing"] = {"records_path": records_path}
    for header in headers or []:
        name, separator, value = header.partition(":")
        if not separator:
            raise ConfigurationError("En-tête illisible. Forme attendue : Nom: valeur.")
        changes.setdefault("headers", {})[name.strip()] = value.strip()
    return deep_merge(changes, _settings_from(extra))


@sources.command("list", cls=FrenchCommand)
def list_sources(ctx: typer.Context) -> None:
    """Lister les sources."""
    with opened(ctx) as engine:
        items = engine.registry.all()
    if items:
        stdout().print(sources_table(items))
    else:
        stdout().print("Aucune source. Ajoutez-en une avec « vigie sources add ».")


@sources.command("add", cls=FrenchCommand)
def add_source(
    ctx: typer.Context,
    name: Annotated[str, typer.Option("--name", help="Nom de la source.")],
    url: Annotated[str, typer.Option("--url", help="Adresse http ou https.")],
    data_format: Annotated[
        DataFormat, typer.Option("--format", help="Format attendu.")
    ] = DataFormat.JSON,
    source_id: Annotated[
        str | None, typer.Option("--id", help="Identifiant. Déduit du nom par défaut.")
    ] = None,
    description: Annotated[str | None, typer.Option("--description", help="Description.")] = None,
    protocol: Annotated[
        str, typer.Option("--protocol", help="Protocole de surveillance.")
    ] = "complet",
    interval: Annotated[
        str | None, typer.Option("--interval", help="Fréquence : 300, 5m, 1h, 1d.")
    ] = None,
    records_path: Annotated[
        str | None,
        typer.Option("--records-path", help="Chemin des enregistrements JSON, ex. $.items."),
    ] = None,
    disabled: Annotated[bool, typer.Option("--disabled", help="Ajouter sans activer.")] = False,
    header: HeaderOption = None,
    setting: SetOption = None,
) -> None:
    """Ajouter une source."""
    values = {
        "id": source_id,
        "name": name,
        "url": url,
        "format": data_format.value,
        "description": description,
        "protocol": protocol,
        "interval_seconds": interval,
        "enabled": not disabled,
    }
    try:
        source = SourceConfig.model_validate(_changes(values, records_path, header, setting))
    except ValidationError as error:
        raise ConfigurationError("Source refusée.", describe_errors(error)) from None
    with opened(ctx) as engine:
        engine.registry.add(source)
    stdout().print(f"[ok]Source ajoutée :[/] {source.id}")


@sources.command("update", cls=FrenchCommand)
def update_source(
    ctx: typer.Context,
    source_id: SourceId,
    name: Annotated[str | None, typer.Option("--name", help="Nouveau nom.")] = None,
    url: Annotated[str | None, typer.Option("--url", help="Nouvelle adresse.")] = None,
    data_format: Annotated[
        DataFormat | None, typer.Option("--format", help="Nouveau format.")
    ] = None,
    description: Annotated[
        str | None, typer.Option("--description", help="Nouvelle description.")
    ] = None,
    protocol: Annotated[str | None, typer.Option("--protocol", help="Nouveau protocole.")] = None,
    interval: Annotated[
        str | None, typer.Option("--interval", help="Nouvelle fréquence : 300, 5m, 1h, 1d.")
    ] = None,
    records_path: Annotated[
        str | None, typer.Option("--records-path", help="Nouveau chemin des enregistrements.")
    ] = None,
    header: HeaderOption = None,
    setting: SetOption = None,
) -> None:
    """Modifier une source. Les réglages non cités sont conservés."""
    values = {
        "name": name,
        "url": url,
        "format": data_format.value if data_format else None,
        "description": description,
        "protocol": protocol,
        "interval_seconds": interval,
    }
    changes = _changes(values, records_path, header, setting)
    if not changes:
        raise ConfigurationError("Aucune modification demandée.")
    with opened(ctx) as engine:
        engine.registry.update(source_id, changes)
    stdout().print(f"[ok]Source modifiée :[/] {plain(source_id)}")


@sources.command("show", cls=FrenchCommand)
def show_source(ctx: typer.Context, source_id: SourceId) -> None:
    """Afficher la configuration effective d'une source, protocole compris."""
    with opened(ctx) as engine:
        source = engine.registry.get(source_id)
    console = stdout()
    console.print(f"[bold]{plain(source.config.name)}[/]")
    console.print(f"Créée le {format_date(source.created_at)}")
    console.print(f"Modifiée le {format_date(source.updated_at)}")
    text = yaml.safe_dump(
        source.effective.model_dump(mode="json"), allow_unicode=True, sort_keys=False
    )
    console.print(text, markup=False)


def _set_enabled(ctx: typer.Context, source_id: str, enabled: bool) -> None:
    with opened(ctx) as engine:
        changed = engine.registry.set_enabled(source_id, enabled)
    state = "active" if enabled else "inactive"
    prefix = "Source désormais" if changed else "Source déjà"
    stdout().print(f"{prefix} {state} : {plain(source_id)}")


@sources.command("enable", cls=FrenchCommand)
def enable_source(ctx: typer.Context, source_id: SourceId) -> None:
    """Activer une source."""
    _set_enabled(ctx, source_id, True)


@sources.command("disable", cls=FrenchCommand)
def disable_source(ctx: typer.Context, source_id: SourceId) -> None:
    """Désactiver une source sans perdre son historique."""
    _set_enabled(ctx, source_id, False)


@sources.command("remove", cls=FrenchCommand)
def remove_source(
    ctx: typer.Context,
    source_id: SourceId,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Ne pas demander confirmation.")] = False,
) -> None:
    """Supprimer une source et tout son historique."""
    with opened(ctx) as engine:
        source = engine.registry.get(source_id)
        if not yes:
            answer = typer.prompt(
                f"Supprimer « {plain(source.config.name)} » et tout son historique ? "
                "Saisissez « oui » pour confirmer",
                default="non",
            )
            if answer.strip().lower() != "oui":
                stdout().print("Suppression annulée.")
                return
        engine.registry.remove(source_id)
    stdout().print(f"[ok]Source supprimée :[/] {plain(source_id)}")


@protocols.command("list", cls=FrenchCommand)
def list_protocols(ctx: typer.Context) -> None:
    """Lister les protocoles de surveillance."""
    with opened(ctx) as engine:
        items = engine.registry.protocols()
    result = table("Protocoles", "Identifiant", "Nom", "Description")
    for item in items.values():
        result.add_row(item.id, plain(item.name), plain(item.description))
    stdout().print(result)
