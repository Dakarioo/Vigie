"""Record real answers of the API for the tests of the interface.

Usage: python scripts/record_fixtures.py

The demonstration is started in memory, then each address is read once. The tests of the interface
therefore run on what the engine really answers, never on answers written by hand.
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
from pathlib import Path

import httpx

from vigie.engine import VigieEngine
from vigie.models.config import Settings
from vigie_server.main import create_app
from vigie_server.runtime.app_runtime import Runtime
from vigie_server.security.session import LocalSession

PORT = 8710
TARGET = Path(__file__).resolve().parents[1] / "frontend" / "src" / "test" / "recorded.json"

PATHS = (
    "/system/info",
    "/monitoring",
    "/overview?period=2h",
    "/journal",
    "/sources",
    "/protocols",
    "/mutations",
    "/incidents",
    "/incidents/summary",
    *(f"/sources/{name}" for name in ("bulletins", "catalogue")),
    "/sources/catalogue/checks",
    "/sources/catalogue/schema",
    "/sources/catalogue/schema/comparison?against=baseline",
    "/sources/catalogue/schema/comparison?against=previous",
    "/sources/bulletins/signals?period=2h",
    "/sources/catalogue/signals?period=2h",
    "/sources/escales/signals?period=2h",
    "/sources/equipages/signals?period=2h",
)


async def record(folder: Path) -> dict[str, object]:
    engine = VigieEngine.open(
        Settings(database=str(folder / "vigie.db"), log_file=None), create=True
    )
    runtime = Runtime(engine)
    session = LocalSession(PORT, "recording")
    app = create_app(engine, session, PORT, runtime=runtime)
    transport = httpx.ASGITransport(app)
    answers: dict[str, object] = {}
    async with httpx.AsyncClient(
        transport=transport,
        base_url=f"http://127.0.0.1:{PORT}",
        headers={"Authorization": "Bearer recording"},
    ) as client:

        async def read(path: str) -> dict:
            response = await client.get(path)
            response.raise_for_status()
            return response.json()

        try:
            (await client.post("/api/v1/demo/start")).raise_for_status()
            while (status := await read("/api/v1/demo"))["state"] != "ready":
                if status["state"] == "error":
                    raise RuntimeError(status["error"])
                await asyncio.sleep(0.1)
            answers["/demo"] = status
            for path in PATHS:
                answers[path] = await read(f"/api/demo/v1{path}")
            run = answers["/sources/catalogue/checks"]["items"][0]["run_id"]  # type: ignore[index]
            answers["/checks/first"] = await read(f"/api/demo/v1/checks/{run}")
            for item in answers["/incidents"]["items"]:  # type: ignore[index]
                path = f"/incidents/{item['id']}"
                answers[path] = await read(f"/api/demo/v1{path}")
        finally:
            await runtime.close()
    return answers


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        answers = asyncio.run(record(Path(folder)))
    text = json.dumps(answers, ensure_ascii=False, indent=1)
    # The port of the simulated server changes at each start, and paths belong to this computer.
    text = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:8000", text)
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{len(answers)} réponses enregistrées, {len(text) // 1024} Ko : {TARGET}")


if __name__ == "__main__":
    main()
