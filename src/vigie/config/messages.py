"""French rendering of Pydantic errors.

Rejected values are never repeated: they may contain a secret pasted by mistake.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from pydantic import ValidationError

from vigie.utils.text import clean

_MESSAGES = {
    "missing": "champ obligatoire manquant",
    "extra_forbidden": "champ inconnu",
    "string_type": "texte attendu",
    "string_too_short": "{min_length} caractère(s) au minimum",
    "string_too_long": "{max_length} caractère(s) au maximum",
    "string_pattern_mismatch": "utilisez des minuscules, des chiffres et des tirets",
    "int_type": "nombre entier attendu",
    "int_parsing": "nombre entier ou durée attendu (exemples : 300, 5m, 24h)",
    "int_from_float": "nombre entier attendu",
    "float_type": "nombre attendu",
    "float_parsing": "nombre attendu",
    "bool_type": "true ou false attendu",
    "bool_parsing": "true ou false attendu",
    "greater_than": "valeur supérieure à {gt} attendue",
    "greater_than_equal": "valeur supérieure ou égale à {ge} attendue",
    "less_than": "valeur inférieure à {lt} attendue",
    "less_than_equal": "valeur inférieure ou égale à {le} attendue",
    "enum": "valeurs possibles : {expected}",
    "literal_error": "valeurs possibles : {expected}",
    "list_type": "liste attendue",
    "dict_type": "section de type clé : valeur attendue",
    "model_type": "section de type clé : valeur attendue",
    "model_attributes_type": "section de type clé : valeur attendue",
    "too_long": "{max_length} élément(s) au maximum",
}


def describe_errors(error: ValidationError) -> list[str]:
    return describe_items(error.errors(include_url=False, include_input=False))


def describe_items(items: Iterable[Any]) -> list[str]:
    """``location : message`` lines for a list of Pydantic error items."""
    lines = []
    for item in items:
        location = ".".join(clean(part, 60) for part in item["loc"]) or "configuration"
        context = item.get("ctx", {})
        if item["type"] == "value_error":
            message = str(context.get("error", "valeur refusée"))
        else:
            template = _MESSAGES.get(item["type"], "valeur refusée")
            try:
                message = template.format(**context).replace(" or ", " ou ")
            except (KeyError, IndexError):
                message = "valeur refusée"
        lines.append(f"{location} : {message}")
    return lines
