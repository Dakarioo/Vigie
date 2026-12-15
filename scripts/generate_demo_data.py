"""Generate the recorded scenarios of the public demonstration.

    python scripts/generate_demo_data.py            # write frontend/demo-data
    python scripts/generate_demo_data.py --check    # only check the files already written

Nothing is written by hand: the real engine verifies six simulated sources, served on 127.0.0.1
only, and the answers of the real API are recorded. Each scenario continues a copy of the same
history, so that two of them can never be mixed. No public address is contacted, and the engine
keeps its usual network protections: only the port of the simulated server is authorised, with
the mechanism already used by the demonstration of the application.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import re
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from vigie import __version__
from vigie.demo.server import DemoServer
from vigie.engine import VigieEngine
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import IncidentCategory, IncidentState, Trigger
from vigie.models.results import CheckResult, Incident, SchemaMutation
from vigie.scheduling.lease import MonitorKind, MonitorLease
from vigie.storage.queries import IncidentFilter, Window, find_incidents
from vigie.utils.clock import to_iso, utc_now
from vigie_server.main import create_app
from vigie_server.runtime.app_runtime import Runtime
from vigie_server.runtime.demo import _SOURCES, INTERVAL, TICKS, DemoState, DemoWorld
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import (
    Journal,
    MonitoringStatus,
    OverviewPage,
    SchemaView,
    SignalsView,
    SourceDetail,
    StructureComparison,
)
from vigie_server.security.session import LocalSession

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "frontend" / "demo-data"
OPENAPI = ROOT / "frontend" / "src" / "api" / "openapi.json"

FORMAT = 1
API_PORT = 8710
SOURCE_PORT = 8790
# Moment of the first verification. Fixed, so that two generations display the same dates.
START = datetime(2026, 12, 15, 12, 2, 30, tzinfo=UTC)
READING_DELAY = timedelta(minutes=1)
PERIODS = ("2h", "24h", "7d", "30d", "90d")
SOURCE_SORTS = ("name", "status", "last_check", "latency", "availability", "incidents", "interval")
INCIDENT_SORTS = ("last_observed", "first_detected", "severity", "occurrences", "source")
IDENTIFIERS = tuple(source["id"] for source in _SOURCES)
MAX_TOTAL_BYTES = 12 * 1024 * 1024

ACKNOWLEDGE_NOTE = "Signalé à l'équipe qui publie le Catalogue."
APPROVE_NOTE = "Nouveau format de prix confirmé par l'équipe du Catalogue."


@dataclass(frozen=True, slots=True)
class State:
    """One recorded situation: the history of its parent, then what happens next."""

    id: str
    label: str
    parent: str | None = None
    kind: str = "event"
    action: str = ""  # button that leads here from the parent
    events: tuple[str, ...] = ()
    missed: int = 0
    ticks: int = 0


STATES = (
    State("stable", "Horizon stable", ticks=TICKS),
    State(
        "mutation",
        "Mutation de schéma",
        "stable",
        events=("catalogue-type",),
        ticks=2,
    ),
    State(
        "mutation-acquittee",
        "Mutation de schéma, incident acquitté",
        "mutation",
        "acknowledge",
        "Acquitter l'incident",
        ("catalogue-type",),
    ),
    State(
        "mutation-approuvee",
        "Mutation de schéma, structure approuvée",
        "mutation-acquittee",
        "approve",
        "Approuver la nouvelle structure",
        ("catalogue-type",),
        ticks=1,
    ),
    State(
        "mutation-retablie",
        "Mutation de schéma, structure rétablie",
        "mutation-acquittee",
        "recovery",
        "Rétablir l'ancienne structure",
        ticks=2,
    ),
    State(
        "interruption",
        "Source indisponible",
        "stable",
        events=("marees-coupure",),
        ticks=3,
    ),
    State(
        "interruption-retablie",
        "Retour à la normale",
        "interruption",
        "recovery",
        "Rétablir le service",
        ticks=2,
    ),
    State("volume", "Baisse de volumétrie", "stable", events=("escales-volume",), ticks=2),
    State(
        "volume-retabli",
        "Baisse de volumétrie, volume rétabli",
        "volume",
        "recovery",
        "Rétablir le volume",
        ticks=2,
    ),
    State("lenteur", "Ralentissement", "stable", events=("equipages-lenteur",), ticks=3),
    State(
        "lenteur-retablie",
        "Ralentissement, vitesse rétablie",
        "lenteur",
        "recovery",
        "Rétablir la vitesse",
        ticks=2,
    ),
    State("non-observee", "Période non observée", "stable", "gap", missed=5, ticks=2),
)

#: Entries of the chooser, in the order of the visit. ``links`` are addresses of the interface.
SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "state": "stable",
        "description": "Les six sources répondent et respectent leurs règles. "
        "Un incident passé, déjà résolu, reste consultable.",
        "links": [["Disponibilité des sources", "/sources"], ["Signaux", "/signaux"]],
    },
    {
        "state": "mutation",
        "description": "Le champ price du Catalogue devient un texte et un champ currency "
        "apparaît. La source répond toujours, mais sa structure a changé.",
        "links": [
            ["Comparer les structures", "/mutations?source=catalogue"],
            ["Incident de structure", "/incidents?source=catalogue"],
        ],
    },
    {
        "state": "interruption",
        "description": "Marées répond HTTP 503 trois fois de suite. "
        "L'incident s'ouvre au deuxième échec consécutif.",
        "links": [
            ["Incident de disponibilité", "/incidents?source=marees"],
            ["Signaux de Marées", "/signaux?source=marees"],
        ],
    },
    {
        "state": "volume",
        "description": "Escales ne renvoie plus que 12 enregistrements sur 40. "
        "La réponse est valide, mais incomplète.",
        "links": [
            ["Volumétrie d'Escales", "/signaux?source=escales"],
            ["Incident de volumétrie", "/incidents?source=escales"],
        ],
    },
    {
        "state": "lenteur",
        "description": "Équipages répond en plus de 200 ms, au-delà de son seuil "
        "d'avertissement de 180 ms.",
        "links": [
            ["Latence d'Équipages", "/signaux?source=equipages"],
            ["Incident de latence", "/incidents?source=equipages"],
        ],
    },
    {
        "state": "interruption-retablie",
        "description": "Marées répond de nouveau. L'incident est résolu par le moteur et "
        "son historique est conservé.",
        "links": [
            ["Incident résolu", "/incidents?source=marees&etat=resolus"],
            ["Disponibilité de Marées", "/signaux?source=marees"],
        ],
    },
    {
        "state": "non-observee",
        "description": "La surveillance a été arrêtée puis reprise. Pendant l'arrêt, aucune "
        "source n'a été vérifiée : cette période n'est ni bonne ni mauvaise.",
        "links": [
            ["Période sans observation", "/signaux?source=catalogue"],
            ["Journal de bord", "/observatoire"],
        ],
    },
)

#: What each situation must contain. The generation fails when the engine concludes otherwise.
EXPECTED: dict[str, dict[str, Any]] = {
    "stable": {},
    "mutation": {"open": {("catalogue", "schema")}, "degraded": {"catalogue"}},
    "mutation-acquittee": {"acknowledged": {("catalogue", "schema")}, "degraded": {"catalogue"}},
    "mutation-approuvee": {"resolved": {("catalogue", "schema")}},
    "mutation-retablie": {"resolved": {("catalogue", "schema")}},
    "interruption": {"open": {("marees", "availability")}, "unavailable": {"marees"}},
    "interruption-retablie": {"resolved": {("marees", "availability")}},
    "volume": {"open": {("escales", "volume")}, "degraded": {"escales"}},
    "volume-retabli": {"resolved": {("escales", "volume")}},
    "lenteur": {"open": {("equipages", "latency")}, "degraded": {"equipages"}},
    "lenteur-retablie": {"resolved": {("equipages", "latency")}},
    "non-observee": {"unobserved": True},
}


class RecordingClock:
    """Real clock moved to the recorded period, or stopped while the answers are read."""

    def __init__(self) -> None:
        self._offset = timedelta()
        self._stopped: datetime | None = None

    def __call__(self) -> datetime:
        return self._stopped or utc_now() + self._offset

    def move(self, moment: datetime) -> None:
        self._stopped, self._offset = None, moment - utc_now()

    def stop(self, moment: datetime) -> None:
        self._stopped = moment


@dataclass(slots=True)
class Branch:
    """What the next states start from."""

    database: Path
    tick: int
    last: datetime  # last verification
    now: datetime
    lease: MonitorLease
    checks: dict[str, dict[str, Any]]
    chunks: list[str]  # files of verifications, most recent first


Read = Callable[..., Awaitable[httpx.Response]]


class Recorder:
    def __init__(self, folder: Path, server: DemoServer, target: Path) -> None:
        self.folder = folder
        self.server = server
        self.target = target
        self.clock = RecordingClock()
        self.files: dict[str, dict[str, Any]] = {}
        self.states: dict[str, dict[str, Any]] = {}
        self.parity: list[dict[str, Any]] = []
        self.branches: dict[str, Branch] = {}

    def write(self, name: str, content: Any) -> str:
        """Compact file named after its content: two states share what is identical."""
        data = json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()
        digest = sha256(data).hexdigest()
        path = f"{name}-{digest[:12]}.json"
        self.files[path] = {"bytes": len(data), "sha256": digest}
        (self.target / path).write_bytes(data)
        return path

    # Recording of the history by the engine

    async def run(self, state: State) -> VigieEngine:
        database = self.folder / f"{state.id}.db"
        parent = self.branches.get(state.parent or "")
        if parent:
            with sqlite3.connect(parent.database) as origin, sqlite3.connect(database) as branch:
                origin.backup(branch)
            origin.close()
            branch.close()
        self.clock.move(parent.now if parent else START - INTERVAL)
        settings = Settings(
            database=str(database),
            demo_server_port=self.server.port,
            log_file=None,
            default_timeout_seconds=5,
            max_concurrent_per_host=6,
            max_concurrent_checks=6,
        )
        engine = VigieEngine.open(settings, create=parent is None, clock=self.clock, env={})
        if parent:
            lease = copy.copy(parent.lease)
            lease._database = engine.database
        else:
            lease = MonitorLease(engine.database, self.clock, MonitorKind.APP)
            lease.acquire()
            for source in _SOURCES:
                config = {
                    **source,
                    "url": self.server.url(f"/{source['id']}"),
                    "interval_seconds": int(INTERVAL.total_seconds()),
                    "retry": {"max_attempts": 1},
                }
                engine.registry.add(SourceConfig.model_validate(config))
        if state.kind == "acknowledge":
            for incident in self._open_schema_incidents(engine):
                engine.acknowledge_incident(incident.id or 0, ACKNOWLEDGE_NOTE)
        elif state.kind == "approve":
            engine.approve_schema("catalogue", note=APPROVE_NOTE)
        elif state.kind == "gap":
            lease.release()

        world = DemoWorld(self.server, self.clock)
        world.active.update(state.events)
        tick = parent.tick if parent else -1
        last = parent.last if parent else START - INTERVAL
        last += state.missed * INTERVAL
        for step in range(state.ticks):
            tick, last = tick + 1, last + INTERVAL
            self.clock.move(last)
            if state.kind == "gap" and step == 0:
                lease = MonitorLease(engine.database, self.clock, MonitorKind.APP)
                lease.acquire()
            lease.renew()
            world.apply(tick)
            await asyncio.gather(
                *(engine.check_source(source, Trigger.SCHEDULED) for source in IDENTIFIERS)
            )
        now = (last if state.ticks else parent.now if parent else last) + READING_DELAY
        self.clock.stop(now)
        self.branches[state.id] = Branch(
            database,
            tick,
            last,
            now,
            lease,
            dict(parent.checks) if parent else {},
            list(parent.chunks) if parent else [],
        )
        return engine

    @staticmethod
    def _open_schema_incidents(engine: VigieEngine) -> list[Incident]:
        criteria = IncidentFilter(states=[IncidentState.OPEN], categories=[IncidentCategory.SCHEMA])
        with engine.database.read() as session:
            return find_incidents(session, Window(everything=True), criteria).items

    # Reading of the API

    async def record(self, state: State, read: Read) -> None:
        async def get(path: str, **query: Any) -> Any:
            return (await read(path, **query)).json()

        async def everything(path: str, **query: Any) -> list[dict[str, Any]]:
            items: list[dict[str, Any]] = []
            while True:
                page = await get(path, page=len(items) // 200 + 1, page_size=200, **query)
                items += page["items"]
                if len(items) >= page["total"]:
                    return items

        async def lines(path: str, count: int) -> dict[str, Any]:
            """The CSV of the engine, one line per element of the list."""
            header, *rows = (await read(path, format="csv")).text.splitlines()
            if len(rows) != count:
                raise SystemExit(f"{state.id} : {path} contient {len(rows)} lignes sur {count}.")
            return {"header": header, "rows": rows}

        branch = self.branches[state.id]
        listed = await get("/sources")
        incidents = await everything("/incidents")
        mutations = await everything("/mutations")
        journal: list[dict[str, Any]] = []
        before: dict[str, Any] = {}
        while True:
            page = await get("/journal", limit=100, **before)
            journal += page["entries"]
            if page["next_before"] is None:
                break
            before = {"before": page["next_before"]}

        async def orders(path: str, sorts: tuple[str, ...]) -> dict[str, Any]:
            return {
                f"{sort}:{order}": [
                    item["id"] for item in await everything(path, sort=sort, order=order)
                ]
                for sort in sorts
                for order in ("asc", "desc")
            }

        core = {
            "now": to_iso(branch.now),
            "info": await get("/system/info"),
            "monitoring": await get("/monitoring"),
            "overview": {period: await get("/overview", period=period) for period in PERIODS},
            "sources": {
                "items": listed["items"],
                "orders": await orders("/sources", SOURCE_SORTS),
            },
            "details": {key: await get(f"/sources/{key}") for key in IDENTIFIERS},
            "schemas": {key: await get(f"/sources/{key}/schema") for key in IDENTIFIERS},
            "comparisons": {
                key: {
                    against: await get(f"/sources/{key}/schema/comparison", against=against)
                    for against in ("baseline", "previous")
                }
                for key in IDENTIFIERS
            },
            "incidents": {
                "items": incidents,
                "orders": await orders("/incidents", INCIDENT_SORTS),
                "csv": await lines("/exports/incidents", len(incidents)),
            },
            "mutations": {
                "items": mutations,
                "csv": await lines("/exports/mutations", len(mutations)),
            },
            "journal": journal,
        }
        signals = {
            key: self.write(
                "signaux",
                {period: await get(f"/sources/{key}/signals", period=period) for period in PERIODS},
            )
            for key in IDENTIFIERS
        }
        reports = self.write(
            "rapports",
            {key: (await read(f"/sources/{key}/report", period="30d")).text for key in IDENTIFIERS},
        )
        core["checks_header"] = await self._record_checks(state, branch, read, lines)
        self.states[state.id] = {
            "label": state.label,
            "now": to_iso(branch.now),
            "core": self.write("etat", core),
            "protocols": self.write("protocoles", await get("/protocols")),
            "signals": signals,
            "checks": branch.chunks,
            "reports": reports,
            "steps": [
                {"to": item.id, "kind": item.kind, "label": item.action}
                for item in STATES
                if item.parent == state.id and item.action
            ],
        }
        audit(state, core, branch.checks)
        await self._record_samples(state, read, incidents, journal)

    async def _record_checks(
        self, state: State, branch: Branch, read: Read, lines: Callable[..., Awaitable[Any]]
    ) -> str:
        """Only the verifications that the parent does not have: the past is shared."""
        listed: list[dict[str, Any]] = []
        for key in IDENTIFIERS:
            listed += (await read(f"/sources/{key}/checks", page_size=200)).json()["items"]
        exported = await lines("/exports/checks", len(listed))
        rows = {row.split(",", 1)[0]: row for row in exported["rows"]}
        new = []
        for check in listed:
            detail = (await read(f"/checks/{check['run_id']}")).json()
            if detail["check"] != check:
                raise SystemExit(f"{state.id} : deux lectures différentes d'une vérification.")
            record = {**detail, "csv": rows[check["run_id"]]}
            known = branch.checks.get(check["run_id"])
            if known is None:
                new.append(record)
            elif known != record:
                raise SystemExit(f"{state.id} : une vérification passée a changé.")
        positions = {run: position for position, run in enumerate(rows)}
        new.sort(key=lambda item: positions[item["check"]["run_id"]])
        if new:
            if any(positions[item["check"]["run_id"]] >= len(new) for item in new):
                raise SystemExit(f"{state.id} : de nouvelles vérifications précèdent le passé.")
            branch.checks.update({item["check"]["run_id"]: item for item in new})
            branch.chunks = [self.write("verifications", new), *branch.chunks]
        return str(exported["header"])

    async def _record_samples(
        self,
        state: State,
        read: Read,
        incidents: list[dict[str, Any]],
        journal: list[dict[str, Any]],
    ) -> None:
        """Real answers to filtered requests: the tests compare them with the static provider."""
        if state.id not in ("stable", "mutation-acquittee", "interruption"):
            return
        middle = journal[len(journal) // 3]["at"]
        requests: list[tuple[str, dict[str, Any]]] = [
            ("/sources", {}),
            ("/sources", {"q": "EQUIP"}),
            ("/sources", {"q": "8790/mar"}),
            ("/sources", {"status": ["degraded", "unavailable"]}),
            ("/sources", {"format": ["csv", "http"], "sort": "latency", "order": "desc"}),
            ("/sources", {"protocol": "disponibilite"}),
            ("/sources", {"sort": "status", "order": "desc", "page": 2, "page_size": 4}),
            ("/sources", {"sort": "availability"}),
            ("/sources/catalogue/checks", {"page_size": 10}),
            ("/sources/catalogue/checks", {"outcome": ["unavailable"]}),
            ("/sources/marees/checks", {"page": 2, "page_size": 10}),
            ("/incidents", {}),
            ("/incidents", {"state": ["open", "acknowledged"], "sort": "severity"}),
            ("/incidents", {"category": ["latency"], "order": "asc"}),
            ("/incidents", {"q": "CATALOGUE", "page_size": 1}),
            ("/incidents", {"q": "schema.", "period": "24h"}),
            ("/incidents", {"severity": ["high", "critical"], "sort": "source", "order": "asc"}),
            ("/incidents/summary", {}),
            ("/incidents/summary", {"source_id": "catalogue"}),
            ("/mutations", {}),
            ("/mutations", {"reference": "baseline", "active": True, "page_size": 1}),
            ("/mutations", {"kind": ["type_changed"], "period": "24h"}),
            ("/mutations", {"q": "PRICE", "severity": ["high", "critical"]}),
            ("/journal", {"limit": 9, "kind": ["incident", "mutation", "baseline", "monitoring"]}),
            ("/journal", {"limit": 9}),
            ("/journal", {"limit": 5, "before": middle, "source_id": "catalogue"}),
            ("/exports/incidents", {"format": "json", "category": ["availability"]}),
            ("/exports/incidents", {"format": "csv", "state": ["resolved"]}),
            ("/exports/mutations", {"format": "csv"}),
            ("/exports/mutations", {"format": "json", "reference": "previous"}),
            ("/exports/checks", {"format": "csv", "source_id": "marees", "period": "2h"}),
            ("/exports/checks", {"format": "json", "source_id": "stations", "period": "2h"}),
            ("/sources/marees/report", {"period": "30d"}),
            ("/overview", {"period": "2h"}),
            ("/sources/marees/signals", {"period": "24h"}),
            ("/sources/inconnue", {}),
            ("/incidents/9999", {}),
            ("/checks/inconnue", {}),
        ]
        if incidents:
            requests.append((f"/incidents/{incidents[0]['id']}", {}))
        for path, query in requests:
            response = await read(path, checked=False, **query)
            kind = response.headers["content-type"]
            self.parity.append(
                {
                    "state": state.id,
                    "path": path + (f"?{encode(query)}" if query else ""),
                    "status": response.status_code,
                    "body": response.json() if "json" in kind else response.text,
                }
            )


def encode(query: dict[str, Any]) -> str:
    pairs = [
        (name, str(item).lower() if isinstance(item, bool) else item)
        for name, value in query.items()
        for item in (value if isinstance(value, list) else [value])
    ]
    return urlencode(pairs)


# Checks of what was recorded


def audit(state: State, core: dict[str, Any], checks: dict[str, dict[str, Any]]) -> None:
    """Business coherence of one situation. Any gap stops the generation."""
    expected = EXPECTED[state.id]
    problems: list[str] = []

    def same(name: str, found: Any, wanted: Any) -> None:
        if found != wanted:
            problems.append(f"{name} : {found} au lieu de {wanted}")

    incidents = core["incidents"]["items"]
    for name in ("open", "acknowledged"):
        found = {(i["source_id"], i["category"]) for i in incidents if i["state"] == name}
        same(f"incidents {name}", found, expected.get(name, set()))
    resolved = {(i["source_id"], i["category"]) for i in incidents if i["state"] == "resolved"}
    # Every history starts with the same short interruption, which ended long before the event.
    same("incidents enregistrés", len(incidents), 1 + (state.id not in ("stable", "non-observee")))
    missing = {("catalogue", "availability")} | expected.get("resolved", set())
    missing -= resolved
    if missing:
        problems.append(f"incidents non résolus : {missing}")
    active = sum(i["state"] != "resolved" for i in incidents)
    same("total de la surveillance", core["monitoring"]["active_incidents"], active)
    statuses = {item["id"]: item["status"] for item in core["sources"]["items"]}
    for name in ("degraded", "unavailable"):
        found = {key for key, status in statuses.items() if status == name}
        same(f"sources {name}", found, expected.get(name, set()))
    for period, page in core["overview"].items():
        counts = page["overview"]
        total = counts["incidents_open"] + counts["incidents_acknowledged"]
        same(f"observatoire {period}", total, active)
        same(
            f"états {period}",
            {item["id"]: item["status"] for item in page["sources"]},
            statuses,
        )
    for key, detail in core["details"].items():
        same(f"fiche {key}", detail["source"]["status"], statuses[key])
    slots = {item["id"]: item["timeline"]["states"] for item in core["overview"]["2h"]["sources"]}
    if expected.get("unobserved"):
        for key, states in slots.items():
            if states.count("unobserved") < state.missed:
                problems.append(f"{key} : la période sans surveillance n'est pas signalée")
    elif any("unobserved" in states for states in slots.values()):
        problems.append("période non observée inattendue")
    for record in checks.values():
        if datetime.fromisoformat(record["check"]["started_at"]) < START:
            problems.append("vérification antérieure à la période enregistrée")
    if problems:
        raise SystemExit(f"Scénario {state.id} incohérent :\n  " + "\n  ".join(problems))


_FORBIDDEN = re.compile(
    r"""[A-Za-z]:\\\\|/home/|/Users/|/tmp/|AppData|BEGIN\ [A-Z ]*PRIVATE|gh[pousr]_\w{20}|AKIA\w{12}
    |Bearer\ |"authorization"|(?:\b(?!127\.0\.0\.1)\d{1,3}(?:\.\d{1,3}){3}\b)""",
    re.VERBOSE | re.IGNORECASE,
)


def check_files(target: Path) -> dict[str, Any]:
    """Integrity, contract and privacy of the files, as they will be published."""
    folder = target / "site"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    problems = []
    if manifest["format"] != FORMAT:
        problems.append("format de manifeste inconnu")
    if manifest["vigie"] != __version__:
        problems.append(f"données de Vigie {manifest['vigie']}, code {__version__}")
    if manifest["contract"]["sha256"] != contract_digest():
        problems.append("le contrat de l'API a changé depuis la génération")
    present = {path.name for path in folder.iterdir()}
    if present != {"manifest.json", *manifest["files"]}:
        raise SystemExit("Données de démonstration refusées : fichiers absents ou en trop.")
    for name, info in manifest["files"].items():
        data = (folder / name).read_bytes()
        if len(data) != info["bytes"] or sha256(data).hexdigest() != info["sha256"]:
            problems.append(f"{name} : empreinte différente")
    for path in folder.iterdir():
        if found := _FORBIDDEN.search(path.read_text(encoding="utf-8")):
            problems.append(f"{path.name} : contenu interdit, {found.group()[:12]}…")

    def load(name: str) -> Any:
        return json.loads((folder / name).read_text(encoding="utf-8"))

    states = manifest["states"]
    for scenario in manifest["scenarios"]:
        if scenario["state"] not in states:
            problems.append(f"scénario sans état : {scenario['state']}")
    for state in states.values():
        for step in state["steps"]:
            if step["to"] not in states:
                problems.append(f"étape inconnue : {step['to']}")
        core = load(state["core"])
        MonitoringStatus.model_validate(core["monitoring"])
        Journal.model_validate({"entries": core["journal"], "next_before": None})
        for page in core["overview"].values():
            OverviewPage.model_validate(page)
        for key in IDENTIFIERS:
            SourceDetail.model_validate(core["details"][key])
            SchemaView.model_validate(core["schemas"][key])
            for comparison in core["comparisons"][key].values():
                if comparison is not None:
                    StructureComparison.model_validate(comparison)
            for view in load(state["signals"][key]).values():
                SignalsView.model_validate(view)
        for incident in core["incidents"]["items"]:
            Incident.model_validate(incident)
        for mutation in core["mutations"]["items"]:
            SchemaMutation.model_validate(mutation)
        for chunk in state["checks"]:
            for record in load(chunk):
                CheckResult.model_validate(record["check"])
    total = sum(info["bytes"] for info in manifest["files"].values())
    if total > MAX_TOTAL_BYTES:
        problems.append(f"{total // 1024} Ko, au-delà de la limite")
    if problems:
        raise SystemExit("Données de démonstration refusées :\n  " + "\n  ".join(problems))
    return manifest


def contract_digest() -> str:
    # Line endings depend on the system, not on the contract.
    return sha256(OPENAPI.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


async def generate(target: Path, port: int) -> None:
    site = target / "site"
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="vigie-demo-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        main = VigieEngine.open(
            Settings(database=str(folder / "main.db"), log_file=None), create=True
        )
        runtime = Runtime(main)
        app = create_app(main, LocalSession(API_PORT, "recording"), API_PORT, runtime=runtime)
        try:
            async with (
                DemoServer(port, scenarios={}) as server,
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app),
                    base_url=f"http://127.0.0.1:{API_PORT}",
                    headers={"Authorization": "Bearer recording"},
                ) as client,
            ):
                recorder = Recorder(folder, server, site)

                async def read(path: str, *, checked: bool = True, **query: Any) -> httpx.Response:
                    response = await client.get(f"/api/demo/v1{path}?{encode(query)}")
                    if checked:
                        response.raise_for_status()
                    return response

                for state in STATES:
                    engine = await recorder.run(state)
                    workspace = Workspace(engine, demo=True)
                    runtime.demo.workspace = workspace
                    runtime.demo.state = DemoState.READY
                    try:
                        await recorder.record(state, read)
                    finally:
                        runtime.demo.workspace = None
                        await workspace.close()
                    print(f"  {state.id} : {state.label}", flush=True)
        finally:
            await runtime.close()
    manifest = {
        "format": FORMAT,
        "vigie": __version__,
        "contract": {"openapi": __version__, "sha256": contract_digest()},
        "generated_at": to_iso(utc_now()),
        "provenance": {
            "generator": "scripts/generate_demo_data.py",
            "engine": "VigieEngine",
            "statement": "Résultats calculés par le moteur Python de Vigie sur six sources "
            "simulées, servies par un serveur local de démonstration pendant la génération. "
            "Aucune API publique n'a été contactée.",
            "clock": "L'heure du moteur est décalée : les dates affichées sont celles du "
            "scénario, pas celles de la génération.",
            "constant": "Dates, contenus servis, règles, incidents, mutations et volumes.",
            "variable": "Latences, durées mesurées et identifiants des vérifications : ils "
            "changent à chaque génération.",
        },
        "sources": [
            {"id": source["id"], "name": source["name"], "description": source["description"]}
            for source in _SOURCES
        ],
        "default": "stable",
        "scenarios": [
            {**scenario, "number": number, "label": recorder.states[scenario["state"]]["label"]}
            for number, scenario in enumerate(SCENARIOS, 1)
        ],
        "states": recorder.states,
        "files": recorder.files,
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"
    (site / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
    parity = json.dumps(recorder.parity, ensure_ascii=False, separators=(",", ":"))
    (target / "parity.json").write_text(parity, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only check the existing files")
    parser.add_argument("--target", type=Path, default=TARGET)
    parser.add_argument("--port", type=int, default=SOURCE_PORT, help="simulated sources")
    options = parser.parse_args()
    if not options.check:
        asyncio.run(generate(options.target, options.port))
    manifest = check_files(options.target)
    size = sum(info["bytes"] for info in manifest["files"].values())
    print(
        f"{len(manifest['scenarios'])} scénarios, {len(manifest['states'])} états, "
        f"{len(manifest['files'])} fichiers, {size // 1024} Ko : contrôles réussis."
    )


if __name__ == "__main__":
    sys.exit(main())
