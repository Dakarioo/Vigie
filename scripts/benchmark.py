"""Reproducible benchmarks on controlled local sources. No public service is contacted.

    uv run python scripts/benchmark.py
    uv run python scripts/benchmark.py --json results.json --repetitions 5

The simulated server runs in a separate process so that it does not share the engine's
interpreter. Two latencies are measured: 0 ms shows the cost of the engine itself, 50 ms shows
how parallel verifications absorb the waiting time of the sources.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import httpx

import vigie
from vigie import VigieEngine
from vigie.collectors.analysis import analyze_payload
from vigie.collectors.http import Payload
from vigie.demo.server import DemoServer, json_step, products
from vigie.models.config import Settings, SourceConfig
from vigie.mutations.schema_diff import compare_schemas

SOURCE_COUNTS = (1, 10, 50, 100)
LATENCIES_MS = (0, 50)
CYCLES = 2


def median(values: list[float]) -> float:
    return round(statistics.median(values), 2)


def peak_memory_mb() -> float | None:
    """Highest resident memory of this process, when the system exposes it."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                *[
                    (name, ctypes.c_size_t)
                    for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                    )
                ],
            ]  # fmt: skip

        counters = Counters(cb=ctypes.sizeof(Counters))
        query = ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        current = ctypes.windll.kernel32.GetCurrentProcess
        current.restype = wintypes.HANDLE
        if not query(current(), ctypes.byref(counters), counters.cb):
            return None
        return round(counters.PeakWorkingSetSize / 2**20, 1)
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (2**20 if sys.platform == "darwin" else 2**10), 1)


async def serve() -> None:
    """Simulated sources, in their own process."""
    scenarios = {f"/{ms}": [json_step(products(), delay=ms / 1000)] for ms in LATENCIES_MS}
    async with DemoServer(0, scenarios) as server:
        print(server.port, flush=True)
        await asyncio.to_thread(sys.stdin.read)


