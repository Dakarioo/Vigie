"""Vigie: automated monitoring of data sources."""

import logging

from vigie.engine import VigieEngine
from vigie.errors import ConfigurationError, ConflictError, NotFoundError, StorageError, VigieError
from vigie.models.config import ProtocolConfig, Settings, SourceConfig
from vigie.models.results import (
    CheckResult,
    Incident,
    Metric,
    MonitoringSummary,
    SchemaMutation,
    SchemaSnapshot,
)

__version__ = "0.2.0"

# A library stays silent until the application configures logging.
logging.getLogger("vigie").addHandler(logging.NullHandler())

__all__ = [
    "CheckResult",
    "ConfigurationError",
    "ConflictError",
    "Incident",
    "Metric",
    "MonitoringSummary",
    "NotFoundError",
    "ProtocolConfig",
    "SchemaMutation",
    "SchemaSnapshot",
    "Settings",
    "SourceConfig",
    "StorageError",
    "VigieEngine",
    "VigieError",
    "__version__",
]
