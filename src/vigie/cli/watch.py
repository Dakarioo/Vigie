"""Continuous monitoring in the foreground. The service never depends on its display."""

from __future__ import annotations

import asyncio
import signal
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.text import Text

from vigie.cli.context import stdout
from vigie.cli.render import (
    incidents_table,
    outcome_text,
    relative,
    remote,
    result_line,
    table,
)
from vigie.engine import VigieEngine
from vigie.models.config import Settings
from vigie.models.enums import IncidentState
from vigie.models.results import CheckResult, Incident
from vigie.reporting.labels import format_date, format_ms
from vigie.scheduling.lease import MonitorKind
from vigie.scheduling.service import MonitoringService
from vigie.storage.repository import Repository
from vigie.utils.clock import utc_now

_REFRESH_SECONDS = 1.0
_VISIBLE_ROWS = 10


@contextmanager
def stop_on_signals(stop: asyncio.Event) -> Iterator[None]:
    """First Ctrl+C: clean stop. Second one: immediate interruption."""
    loop = asyncio.get_running_loop()
    previous: dict[int, Any] = {}

    def handle(_number: int, _frame: object) -> None:
        if stop.is_set():
            raise KeyboardInterrupt
        loop.call_soon_threadsafe(stop.set)

    numbers = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGBREAK"):  # Windows: Ctrl+Break or closing of the group
        numbers.append(signal.SIGBREAK)
    for number in numbers:
        previous[number] = signal.signal(number, handle)
    try:
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


async def watch_sources(
    settings: Settings, *, simple: bool = False, stop: asyncio.Event | None = None
) -> None:
    console = stdout()
    interactive = console.is_terminal and not simple
    results: deque[CheckResult] = deque(maxlen=_VISIBLE_ROWS)

    def on_result(result: CheckResult) -> None:
        results.appendleft(result)
        if not interactive:
            console.print(result_line(result), markup=False, soft_wrap=True)

    own_stop = stop or asyncio.Event()
    async with VigieEngine.open(settings) as engine:
        service = MonitoringService(engine, on_result=on_result, kind=MonitorKind.CLI)
        with stop_on_signals(own_stop):
            if interactive:
                await _with_dashboard(console, engine, service, results, own_stop)
            else:
                console.print("Surveillance démarrée. Ctrl+C pour arrêter.")
                await service.run(own_stop)
    console.print("Surveillance arrêtée. Aucune source n'est plus vérifiée.")


async def _with_dashboard(
    console: Console,
    engine: VigieEngine,
    service: MonitoringService,
    results: deque[CheckResult],
    stop: asyncio.Event,
) -> None:
    runner = asyncio.create_task(service.run(stop))
    with Live(console=console, auto_refresh=False, transient=True) as live:
        while not runner.done():
            incidents = await asyncio.to_thread(_active_incidents, engine)
            live.update(
                _dashboard(service, list(results), incidents, stopping=stop.is_set()), refresh=True
            )
            await asyncio.wait([runner], timeout=_REFRESH_SECONDS)
    await runner


def _active_incidents(engine: VigieEngine) -> list[Incident]:
    with engine.database.read() as session:
        return Repository(session).incidents(
            states=[IncidentState.OPEN, IncidentState.ACKNOWLEDGED], limit=_VISIBLE_ROWS
        )


def _dashboard(
    service: MonitoringService,
    results: list[CheckResult],
    incidents: list[Incident],
    *,
    stopping: bool,
) -> RenderableType:
    now, schedule = utc_now(), service.schedule()
    running = [item for item in schedule if item.running]
    state = "Arrêt en cours" if stopping else "En marche" if service.started else "Démarrage"
    parts: list[RenderableType] = [
        Text.assemble(
            ("Vigie", "bold accent"),
            f"  {state}, {len(schedule)} source(s) active(s), "
            f"{len(running)} vérification(s) en cours, {len(incidents)} incident(s) affiché(s)",
        )
    ]
    planned = table("Prochaines vérifications", "Source", "Échéance")
    for item in schedule[:_VISIBLE_ROWS]:
        planned.add_row(
            remote(item.name), "en cours" if item.running else relative(item.next_run_at, now)
        )
    parts.append(planned)
    if results:
        last = table("Derniers résultats", "Date", "Source", "Résultat", "Réponse", "Détail")
        for result in results:
            last.add_row(
                format_date(result.finished_at),
                remote(result.source_name),
                outcome_text(result.outcome),
                format_ms(result.latency_ms) if result.latency_ms is not None else "",
                remote(result.message),
            )
        parts.append(last)
    if incidents:
        parts.append(incidents_table(incidents))
    parts.append(Text("Ctrl+C pour arrêter", style="muted"))
    return Group(*parts)
