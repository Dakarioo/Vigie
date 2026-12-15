"""Commands ``vigie demo``: local and reproducible, without any external service."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Annotated

import typer

from vigie.cli.context import stdout
from vigie.cli.french import FrenchCommand, FrenchGroup
from vigie.cli.render import check_view, incident_view
from vigie.cli.watch import stop_on_signals
from vigie.demo.server import DemoServer
from vigie.engine import VigieEngine
from vigie.errors import StorageError
from vigie.models.config import Settings, SourceConfig
from vigie.storage.repository import Repository

DEFAULT_PORT = 8765

demo = typer.Typer(
    cls=FrenchGroup, no_args_is_help=True, help="Essayer Vigie sur des sources simulées."
)
_STEPS = (
    "Première observation : la référence est créée",
    "Deuxième observation : rien ne change",
    "Le prix devient un texte et un champ apparaît",
    "Le catalogue passe de 20 à 5 produits",
    "Retour à la situation initiale",
)


def register(app: typer.Typer) -> None:
    app.add_typer(demo, name="demo")


@demo.command("run", cls=FrenchCommand)
def run() -> None:
    """Dérouler un scénario complet dans une base temporaire."""
    with tempfile.TemporaryDirectory(prefix="vigie-demo-") as folder:
        asyncio.run(_story(Path(folder) / "demo.db"))


async def _story(database: Path) -> None:
    console = stdout()
    async with DemoServer() as server:
        settings = Settings(database=str(database), demo_server_port=server.port)
        async with VigieEngine.open(settings, create=True) as engine:
            source = SourceConfig.model_validate(
                {
                    "name": "Catalogue simulé",
                    "url": server.url("/story/catalog"),
                    "format": "json",
                    "protocol": "complet",
                    "parsing": {"total_path": "$.total"},
                }
            )
            engine.registry.add(source)
            for number, title in enumerate(_STEPS, start=1):
                console.rule(f"[accent]{number}. {title}[/]", align="left")
                console.print(check_view(await engine.check_source(source.id)))
            with engine.database.read() as session:
                incidents = Repository(session).incidents()
            console.rule("[accent]Incidents enregistrés[/]", align="left")
            for incident in reversed(incidents):
                console.print(incident_view(incident))


@demo.command("serve", cls=FrenchCommand)
def serve(
    port: Annotated[
        int, typer.Option("--port", min=1024, max=65535, help="Port local.")
    ] = DEFAULT_PORT,
) -> None:
    """Démarrer le serveur de sources simulées, accessible uniquement sur cette machine."""
    asyncio.run(_serve(port))


async def _serve(port: int) -> None:
    console, stop = stdout(), asyncio.Event()
    server = DemoServer(port)
    try:
        await server.start()
    except OSError:
        raise StorageError(f"Le port {port} est déjà utilisé.") from None
    console.print(f"Serveur de démonstration : {server.base_url}")
    for path in server.scenarios:
        console.print(f"  {server.url(path)}", markup=False)
    console.print(
        f"Ajoutez « demo_server_port: {port} » dans la section settings de vigie.yaml "
        "pour autoriser Vigie à l'interroger. Ctrl+C pour arrêter."
    )
    try:
        with stop_on_signals(stop):
            await stop.wait()
    finally:
        await server.stop()
