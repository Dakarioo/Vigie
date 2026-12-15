"""Command ``vigie app``. The server is imported on demand: the CLI works without it."""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer

from vigie.cli.context import options, stdout
from vigie.cli.french import FrenchCommand
from vigie.cli.render import plain
from vigie.utils.logs import configure_logging

DEFAULT_PORT = 8710


def register(app: typer.Typer) -> None:
    app.command("app", cls=FrenchCommand)(open_app)


def open_app(
    ctx: typer.Context,
    port: Annotated[
        int, typer.Option("--port", min=1024, max=65535, help="Port local.")
    ] = DEFAULT_PORT,
    browser: Annotated[
        bool, typer.Option("--browser/--no-browser", help="Ouvrir le navigateur.")
    ] = True,
    monitor: Annotated[
        bool, typer.Option("--monitor", help="Démarrer aussitôt la surveillance des sources.")
    ] = False,
    demo: Annotated[
        bool, typer.Option("--demo", help="Ouvrir directement la démonstration.")
    ] = False,
    dev_origin: Annotated[str | None, typer.Option("--dev-origin", hidden=True)] = None,
) -> None:
    """Ouvrir l'application web locale, jusqu'à Ctrl+C."""
    from vigie_server.launcher import serve

    console, current = stdout(), options(ctx)
    settings = current.settings()
    configure_logging(settings.log_file, settings.log_level, current.verbose)

    def announce(address: str) -> None:
        console.print(f"[accent]Vigie est ouvert :[/] {plain(address)}", soft_wrap=True)
        console.print(
            f"Base : {plain(settings.database)}. Cette adresse contient la clé de votre session : "
            "ne la partagez pas.",
            soft_wrap=True,
        )
        if not monitor:
            console.print("La surveillance ne démarre que si vous la lancez dans l'application.")
        console.print("[muted]Ctrl+C pour tout arrêter, surveillance comprise.[/]")

    asyncio.run(
        serve(
            settings,
            port=port,
            monitor=monitor,
            demo=demo,
            open_browser=browser,
            dev_origin=dev_origin,
            announce=announce,
        )
    )
    console.print("Vigie est arrêté. Aucune source n'est plus vérifiée.")