async def cycle(port: int, count: int, latency_ms: int, concurrency: int) -> dict[str, float]:
    """Create a database, then measure complete cycles over every source."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        database = Path(folder) / "benchmark.db"
        settings = Settings(
            database=str(database),
            demo_server_port=port,
            max_concurrent_checks=concurrency,
            max_concurrent_per_host=concurrency,
            log_file=None,
        )
        async with VigieEngine.open(settings, create=True) as engine:
            for index in range(count):
                url = f"http://127.0.0.1:{port}/{latency_ms}?source={index}"
                engine.registry.add(
                    SourceConfig(id=f"s{index}", name=f"s{index}", url=url, format="json")
                )
            await engine.check_all()  # creates the references, not measured
            engine.collector.limiter.peak = 0
            durations = []
            for _ in range(CYCLES):
                started = time.perf_counter()
                results = await engine.check_all()
                durations.append(time.perf_counter() - started)
                if any(not result.healthy for result in results):
                    raise RuntimeError("Unexpected anomaly during the benchmark.")
            peak = engine.collector.limiter.peak
            engine.database.compact()
        with sqlite3.connect(database) as connection:
            pages = connection.execute("PRAGMA page_count").fetchone()[0]
            size = connection.execute("PRAGMA page_size").fetchone()[0]
        connection.close()
        return {
            "seconds": statistics.median(durations),
            "peak": peak,
            "bytes_per_check": pages * size / (count * (CYCLES + 1)),
            "database_kb": pages * size / 1024,
        }


async def sequential_http(port: int, count: int, latency_ms: int) -> float:
    """Same requests one after the other with plain HTTPX, as a point of comparison."""
    async with httpx.AsyncClient(trust_env=False) as client:
        await client.get(f"http://127.0.0.1:{port}/0")
        started = time.perf_counter()
        for index in range(count):
            response = await client.get(f"http://127.0.0.1:{port}/{latency_ms}?source={index}")
            response.raise_for_status()
        return time.perf_counter() - started


async def engine_benchmarks(port: int, concurrency: int, repetitions: int) -> list[dict[str, Any]]:
    rows = []
    for latency in LATENCIES_MS:
        for count in SOURCE_COUNTS:
            runs = [await cycle(port, count, latency, concurrency) for _ in range(repetitions)]
            plain = [await sequential_http(port, count, latency) for _ in range(repetitions)]
            seconds = statistics.median(run["seconds"] for run in runs)
            rows.append(
                {
                    "source_latency_ms": latency,
                    "sources": count,
                    "cycle_ms": round(seconds * 1000, 1),
                    "min_ms": round(min(run["seconds"] for run in runs) * 1000, 1),
                    "max_ms": round(max(run["seconds"] for run in runs) * 1000, 1),
                    "checks_per_second": round(count / seconds, 1),
                    "peak_concurrency": max(int(run["peak"]) for run in runs),
                    "sequential_http_ms": round(statistics.median(plain) * 1000, 1),
                    "database_kb": round(runs[-1]["database_kb"]),
                }
            )
            print(".", end="", flush=True, file=sys.stderr)
    return rows


def timed(action: Callable[[], Any], repetitions: int) -> dict[str, float]:
    durations = []
    for _ in range(repetitions):
        started = time.perf_counter()
        action()
        durations.append((time.perf_counter() - started) * 1000)
    return {"median_ms": median(durations), "min_ms": round(min(durations), 2)}


def payload(body: bytes) -> Payload:
    return Payload(200, httpx.Headers(), body, "https://example.org", 1, 1, len(body))


def json_body(document: Any) -> bytes:
    return json.dumps(document).encode()


def csv_body(count: int) -> bytes:
    lines = [f"{index},Produit {index},{index * 1.5},2026-01-01" for index in range(count)]
    return ("id,name,price,date\n" + "\n".join(lines) + "\n").encode()


def analysis_benchmarks(repetitions: int) -> list[dict[str, Any]]:
    """Decoding, fingerprints, structure and volume, without network or database."""
    rows = []
    for data_format in ("json", "csv"):
        source = SourceConfig(name="b", url="https://example.org", format=data_format)
        for count in (100, 1_000, 10_000):
            body = json_body(products(count)) if data_format == "json" else csv_body(count)
            action = partial(analyze_payload, source, payload(body))
            if action().record_count != count:
                raise RuntimeError("Unexpected number of records.")
            rows.append(
                {
                    "operation": f"{data_format} analysis",
                    "size": f"{count} records",
                    "kilobytes": round(len(body) / 1024),
                    **timed(action, repetitions),
                }
            )
    source = SourceConfig(name="b", url="https://example.org", format="json")
    for count in (10, 100, 1_000):
        record = {f"field_{index}": index for index in range(count)}
        before, after = (
            analyze_payload(source, payload(json_body([item]))).snapshot
            for item in (record, {**record, "field_0": "text", "added": 1})
        )
        if before is None or after is None:
            raise RuntimeError("The structure could not be extracted.")
        action = partial(
            compare_schemas,
            before,
            after,
            source_id="b",
            reference="previous",
            detected_at=datetime.now(UTC),
        )
        if len(action()) != 2:
            raise RuntimeError("Unexpected number of mutations.")
        rows.append(
            {
                "operation": "schema comparison",
                "size": f"{count} fields",
                **timed(action, repetitions),
            }
        )
    return rows


def environment(concurrency: int, repetitions: int) -> dict[str, Any]:
    return {
        "vigie": vigie.__version__,
        "python": platform.python_version(),
        "system": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "sqlite": sqlite3.sqlite_version,
        "max_concurrent_checks": concurrency,
        "repetitions": repetitions,
        "measured_cycles_per_repetition": CYCLES,
    }


def table(rows: list[dict[str, Any]]) -> str:
    columns = list(dict.fromkeys(key for row in rows for key in row))
    lines = [f"| {' | '.join(columns)} |", "|" + " ---: |" * len(columns)]
    lines += [f"| {' | '.join(str(row.get(key, '')) for key in columns)} |" for row in rows]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--json", type=Path, help="Also write the raw results to this file.")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.serve:
        asyncio.run(serve())
        return
    with subprocess.Popen(
        [sys.executable, __file__, "--serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as server:
        if server.stdout is None or server.stdin is None:
            raise RuntimeError("The simulated server could not be started.")
        port = int(server.stdout.readline())
        try:
            engine = asyncio.run(engine_benchmarks(port, options.concurrency, options.repetitions))
        finally:
            server.stdin.close()
    report = {
        "environment": environment(options.concurrency, options.repetitions),
        "engine": engine,
        "peak_memory_mb": peak_memory_mb(),
        "analysis": analysis_benchmarks(options.repetitions),
    }
    if options.json:
        options.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print()
    for key, value in report["environment"].items():
        print(f"- {key}: {value}")
    print(f"- peak_memory_mb (engine benchmarks): {report['peak_memory_mb']}\n")
    print(table(engine), table(report["analysis"]), sep="\n\n")


if __name__ == "__main__":
    main()
