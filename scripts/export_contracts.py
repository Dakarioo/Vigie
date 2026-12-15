"""Write the contracts shared with the interface: OpenAPI schema, labels and default values.

    uv run python scripts/export_contracts.py            # rewrite the files
    uv run python scripts/export_contracts.py --check    # fail when they are out of date

The TypeScript types are then generated with « npm run contracts » in ``frontend/``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from vigie.analytics.overview import SourceStatus
from vigie.engine import VigieEngine
from vigie.models.config import (
    DEFAULT_INTERVAL_SECONDS,
    MIN_INTERVAL_SECONDS,
    ChecksConfig,
    ParsingConfig,
    RetryConfig,
    Settings,
)
from vigie.mutations.schema_diff import TYPE_LABELS
from vigie.reporting import labels
from vigie_server.main import create_app
from vigie_server.security.session import LocalSession

FOLDER = Path(__file__).resolve().parent.parent / "frontend" / "src" / "api"

# Words of the interface itself: the engine never prints them.
SOURCE_STATUSES = {
    SourceStatus.AVAILABLE: "Disponible",
    SourceStatus.DEGRADED: "À vérifier",
    SourceStatus.UNAVAILABLE: "Indisponible",
    SourceStatus.NOT_EVALUATED: "Non évaluée",
    SourceStatus.DISABLED: "Désactivée",
}


def contract() -> dict[str, Any]:
    return {
        "labels": {
            "outcomes": labels.OUTCOMES,
            "checkStatuses": labels.STATUSES,
            "categories": labels.CATEGORIES,
            "severities": labels.SEVERITIES,
            "incidentStates": labels.INCIDENT_STATES,
            "incidentEvents": labels.INCIDENT_EVENTS,
            "errors": labels.ERRORS,
            "contentStates": labels.CONTENT_STATES,
            "triggers": labels.TRIGGERS,
            "origins": labels.ORIGINS,
            "mutations": labels.MUTATIONS,
            "formats": labels.FORMATS,
            "sourceTypes": labels.SOURCE_TYPES,
            "freshnessMethods": labels.FRESHNESS_METHODS,
            "sourceStatuses": SOURCE_STATUSES,
            "fieldTypes": TYPE_LABELS,
        },
        "defaults": {
            "intervalSeconds": DEFAULT_INTERVAL_SECONDS,
            "minIntervalSeconds": MIN_INTERVAL_SECONDS,
            "checks": ChecksConfig().model_dump(mode="json"),
            "retry": RetryConfig().model_dump(mode="json"),
            "parsing": ParsingConfig().model_dump(mode="json"),
        },
    }


def openapi() -> dict[str, Any]:
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        engine = VigieEngine.open(Settings(database=f"{folder}/contract.db"), create=True)
        try:
            return create_app(engine, LocalSession(0), 0).openapi()
        finally:
            engine.database.close()


def main() -> int:
    outdated = []
    for name, content in (("openapi.json", openapi()), ("contract.json", contract())):
        path = FOLDER / name
        text = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                outdated.append(name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"{path.relative_to(Path.cwd())} : {len(text) // 1024} Ko")
    if outdated:
        print(f"Contrats à régénérer : {', '.join(outdated)}", file=sys.stderr)
    return 1 if outdated else 0


if __name__ == "__main__":
    sys.exit(main())
