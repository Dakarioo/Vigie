"""Reproducible measures of the local application on synthetic histories.

    uv run python scripts/benchmark_web.py
    uv run python scripts/benchmark_web.py --browser --json results.json

Each source is first checked for real on a simulated local server. Its history is then copied back
in time, one check every five minutes: only the volume is synthetic, every row has the shape that
the engine writes. No public service is contacted.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from benchmark import peak_memory_mb

import vigie
from vigie import VigieEngine
from vigie.demo.server import DemoServer, json_step, products
from vigie.models.config import Settings, SourceConfig

ROOT = Path(__file__).resolve().parents[1]
PERIOD = timedelta(minutes=5)
# (sources, days of history): 24 hours for each size, then longer histories.
CASES = ((10, 1), (50, 1), (100, 1), (10, 30), (50, 7))
REPETITIONS = 15


def settings_for(database: Path, port: int) -> Settings:
    return Settings(
        database=str(database),
        demo_server_port=port,
        max_concurrent_checks=20,
        max_concurrent_per_host=20,
        log_file=None,
    )


async def build(database: Path, port: int, sources: int, days: int) -> int:
    """Real checks, then their copies in the past. Return the number of checks."""
    async with VigieEngine.open(settings_for(database, port), create=True) as engine:
        for index in range(sources):
            engine.registry.add(
                SourceConfig(
                    id=f"source-{index:03d}",
                    name=f"Source {index:03d}",
                    url=f"http://127.0.0.1:{port}/data?source={index}",
                    format="json",
                )
            )
        await engine.check_all()
    return await asyncio.to_thread(extend, database, days)


def extend(database: Path, days: int) -> int:
    """Copy every recorded check in the past, then count them all."""
    copies = int(timedelta(days=days) / PERIOD) - 1
    draw = random.Random(42)
    with closing(sqlite3.connect(database)) as connection, connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(check_runs)")]
        kept = ", ".join(
            name for name in columns if name not in {"id", "started_at", "finished_at"}
        )
        runs = connection.execute("SELECT id, started_at, finished_at FROM check_runs").fetchall()
        for number, (model, started, finished) in enumerate(runs):
            first, last = datetime.fromisoformat(started), datetime.fromisoformat(finished)
            rows = [
                {
                    "id": f"syn_{number:04d}_{step:06d}",
                    "model": model,
                    "started": (first - PERIOD * step).isoformat(" ", "microseconds"),
                    "finished": (last - PERIOD * step).isoformat(" ", "microseconds"),
                    "latency": round(draw.uniform(40, 160), 2),
                }
                for step in range(1, copies + 1)
            ]
            connection.executemany(
                f"INSERT INTO check_runs (id, started_at, finished_at, {kept}) "
                f"SELECT :id, :started, :finished, {kept} FROM check_runs WHERE id = :model",
                rows,
            )
            connection.executemany(
                "INSERT INTO metrics (run_id, name, value, unit) SELECT :id, name, "
                "CASE name WHEN 'latency_ms' THEN :latency ELSE value END, unit "
                "FROM metrics WHERE run_id = :model",
                rows,
            )
        return connection.execute("SELECT count(*) FROM check_runs").fetchone()[0]


def serve(database: Path, port: int) -> None:
    """Application under test, in its own process. Any input asks for its memory, then stops it."""
    from vigie_server.launcher import serve as run

    def wait() -> None:
        sys.stdin.readline()
        print(json.dumps({"memory_mb": peak_memory_mb()}), flush=True)
        os._exit(0)

    threading.Thread(target=wait, daemon=True).start()
    asyncio.run(
        run(settings_for(database, port), port=0, announce=lambda url: print(url, flush=True))
    )


async def timed(client: httpx.AsyncClient, path: str) -> float:
    started = time.perf_counter()
    response = await client.get(path)
    response.raise_for_status()
    return (time.perf_counter() - started) * 1000


async def measure(address: str) -> dict[str, Any]:
    origin, token = address.split("/session?token=")
    paths = {
        "overview_24h": "/api/v1/overview?period=24h",
        "sources": "/api/v1/sources?page_size=20",
        "signals_24h": "/api/v1/sources/source-000/signals?period=24h",
        "signals_30d": "/api/v1/sources/source-000/signals?period=30d",
        "checks_page": "/api/v1/sources/source-000/checks?page=10&page_size=10",
        "journal": "/api/v1/journal",
    }
    async with httpx.AsyncClient(
        base_url=origin, headers={"Authorization": f"Bearer {token}"}, timeout=60
    ) as client:
        results: dict[str, Any] = {}
        for name, path in paths.items():
            values = [await timed(client, path) for _ in range(REPETITIONS + 1)][1:]
            results[name] = {
                "median_ms": round(statistics.median(values), 1),
                "max_ms": round(max(values), 1),
            }
        # The interface is read while every source is being checked.
        (
            await client.post("/api/v1/monitoring/check-all", headers={"Origin": origin})
        ).raise_for_status()
        started, values = time.perf_counter(), []
        while (await client.get("/api/v1/monitoring")).json()["sweeping"]:
            values.append(await timed(client, paths["sources"]))
        results["during_checks"] = {
            "sweep_s": round(time.perf_counter() - started, 2),
            "reads": len(values),
            "median_ms": round(statistics.median(values), 1) if values else None,
            "max_ms": round(max(values), 1) if values else None,
        }
    return results


def in_browser(address: str) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        raise SystemExit("Node.js est nécessaire avec --browser.")
    done = subprocess.run(
        [node, str(ROOT / "scripts" / "measure_page.mjs"), address],
        capture_output=True,
        check=True,
        encoding="utf-8",
        cwd=ROOT / "frontend",
    )
    return json.loads(done.stdout)


def run_case(port: int, sources: int, days: int, browser: bool) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        database = Path(folder) / "benchmark.db"
        checks = asyncio.run(build(database, port, sources, days))
        started = time.perf_counter()
        process = subprocess.Popen(
            [sys.executable, __file__, "--serve", str(database), str(port)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        )
        assert process.stdin and process.stdout
        address = process.stdout.readline().strip()
        ready = time.perf_counter() - started
        try:
            case = {
                "sources": sources,
                "days": days,
                "checks": checks,
                "database_mb": round(database.stat().st_size / 2**20, 1),
                "start_s": round(ready, 2),
                "api": asyncio.run(measure(address)),
            }
            if browser:
                case["browser"] = in_browser(address)
            process.stdin.write("\n")
            process.stdin.flush()
            case |= json.loads(process.stdout.readline())
        finally:
            process.kill()
            process.wait()
        return case


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="write the results to this file")
    parser.add_argument("--browser", action="store_true", help="also measure the pages")
    parser.add_argument("--serve", nargs=2, metavar=("DATABASE", "PORT"), help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.serve:
        serve(Path(options.serve[0]), int(options.serve[1]))
        return
    server = DemoServer(0, {"/data": [json_step(products())]})
    with server.in_thread():
        cases = [run_case(server.port, *case, options.browser) for case in CASES]
    report = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "vigie": vigie.__version__,
        "python": platform.python_version(),
        "system": platform.platform(),
        "repetitions": REPETITIONS,
        "cases": cases,
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if options.json:
        options.json.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
