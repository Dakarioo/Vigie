"""State shared by the commands: consoles, configuration and engine."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import typer
from rich.console import Console
from rich.theme import Theme

from vigie.config.loader import load_settings
from vigie.engine import VigieEngine
from vigie.errors import ConfigurationError
from vigie.models.config import Settings
from vigie.utils.clock import utc_now
from vigie.utils.durations import parse_duration
from vigie.utils.logs import configure_logging

EXIT_OK = 0
EXIT_ANOMALY = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130

THEME = Theme(
    {
        "accent": "#63BAEA",
        "ok": "#54CDA2",
        "warning": "#E5AC52",
        "failure": "#EF8087",
        "muted": "dim",
    }
)


def stdout() -> Console:
    """Created on demand so that redirections made after the import are respected."""
    return Console(theme=THEME, highlight=False)


def stderr() -> Console:
    return Console(theme=THEME, highlight=False, stderr=True)


@dataclass(slots=True)
class Options:
    config: Path | None = None
    database: Path | None = None
    verbose: bool = False

    def settings(self) -> Settings:
        settings = load_settings(self.config)
        if self.database:
            settings = settings.model_copy(update={"database": str(self.database)})
        return settings


def options(ctx: typer.Context) -> Options:
    found = ctx.find_object(Options)
    return found if found is not None else Options()


@contextmanager
def opened(ctx: typer.Context, *, create: bool = False) -> Iterator[VigieEngine]:
    """Engine for a command that sends no request."""
    current = options(ctx)
    settings = current.settings()
    engine = VigieEngine.open(settings, create=create)
    configure_logging(settings.log_file, settings.log_level, current.verbose)
    try:
        yield engine
    finally:
        engine.database.close()


def period_start(text: str) -> datetime:
    """Beginning of a period expressed as a duration: 24h, 7d."""
    seconds = parse_duration(text)
    if not isinstance(seconds, int) or not 0 < seconds <= 10 * 366 * 86400:
        raise ConfigurationError("Période illisible. Exemples attendus : 12h, 7d, 30d.")
    return utc_now() - timedelta(seconds=seconds)
