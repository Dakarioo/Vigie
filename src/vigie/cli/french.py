"""French help and usage messages for Typer, which only ships English ones."""

from __future__ import annotations

import re
from typing import Any

from typer import rich_utils
from typer.core import TyperCommand, TyperGroup

for _name, _text in {
    "ARGUMENTS_PANEL_TITLE": "Arguments",
    "OPTIONS_PANEL_TITLE": "Options",
    "COMMANDS_PANEL_TITLE": "Commandes",
    "DEFAULT_STRING": "[par défaut : {}]",
    "REQUIRED_LONG_STRING": "[obligatoire]",
}.items():
    setattr(rich_utils, _name, _text)


def _usage(text: str) -> str:
    return text.replace("Usage:", "Utilisation :", 1).replace("COMMAND [ARGS]", "COMMANDE [ARGS]")


def _translate_help_option(option: Any) -> Any:
    if option is not None:
        option.help = "Afficher cette aide et quitter."
    return option


class FrenchCommand(TyperCommand):
    def get_usage(self, ctx: Any) -> str:
        return _usage(super().get_usage(ctx))

    def get_help_option(self, ctx: Any) -> Any:
        return _translate_help_option(super().get_help_option(ctx))


class FrenchGroup(TyperGroup):
    def get_usage(self, ctx: Any) -> str:
        return _usage(super().get_usage(ctx))

    def get_help_option(self, ctx: Any) -> Any:
        return _translate_help_option(super().get_help_option(ctx))


def describe_usage_error(error: Any) -> str:
    """Translate a command line error. Unknown cases stay generic rather than English."""
    message = str(error.format_message())
    quoted = re.findall(r"'([^']*)'", message)
    parameter = getattr(error, "param", None)
    name = parameter.opts[0] if parameter is not None and parameter.opts else None
    if name and not name.startswith("-"):
        name = name.upper()
    kind = type(error).__name__
    if kind == "MissingParameter":
        return f"Paramètre obligatoire manquant : {name}."
    if kind == "NoSuchOption":
        return f"Option inconnue : {getattr(error, 'option_name', '')}."
    if "No such command" in message:
        return f"Commande inconnue : {quoted[0] if quoted else ''}."
    if "Missing command" in message:
        return "Aucune commande n'a été indiquée."
    if "unexpected extra argument" in message:
        return "Trop d'arguments ont été fournis."
    if "requires an argument" in message:
        return f"L'option {quoted[0] if quoted else ''} attend une valeur."
    if "is not one of" in message and name:
        choices = message.split("is not one of", 1)[1].strip(" .")
        return f"Valeur refusée pour {name}. Valeurs possibles : {choices}."
    if name:
        return f"Valeur refusée pour {name}."
    return "Commande incorrecte."
