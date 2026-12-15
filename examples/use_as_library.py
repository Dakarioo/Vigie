"""Check one source from Python, without the command line.

python examples/use_as_library.py https://geo.api.gouv.fr/departements
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

from vigie import VigieEngine
from vigie.models.config import Settings, SourceConfig


async def main(url: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(database=str(Path(folder) / "vigie.db"))
        async with VigieEngine.open(settings, create=True) as engine:
            engine.registry.add(SourceConfig(name="Exemple", url=url, format="json"))
            result = await engine.check_source("exemple")
    print(result.outcome.value, result.message)
    for metric in result.metrics:
        print(f"  {metric.name} = {metric.value:g} {metric.unit}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
