"""Command line interface.

Exit codes: 0 success, 1 anomaly detected, 2 incorrect command, 3 invalid configuration,
4 unknown or incompatible item, 5 storage or runtime error, 130 interruption.
"""

from __future__ import annotations

import io
import logging
import sys
from collections.abc import Sequence

import typer

from vigie.cli.app import app
from vigie.cli.context import EXIT_INTERRUPTED, EXIT_OK, EXIT_USAGE, stderr
from vigie.cli.french import describe_usage_error
from vigie.cli.render import plain
from vigie.errors import ConfigurationError, VigieError

_UNEXPECTED = 70


def run(arguments: Sequence[str] | None = None) -> int:
    """Execute a command and return its exit code, without leaving the interpreter."""
    try:
        code = app(args=arguments, prog_name="vigie", standalone_mode=False)
        return code if isinstance(code, int) else EXIT_OK
    except ConfigurationError as error:
        console = stderr()
        console.print(f"[failure]{plain(error.message)}[/]")
        for detail in error.details:
            console.print(f"  {plain(detail)}")
        return error.exit_code
    except VigieError as error:
        stderr().print(f"[failure]{plain(error.message)}[/]")
        return error.exit_code
    except (typer.Abort, KeyboardInterrupt):
        stderr().print("[muted]Opération interrompue.[/]")
        return EXIT_INTERRUPTED
    except typer.Exit as error:
        return error.exit_code
    except Exception as error:
        if hasattr(error, "format_message"):
            return _usage_error(error)
        logging.getLogger("vigie.cli").exception("cli.crashed")
        stderr().print(
            f"[failure]Erreur inattendue ({type(error).__name__}).[/] "
            "Relancez avec --verbose et consultez le fichier de logs."
        )
        return _UNEXPECTED


def _usage_error(error: Exception) -> int:
    if type(error).__name__ == "NoArgsIsHelpError":
        return EXIT_OK  # the help has been displayed
    console = stderr()
    console.print(f"[failure]{plain(describe_usage_error(error))}[/]")
    context = getattr(error, "ctx", None)
    if context is not None:
        console.print(f"[muted]Aide : {plain(context.command_path)} --help[/]")
    return EXIT_USAGE


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        # A redirected Windows console does not use UTF-8 by default.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(run())
