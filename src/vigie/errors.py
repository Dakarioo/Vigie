"""Exception hierarchy. Messages are shown to end users, hence written in French."""

from __future__ import annotations


class VigieError(Exception):
    """Base class of every expected error. ``exit_code`` is used by the CLI."""

    exit_code = 5

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConfigurationError(VigieError):
    """Invalid configuration. ``details`` lists every problem found."""

    exit_code = 3

    def __init__(self, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.details = details or []


class NotFoundError(VigieError):
    exit_code = 4


class ConflictError(VigieError):
    """The requested operation is incompatible with the current state."""

    exit_code = 4


class StorageError(VigieError):
    exit_code = 5


class StructureLimitError(VigieError):
    """The observed structure exceeds the configured analysis limits."""
