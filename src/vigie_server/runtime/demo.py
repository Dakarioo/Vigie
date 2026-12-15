"""Demonstration: the real engine, on simulated sources, in a space of its own.

Everything is separate from the user's data: temporary folder, SQLite database, settings,
sources and HTTP server. Only the engine of the demonstration may contact 127.0.0.1, and only
on the port of that server, with the mechanism already used by the tests.

The two hours displayed at first are *replayed*: each verification is really performed by the
engine on the simulated server, with a clock moved to the past. Nothing is written directly.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from vigie.demo.server import DemoServer, Step, csv_step
from vigie.engine import VigieEngine
from vigie.errors import ConflictError, NotFoundError
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import IncidentCategory, Trigger
from vigie.scheduling.lease import MonitorKind, MonitorLease
from vigie.storage.queries import IncidentFilter, Window, find_incidents
from vigie.utils.clock import to_iso, utc_now
from vigie_server.runtime.workspace import Workspace

logger = logging.getLogger("vigie.app")

INTERVAL = timedelta(minutes=5)
TICKS = 24
# The monitoring is interrupted during these ticks, to show a period without observation.
MISSED_TICKS = frozenset({8, 9})
_LIVE_STEPS = 50


class DemoState(StrEnum):
    OFF = "off"
    PREPARING = "preparing"
    READY = "ready"
    ERROR = "error"


class ReplayClock:
    """Real clock, except while the past is replayed."""

    def __init__(self) -> None:
        self.offset = timedelta()

    def __call__(self) -> datetime:
        return utc_now() + self.offset


@dataclass(frozen=True, slots=True)
class Event:
    """An event the visitor can cause on a simulated source, then cancel."""

    id: str
    source_id: str
    label: str
    cancel_label: str
    description: str


EVENTS = (
    Event(
        "catalogue-type",
        "catalogue",
        "Changer un type",
        "Rétablir la structure",
        "Le champ price du Catalogue devient un texte et un champ currency apparaît.",
    ),
    Event(
        "marees-coupure",
        "marees",
        "Couper le service",
        "Rétablir le service",
        "Marées répond HTTP 503. L'incident s'ouvre au deuxième échec consécutif.",
    ),
    Event(
        "escales-volume",
        "escales",
        "Réduire le volume",
        "Rétablir le volume",
        "Escales ne renvoie plus que 12 enregistrements sur 40.",
    ),
    Event(
        "equipages-lenteur",
        "equipages",
        "Ralentir la réponse",
        "Rétablir la vitesse",
        "Équipages répond en plus de 200 ms, au-delà de son seuil d'avertissement.",
    ),
)

_LATENCY = {"warning_ms": 400, "critical_ms": 2000}
_SOURCES: tuple[dict[str, Any], ...] = (
    {
        "id": "catalogue",
        "name": "Catalogue",
        "description": "Articles et prix. API JSON simulée.",
        "format": "json",
        "protocol": "complet",
        "parsing": {"records_path": "$.products", "total_path": "$.total"},
        "checks": {
            "availability": {"consecutive_failures": 1},
            "latency": _LATENCY,
            "freshness": {
                "enabled": True,
                "method": "field",
                "path": "$.updated_at",
                "warning_age_seconds": 1800,
                "critical_age_seconds": 3600,
            },
            "content": {"volatile_paths": ["$.updated_at"]},
        },
    },
    {
        "id": "marees",
        "name": "Marées",
        "description": "Horaires des marées. API JSON simulée.",
        "format": "json",
        "protocol": "complet",
        "checks": {"latency": _LATENCY, "freshness": {"enabled": False}},
    },
    {
        "id": "stations",
        "name": "Stations",
        "description": "Relevés météorologiques. Fichier CSV simulé.",
        "format": "csv",
        "protocol": "complet",
        "checks": {"latency": _LATENCY, "freshness": {"enabled": False}},
    },
    {
        "id": "escales",
        "name": "Escales",
        "description": "Arrivées prévues au port. API JSON simulée.",
        "format": "json",
        "protocol": "complet",
        "checks": {"latency": _LATENCY, "freshness": {"enabled": False}},
    },
    {
        "id": "equipages",
        "name": "Équipages",
        "description": "Affectations. Fichier CSV simulé, volontairement lent.",
        "format": "csv",
        "protocol": "complet",
        "checks": {
            "latency": {"warning_ms": 180, "critical_ms": 2000},
            "freshness": {"enabled": False},
        },
    },
    {
        "id": "bulletins",
        "name": "Bulletins",
        "description": "Point d'accès HTTP simulé. Seules la réponse et sa durée sont observées.",
        "format": "http",
        "protocol": "disponibilite",
        "checks": {"latency": _LATENCY},
    },
)


class DemoWorld:
    """Behaviour of the simulated sources. It never touches the results of the engine."""

    def __init__(self, server: DemoServer, clock: Callable[[], datetime]) -> None:
        self._server = server
        self._clock = clock
        self.active: set[str] = set()
        self._updated_at = clock()

    def apply(self, tick: int | None = None) -> None:
        """Prepare the answers of the next verification, or of the next ones when live."""
        if tick is None:
            # Without a tick, the last step would repeat: plan enough variations ahead.
            ticks = list(range(1, _LIVE_STEPS + 1))
        else:
            ticks = [tick]
            if tick % 3 == 1:
                self._updated_at = self._clock() - timedelta(minutes=12)
        down = "marees-coupure" in self.active
        slow = "equipages-lenteur" in self.active
        answers: dict[str, list[Step]] = {
            "/catalogue": [Step(self._catalogue, delay=0.02 + n % 7 * 0.012) for n in ticks],
            "/marees": [
                Step(b"", 503) if down else Step(self._tides(), delay=0.03 + n % 5 * 0.006)
                for n in ticks
            ],
            "/stations": [csv_step(self._stations(), delay=0.015 + n % 4 * 0.005) for n in ticks],
            "/escales": [Step(self._calls(n), delay=0.04 + n % 6 * 0.008) for n in ticks],
            "/equipages": [
                csv_step(self._crews(), delay=0.23 if slow else 0.05 + n % 3 * 0.009) for n in ticks
            ],
            "/bulletins": [Step(b"ok", content_type="text/plain", delay=0.01)],
        }
        if tick == 4:
            answers["/catalogue"] = [Step(b"", 502)]
        elif tick == 14:
            answers["/catalogue"] = [Step(self._catalogue, delay=0.52)]
        self._server.reset()
        for path, steps in answers.items():
            self._server.add(path, *steps)

    def _catalogue(self) -> bytes:
        if self._clock() - self._updated_at > timedelta(minutes=20):
            self._updated_at = self._clock() - timedelta(minutes=2)
        changed = "catalogue-type" in self.active
        products = []
        for index in range(1, 21):
            price = round(4.5 + index * 1.25, 2)
            product: dict[str, Any] = {
                "id": index,
                "name": f"Article {index}",
                "price": f"{price:.2f}" if changed else price,
                "stock": {"quantity": index * 3, "warehouse": "Nord" if index % 2 else "Sud"},
            }
            if changed:
                product["currency"] = "EUR"
            products.append(product)
        return _json({"updated_at": to_iso(self._updated_at), "total": 480, "products": products})

    def _tides(self) -> bytes:
        return _json(
            [
                {"port": port, "high": "05:42", "low": "11:58", "coefficient": 60 + index}
                for index, port in enumerate(("Brest", "Le Havre", "Lorient", "Saint-Malo") * 4)
            ]
        )

    def _calls(self, tick: int) -> bytes:
        count = 12 if "escales-volume" in self.active else 40 - tick % 3
        return _json(
            {
                "calls": [
                    {"ship": f"Navire {index}", "dock": f"Q{index % 6 + 1}", "tonnage": 900 + index}
                    for index in range(count)
                ]
            }
        )

    @staticmethod
    def _stations() -> str:
        lines = [f"ST-{index:02d},{12 + index % 9 / 2},{index % 360}" for index in range(48)]
        return "\n".join(("station,temperature,vent", *lines)) + "\n"

    @staticmethod
    def _crews() -> str:
        lines = [
            f"{index},Équipier {index},{'pont' if index % 2 else 'machine'}"
            for index in range(1, 33)
        ]
        return "\n".join(("matricule,nom,poste", *lines)) + "\n"


def _json(document: Any) -> bytes:
    return json.dumps(document, ensure_ascii=False).encode()


class DemoSpace:
    def __init__(self, *, ticks: int = TICKS) -> None:
        self.state = DemoState.OFF
        self.error: str | None = None
        self.progress = 0.0
        self.replayed_from: datetime | None = None
        self.workspace: Workspace | None = None
        self._ticks = ticks
        self._folder: Path | None = None
        self._server: DemoServer | None = None
        self._world: DemoWorld | None = None
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    @property
    def active_events(self) -> frozenset[str]:
        return frozenset(self._world.active) if self._world else frozenset()

    async def start(self) -> None:
        async with self._lock:
            if self.state in (DemoState.PREPARING, DemoState.READY):
                return
            await self._open()

    async def reset(self) -> None:
        """Start again from the beginning. Only the demonstration data are deleted."""
        async with self._lock:
            await self._dispose()
            await self._open()

    async def stop(self) -> None:
        async with self._lock:
            await self._dispose()

    async def _open(self) -> None:
        self.state, self.error, self.progress = DemoState.PREPARING, None, 0.0
        self._task = asyncio.create_task(self._prepare())

    async def _prepare(self) -> None:
        try:
            self._folder = Path(tempfile.mkdtemp(prefix="vigie-demo-"))
            self._server = await DemoServer(scenarios={}).start()
            clock = ReplayClock()
            settings = Settings(
                database=str(self._folder / "demonstration.db"),
                demo_server_port=self._server.port,
                log_file=None,
                default_timeout_seconds=5,
                max_concurrent_per_host=6,
                max_concurrent_checks=6,
            )
            engine = await asyncio.to_thread(
                VigieEngine.open, settings, create=True, clock=clock, env={}
            )
            workspace = Workspace(engine, demo=True)
            # Known before the replay, so that a cancellation releases everything.
            self._pending = workspace
            self._world = DemoWorld(self._server, clock)
            for source in _SOURCES:
                config = {
                    **source,
                    "url": self._server.url(f"/{source['id']}"),
                    "interval_seconds": int(INTERVAL.total_seconds()),
                    "retry": {"max_attempts": 1},
                }
                engine.registry.add(SourceConfig.model_validate(config))
            await self._replay(engine, clock)
            await workspace.monitor.start()
            self.workspace, self.state, self.progress = workspace, DemoState.READY, 1.0
        except Exception:
            logger.exception("demo.failed")
            self.state = DemoState.ERROR
            self.error = "La démonstration n'a pas pu être préparée."

    _pending: Workspace | None = None

    async def _replay(self, engine: VigieEngine, clock: ReplayClock) -> None:
        assert self._world is not None  # noqa: S101
        world = self._world
        # The middle of each slot, so that a verification never falls on a boundary.
        now = utc_now()
        past = timedelta(seconds=now.timestamp() % INTERVAL.total_seconds())
        last = now - past - INTERVAL / 2
        self.replayed_from = last - (self._ticks - 1) * INTERVAL
        identifiers = [source["id"] for source in _SOURCES]
        lease: MonitorLease | None = None
        for tick in range(self._ticks):
            self.progress = tick / self._ticks
            clock.offset = self.replayed_from + tick * INTERVAL - utc_now()
            remaining = self._ticks - tick
            if tick in MISSED_TICKS and remaining > 5:
                if lease:
                    lease.release()
                    lease = None
                continue
            if lease is None:
                lease = MonitorLease(engine.database, clock, MonitorKind.APP)
                lease.acquire()
            lease.renew()
            if remaining == 10:
                world.active.add("equipages-lenteur")
            if remaining == 5:
                world.active.add("catalogue-type")
            if remaining == 4:
                world.active.add("escales-volume")
            if remaining == 2:
                world.active.add("marees-coupure")
            world.apply(tick)
            await asyncio.gather(
                *(engine.check_source(source, Trigger.SCHEDULED) for source in identifiers)
            )
            if remaining == 3:
                clock.offset += timedelta(minutes=1)
                self._acknowledge(engine)
        if lease:
            lease.release()
        clock.offset = timedelta()
        world.apply()

    @staticmethod
    def _acknowledge(engine: VigieEngine) -> None:
        with engine.database.read() as session:
            found = find_incidents(
                session, Window(1), IncidentFilter(categories=[IncidentCategory.SCHEMA])
            )
        for incident in found.items:
            engine.acknowledge_incident(incident.id, "Signalé à l'équipe qui publie le Catalogue.")

    async def trigger(self, event_id: str, active: bool) -> None:
        """Change the behaviour of a simulated source, then let the engine observe it."""
        event = next((item for item in EVENTS if item.id == event_id), None)
        if event is None:
            raise NotFoundError("Cet événement de démonstration n'existe pas.")
        if self.workspace is None or self._world is None:
            raise ConflictError("Le mode démonstration n'est pas démarré.")
        if active:
            self._world.active.add(event.id)
        else:
            self._world.active.discard(event.id)
        self._world.apply()
        await self.workspace.engine.check_source(event.source_id)

    async def _dispose(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.wait([self._task])
        self._task = None
        workspace = self.workspace or self._pending
        self.workspace = self._pending = self._world = None
        self.state, self.progress, self.replayed_from = DemoState.OFF, 0.0, None
        if workspace:
            await workspace.close()
        if self._server:
            await self._server.stop()
            self._server = None
        if self._folder:
            folder, self._folder = self._folder, None
            await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
