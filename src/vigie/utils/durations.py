"""Parsing and French formatting of durations."""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import BeforeValidator

_UNITS = {"s": 1, "m": 60, "min": 60, "h": 3600, "d": 86400, "j": 86400}
_PATTERN = re.compile(r"^(\d+)\s*(s|min|m|h|d|j)$", re.IGNORECASE)


def parse_duration(value: Any) -> Any:
    """Accept a number of seconds or a string such as ``30s``, ``5m``, ``24h`` or ``7d``."""
    if isinstance(value, str):
        match = _PATTERN.match(value.strip())
        if match:
            return int(match.group(1)) * _UNITS[match.group(2).lower()]
    return value


Duration = Annotated[int, BeforeValidator(parse_duration)]


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "inconnue"
    if seconds < 0:
        return f"-{format_duration(-seconds)}"
    if seconds < 60:
        return f"{seconds:.0f} s"
    minutes = int(seconds) // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours} h {minutes:02d}" if minutes else f"{hours} h"
    days, hours = divmod(hours, 24)
    return f"{days} j {hours} h" if hours else f"{days} j"
