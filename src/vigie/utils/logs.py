"""Structured logging: one JSON object per line, UTC timestamps, bounded files."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from vigie.utils.text import clean

MAX_LOG_BYTES = 2_000_000
LOG_FILES_KEPT = 5


def log_event(logger: logging.Logger, level: int, event: str, **fields: Any) -> None:
    """Log an event. Callers pass identifiers and measures, never response contents."""
    logger.log(level, event, extra={"fields": fields})


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "event": clean(record.getMessage()),
        }
        for key, value in getattr(record, "fields", {}).items():
            if value is not None:
                entry[key] = value if isinstance(value, int | float | bool) else clean(value)
        if record.exc_info and record.exc_info[0]:
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(log_file: str | None, level: str = "INFO", verbose: bool = False) -> None:
    """Configure the ``vigie`` logger only: libraries keep their own configuration."""
    root = logging.getLogger("vigie")
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(logging.DEBUG if verbose else level)
    root.propagate = False
    handlers: list[logging.Handler] = []
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                path,
                maxBytes=MAX_LOG_BYTES,
                backupCount=LOG_FILES_KEPT,
                encoding="utf-8",
                delay=True,
            )
        )
    if verbose:
        handlers.append(logging.StreamHandler(sys.stderr))
    for handler in handlers or [logging.NullHandler()]:
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
