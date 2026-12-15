"""Public entry point: collects, analyzes, evaluates and records verifications.

Typical use::

    engine = VigieEngine.from_config("config.yaml")
    async with engine:
        result = await engine.check_source("weather-api")
"""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Self

from vigie.checks.availability import check_availability, outcome_for
from vigie.checks.base import CheckEvaluation, evaluation
from vigie.checks.content import check_content, content_state
from vigie.checks.freshness import check_freshness, data_age
from vigie.checks.latency import check_latency
from vigie.checks.schema import GROUPED, check_schema
from vigie.checks.schema import RULE as SCHEMA_RULE
from vigie.checks.volume import check_volume, measured_volume
from vigie.collectors.analysis import analyze_payload, parse_http_date
from vigie.collectors.http import CollectionResult, HttpCollector, Payload, Validators
from vigie.collectors.observation import Observation
from vigie.config.loader import load_config
from vigie.errors import ConflictError
from vigie.incidents.manager import IncidentManager
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import (
    BaselineOrigin,
    CheckStatus,
    ContentState,
    DataFormat,
    ErrorKind,
    FreshnessMethod,
    IncidentCategory,
    Outcome,
    Trigger,
)
from vigie.models.results import (
    CheckResult,
    Incident,
    IncidentChange,
    Metric,
    MonitoringGap,
    ProbeResult,
    SchemaBaseline,
    SchemaMutation,
    SchemaSnapshot,
    SchemaVersion,
)
from vigie.mutations.fingerprints import canonical_json, sha256
from vigie.mutations.schema_diff import compare_schemas, is_conclusive
from vigie.security.network import Resolver, system_resolver
from vigie.sources.registry import SourceRegistry
from vigie.storage.database import Database
from vigie.storage.repository import Repository, to_incident
from vigie.storage.tables import SchemaVersionRow, SourceStateRow
from vigie.utils.clock import Clock, utc_now
from vigie.utils.logs import log_event

logger = logging.getLogger("vigie.engine")

# A Retry-After further away than this is considered a server mistake.
MAX_DEFERRAL = timedelta(hours=24)
_LEASE_MARGIN_SECONDS = 60


@dataclass(slots=True)
class _Run:
    """Identity of a verification while it is in progress."""

    source: SourceConfig
    trigger: Trigger
    started_at: datetime
    id: str = field(default_factory=lambda: f"chk_{uuid.uuid4().hex[:20]}")
    clock_start: float = field(default_factory=time.perf_counter)


@dataclass(slots=True)
class _Start:
    """Decision taken before any request is sent."""

    validators: Validators | None = None
    refusal: ErrorKind | None = None
    message: str = ""


class VigieEngine:
    """Monitoring engine, independent from any user interface."""

    def __init__(
        self,
        database: Database,
        settings: Settings | None = None,
        *,
        clock: Clock = utc_now,
        ssl_context: ssl.SSLContext | None = None,
        resolver: Resolver = system_resolver,
        env: Mapping[str, str] | None = None,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self.database = database
        self.settings = settings or Settings()
        self.clock = clock
        self.registry = SourceRegistry(database, self.settings, clock)
        self._collector: HttpCollector | None = None
        self._collector_options: dict[str, Any] = {
            "ssl_context": ssl_context,
            "resolver": resolver,
            "env": env,
            "sleep": sleep,
            "clock": clock,
        }
        self._owner = uuid.uuid4().hex
        self._writer = asyncio.Lock()
        self._running: set[str] = set()

    @classmethod
    def open(cls, settings: Settings, *, create: bool = False, **options: Any) -> Self:
        return cls(Database.open(settings.database, create=create), settings, **options)

    @classmethod
    def from_config(cls, path: str | Path, **options: Any) -> Self:
        """Open the configured database, creating it if needed, and register the sources."""
        config = load_config(path)
        engine = cls.open(config.settings, create=True, **options)
        try:
            engine.registry.import_config(config)
        except BaseException:
            engine.database.close()
            raise
        return engine

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._collector is not None:
            await self._collector.close()
            self._collector = None
        self.database.close()

    @property
    def collector(self) -> HttpCollector:
        if self._collector is None:
            self._collector = HttpCollector(self.settings, **self._collector_options)
        return self._collector

    @property
    def running(self) -> frozenset[str]:
        """Sources whose verification is in progress in this process."""
        return frozenset(self._running)

    # Verification

    async def check_all(self, trigger: Trigger = Trigger.MANUAL) -> list[CheckResult]:
        """Check every enabled source, within the configured concurrency limits."""
        sources = await asyncio.to_thread(self.registry.all, enabled_only=True)
        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(self.check_source(source.config.id, trigger))
                for source in sources
            ]
        return [task.result() for task in tasks]

    async def check_source(self, source_id: str, trigger: Trigger = Trigger.MANUAL) -> CheckResult:
        """Run one verification. A failing source gives a result, never an exception."""
        registered = await asyncio.to_thread(self.registry.get, source_id)
        run = _Run(registered.effective, trigger, self.clock())
        if source_id in self._running:
            return await self._persist(
                self._skip, run, ErrorKind.OVERLAP, "Une vérification est déjà en cours."
            )
        self._running.add(source_id)
        try:
            return await self._check(run)
        finally:
            self._running.discard(source_id)

    async def probe(self, source: SourceConfig) -> ProbeResult:
        """Try a configuration without recording anything. The network protections still apply."""
        effective = await asyncio.to_thread(self.registry.resolve, source)
        collection = await self.collector.collect(effective, None)
        payload, observation = collection.payload, None
        if payload is not None:
            observation = await asyncio.to_thread(analyze_payload, effective, payload)
        outcome, error = outcome_for(collection.error), collection.error
        message = collection.message
        if observation is not None and not observation.valid:
            outcome = Outcome.AVAILABLE_INVALID
            error, message = observation.error, observation.message
        snapshot = observation.snapshot if observation else None
        return ProbeResult(
            outcome=outcome,
            error=error,
            message=message,
            http_status=collection.http_status,
            latency_ms=payload.latency_ms if payload else None,
            final_url=collection.final_url,
            response_bytes=len(payload.body) if payload else None,
            record_count=observation.record_count if observation else None,
            records_path=observation.records_path if observation else None,
            announced_total=observation.announced_total if observation else None,
            data_timestamp=observation.data_timestamp if observation else None,
            notes=[
                note
                for note in (
                    *(observation.notes if observation else ()),
                    observation.schema_issue if observation else None,
                    observation.timestamp_issue if observation else None,
                )
                if note
            ],
            fields=snapshot.fields if snapshot else [],
        )

    async def _check(self, run: _Run) -> CheckResult:
        source = run.source
        start = await self._persist(self._begin, run)
        if start.refusal:
            return await self._persist(self._skip, run, start.refusal, start.message)
        log_event(logger, logging.DEBUG, "check.started", source_id=source.id, run_id=run.id)
        try:
            collection = await self.collector.collect(source, start.validators)
            observation = None
            if collection.payload and not collection.payload.not_modified and _reads(source):
                observation = await asyncio.to_thread(analyze_payload, source, collection.payload)
        except BaseException as error:
            # Cancelled or failed before any conclusion: say so, and free the source.
            cancelled = isinstance(error, asyncio.CancelledError)
            message = "Vérification interrompue." if cancelled else "Erreur interne de Vigie."
            self._skip(run, ErrorKind.INTERRUPTED, message, release=True)
            raise
        return await self._persist(self._finalize, run, collection, observation)

    async def _persist[**P, T](
        self, action: Callable[P, T], *args: P.args, **kwargs: P.kwargs
    ) -> T:
        """Run a short transaction in a thread. A started transaction always completes."""

        async def transaction() -> T:
            async with self._writer:
                return await asyncio.to_thread(action, *args, **kwargs)

        task = asyncio.ensure_future(transaction())
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.wait([task])
            raise

    def _begin(self, run: _Run) -> _Start:
        """Reserve the source, record the missed verifications, prepare the request."""
        source, now = run.source, run.started_at
        with self.database.write() as session:
            repository = Repository(session)
            state = repository.state(source.id)
            if state.lease_owner and state.lease_until and state.lease_until > now:
                return _Start(
                    refusal=ErrorKind.OVERLAP,
                    message="Une vérification est déjà en cours dans un autre processus.",
                )
            if state.not_before and state.not_before > now:
                return _Start(
                    refusal=ErrorKind.DEFERRED,
                    message="La source a demandé d'attendre jusqu'au "
                    f"{state.not_before:%d/%m/%Y à %H:%M:%S} UTC (Retry-After).",
                )
            state.lease_owner = self._owner
            state.lease_until = now + timedelta(seconds=_longest_duration(source))
            if run.trigger is Trigger.SCHEDULED:
                self._record_gap(repository, state, source, now)
            key = _collection_key(source)
            if state.collection_key != key:
                # Another URL or another reading: earlier observations are not comparable.
                state.collection_key = key
                state.etag = state.last_modified = None
                state.observation = state.schema_version_id = state.content_changed_at = None
                state.volume_window = []
            validators = None
            if source.conditional_requests and state.observation:
                validators = Validators(state.etag, state.last_modified)
            return _Start(validators)

    @staticmethod
    def _record_gap(
        repository: Repository, state: SourceStateRow, source: SourceConfig, now: datetime
    ) -> None:
        if state.last_run_at is None or not source.interval_seconds:
            return
        elapsed = (now - state.last_run_at).total_seconds()
        missed = int(elapsed / source.interval_seconds - 0.5)
        if missed >= 1:
            repository.add_gap(
                MonitoringGap(
                    source_id=source.id,
                    started_at=state.last_run_at,
                    ended_at=now,
                    missed_checks=missed,
                )
            )
            log_event(logger, logging.WARNING, "checks.missed", source_id=source.id, missed=missed)

    def _skip(
        self, run: _Run, error: ErrorKind, message: str, *, release: bool = False
    ) -> CheckResult:
        """Record a verification that did not take place. It proves nothing about the source."""
        result = CheckResult(
            run_id=run.id,
            source_id=run.source.id,
            source_name=run.source.name,
            trigger=run.trigger,
            started_at=run.started_at,
            finished_at=max(self.clock(), run.started_at),
            outcome=Outcome.NOT_PERFORMED,
            error=error,
            message=message,
        )
        with self.database.write() as session:
            repository = Repository(session)
            repository.add_run(result, None)
            if release:
                state = repository.state(run.source.id)
                state.lease_owner = state.lease_until = None
        self._log(run, result)
        return result

    def _finalize(
        self, run: _Run, collection: CollectionResult, observation: Observation | None
    ) -> CheckResult:
        """Evaluate every check and store everything in a single transaction."""
        with self.database.write() as session:
            result = _Evaluator(self, Repository(session), run, collection, observation).run()
        self._log(run, result)
        return result

    def _log(self, run: _Run, result: CheckResult) -> None:
        level = logging.INFO if result.outcome is Outcome.AVAILABLE else logging.WARNING
        log_event(
            logger,
            level,
            "check.finished",
            source_id=result.source_id,
            run_id=result.run_id,
            trigger=result.trigger.value,
            outcome=result.outcome.value,
            error=result.error.value if result.error else None,
            http_status=result.http_status,
            attempts=len(result.attempts),
            latency_ms=round(result.latency_ms, 1) if result.latency_ms is not None else None,
            duration_ms=round((time.perf_counter() - run.clock_start) * 1000, 1),
            mutations=len(result.recent_mutations),
        )

    # Decisions taken by the user

    def compare_with_baseline(
        self, source_id: str
    ) -> tuple[SchemaBaseline, SchemaSnapshot, list[SchemaMutation]]:
        """Gaps between the approved reference and the last valid observation."""
        source = self.registry.get(source_id).effective
        with self.database.read() as session:
            repository = Repository(session)
            baseline = repository.active_baseline(source_id)
            state = repository.state(source_id)
            version = _version(repository, state)
        if baseline is None or version is None:
            raise ConflictError(
                f"Aucune structure n'a encore été observée pour la source « {source_id} »."
            )
        snapshot = SchemaSnapshot.model_validate(version.snapshot)
        return baseline, snapshot, _drift(source, baseline, snapshot, self.clock())

    def compare_with_previous(
        self, source_id: str
    ) -> tuple[SchemaVersion, SchemaVersion, list[SchemaMutation]] | None:
        """Last structural change: the current structure and the one observed before it."""
        source = self.registry.get(source_id).effective
        with self.database.read() as session:
            repository = Repository(session)
            current = _version(repository, repository.state(source_id))
            versions = repository.versions(source_id)
        if current is None:
            return None
        previous = next((item for item in versions if item.id != current.id), None)
        if previous is None:
            return None
        latest = SchemaVersion.model_validate(current)
        config = source.checks.structure
        return (
            previous,
            latest,
            compare_schemas(
                previous.snapshot,
                latest.snapshot,
                source_id=source_id,
                reference="previous",
                detected_at=latest.first_seen_at,
                presence_tolerance=config.presence_tolerance,
                severities=config.severities,
            ),
        )

    def approve_schema(
        self, source_id: str, *, version_id: int | None = None, note: str = ""
    ) -> tuple[SchemaBaseline, list[IncidentChange]]:
        """Make an observed schema the new reference and close the incidents it explains."""
        source, now = self.registry.get(source_id).effective, self.clock()
        with self.database.write() as session:
            repository = Repository(session)
            latest = _version(repository, repository.state(source_id))
            chosen = session.get(SchemaVersionRow, version_id) if version_id else latest
            if chosen is None or chosen.source_id != source_id:
                raise ConflictError(
                    f"Aucun schéma observé ne correspond pour la source « {source_id} »."
                )
            baseline = repository.set_baseline(
                source_id,
                SchemaSnapshot.model_validate(chosen.snapshot),
                BaselineOrigin.APPROVED,
                now,
                note,
            )
            observed = SchemaSnapshot.model_validate((latest or chosen).snapshot)
            remaining = _drift(source, baseline, observed, now)
            repository.sync_baseline_mutations(source_id, remaining, set(), None, now)
            minimum = source.checks.structure.incident_min_severity.rank
            changes = IncidentManager(session, now).resolve_missing(
                source_id,
                SCHEMA_RULE,
                {item.identity for item in remaining if item.severity.rank >= minimum},
                "Nouveau schéma de référence approuvé.",
            )
        log_event(logger, logging.INFO, "baseline.approved", source_id=source_id)
        return baseline, changes

    def approve_volume(self, source_id: str) -> tuple[int, list[IncidentChange]]:
        """Accept the last observed volume as the new reference."""
        source, now = self.registry.get(source_id).effective, self.clock()
        with self.database.write() as session:
            state = Repository(session).state(source_id)
            value = None
            if state.observation:
                value = measured_volume(source.checks.volume, _restore(state.observation))
            if value is None:
                raise ConflictError(f"Aucun volume connu pour la source « {source_id} ».")
            state.volume_window = [value]
            manager = IncidentManager(session, now)
            changes = [
                change
                for rule in ("volume.decrease", "volume.increase")
                for change in manager.resolve_missing(
                    source_id, rule, set(), "Nouveau volume de référence accepté."
                )
            ]
        return value, changes

    def acknowledge_incident(self, incident_id: int, note: str = "") -> Incident:
        with self.database.write() as session:
            row = IncidentManager(session, self.clock()).acknowledge(incident_id, note)
            session.flush()
            return to_incident(row)

    def close_incident(self, incident_id: int, note: str = "") -> Incident:
        with self.database.write() as session:
            row = IncidentManager(session, self.clock()).close(incident_id, note)
            session.flush()
            return to_incident(row)

    def purge(self) -> dict[str, int]:
        """Apply the retention policy."""
        before = self.clock() - timedelta(days=self.settings.retention_days)
        with self.database.write() as session:
            deleted = Repository(session).purge(before)
        log_event(logger, logging.INFO, "history.purged", **deleted)
        return deleted


class _Evaluator:
    """Evaluation of one verification, inside its transaction."""

    def __init__(
        self,
        engine: VigieEngine,
        repository: Repository,
        run: _Run,
        collection: CollectionResult,
        observation: Observation | None,
    ) -> None:
        self._repository = repository
        self._run = run
        self._source = run.source
        self._checks = run.source.checks
        self._collection = collection
        self._payload = collection.payload
        self._state = repository.state(run.source.id)
        self._now = max(engine.clock(), run.started_at)
        self._carried = self._payload is not None and self._payload.not_modified
        self._outcome = outcome_for(collection.error)
        self._observation = self._resolve_observation(observation)
        self._evaluations: list[CheckEvaluation] = []
        self._recent: list[SchemaMutation] = []
        self._drift: list[SchemaMutation] = []
        self._version_id: int | None = None
        self._content_state: ContentState | None = None

    def _resolve_observation(self, observation: Observation | None) -> Observation | None:
        if self._carried and self._payload is not None and self._state.observation:
            # 304: the source certifies that the last valid observation is still current.
            carried = _restore(self._state.observation)
            method = self._checks.freshness.method
            if self._checks.freshness.enabled and method is FreshnessMethod.HTTP_HEADER:
                header = parse_http_date(self._payload.headers.get("last-modified"))
                carried.data_timestamp = header or carried.data_timestamp
            version = _version(self._repository, self._state)
            if version is not None and self._checks.structure.enabled:
                carried.snapshot = SchemaSnapshot.model_validate(version.snapshot)
            return carried
        if observation is None and self._outcome is Outcome.AVAILABLE_INVALID:
            return Observation(error=self._collection.error, message=self._collection.message)
        return observation

    def run(self) -> CheckResult:
        source, observation = self._source, self._observation
        error, message = self._collection.error, self._collection.message
        if observation is not None and not observation.valid:
            self._outcome = Outcome.AVAILABLE_INVALID
            error, message = observation.error, observation.message

        latency = self._payload.latency_ms if self._payload else None
        if self._checks.availability.enabled:
            self._evaluations.append(
                check_availability(self._checks.availability, self._collection)
            )
        if self._checks.latency.enabled:
            self._evaluations.append(check_latency(self._checks.latency, latency))
        if observation is not None:
            self._evaluate_content(observation)
            if source.format is not DataFormat.HTTP:
                self._evaluate_schema(observation)
                self._evaluate_volume(observation)
            if self._checks.freshness.enabled:
                self._evaluations.append(
                    check_freshness(self._checks.freshness, observation, self._now)
                )
            self._remember(observation)
        elif self._payload is None:
            self._mark_not_evaluable()

        self._state.last_run_at = self._now
        self._state.lease_owner = self._state.lease_until = None
        retry_after = self._collection.retry_after
        self._state.not_before = (
            self._now + min(timedelta(seconds=retry_after), MAX_DEFERRAL) if retry_after else None
        )

        result = CheckResult(
            run_id=self._run.id,
            source_id=source.id,
            source_name=source.name,
            trigger=self._run.trigger,
            started_at=self._run.started_at,
            finished_at=self._now,
            outcome=self._outcome,
            error=error,
            message=message,
            http_status=self._collection.http_status,
            not_modified=self._carried,
            latency_ms=latency,
            final_url=self._collection.final_url,
            attempts=self._collection.attempts,
            content_state=self._content_state,
            schema_fingerprint=observation.snapshot.fingerprint
            if observation and observation.snapshot
            else None,
            checks=[item.verdict for item in self._evaluations],
            metrics=self._metrics(),
        )
        self._repository.add_run(result, self._version_id)
        self._repository.add_mutations(self._recent, self._run.id)
        result.recent_mutations = self._recent
        if observation is not None and observation.snapshot is not None:
            self._repository.sync_baseline_mutations(
                source.id, self._drift, self._held(observation), self._run.id, self._now
            )
        result.baseline_mutations = self._drift
        result.incident_changes = IncidentManager(self._repository.session, self._now).apply(
            source.id, [rule for item in self._evaluations for rule in item.rules]
        )
        return result

    def _evaluate_content(self, observation: Observation) -> None:
        previous = self._state.observation or {}
        if self._carried:
            self._content_state = ContentState.UNCHANGED
        elif observation.valid:
            self._content_state = content_state(
                observation.normalized_hash or observation.raw_hash,
                previous.get("normalized_hash") or previous.get("raw_hash"),
                _comparable_fingerprint(observation),
                previous.get("fingerprint"),
            )
            if self._content_state is not ContentState.UNCHANGED:
                self._state.content_changed_at = self._now
        if self._checks.content.enabled:
            self._evaluations.append(
                check_content(
                    self._checks.content,
                    observation,
                    self._content_state,
                    self._state.content_changed_at,
                    self._now,
                )
            )

    def _evaluate_schema(self, observation: Observation) -> None:
        config = self._checks.structure
        if not config.enabled:
            return
        drift: list[SchemaMutation] | None = None
        snapshot = observation.snapshot
        if snapshot is not None:
            baseline = self._repository.active_baseline(self._source.id)
            if baseline is not None:
                drift = _drift(self._source, baseline, snapshot, self._now)
                self._drift = drift
            if self._carried:
                self._version_id = self._state.schema_version_id
            elif observation.valid and not observation.empty:
                self._promote(snapshot, first=baseline is None)
        self._evaluations.append(check_schema(config, observation, drift, self._held(observation)))

    def _promote(self, snapshot: SchemaSnapshot, *, first: bool) -> None:
        """Make a usable observation the last valid one. Never touches an existing reference."""
        previous = _version(self._repository, self._state)
        if previous is not None:
            config = self._checks.structure
            self._recent = compare_schemas(
                SchemaSnapshot.model_validate(previous.snapshot),
                snapshot,
                source_id=self._source.id,
                reference="previous",
                detected_at=self._now,
                presence_tolerance=config.presence_tolerance,
                severities=config.severities,
            )
        version = self._repository.record_version(self._source.id, snapshot, self._now)
        self._version_id = self._state.schema_version_id = version.id
        if first:
            self._repository.set_baseline(
                self._source.id, snapshot, BaselineOrigin.INITIAL, self._now
            )

    def _held(self, observation: Observation) -> set[str]:
        """Earlier gaps that this observation neither confirms nor refutes."""
        snapshot = observation.snapshot
        if snapshot is None:
            return set()
        held = {
            row.identity
            for row in self._repository.active_mutations(self._source.id)
            if not is_conclusive(row.field, snapshot)
        }
        return held | {GROUPED} if observation.empty else held

    def _evaluate_volume(self, observation: Observation) -> None:
        config = self._checks.volume
        if not config.enabled:
            return
        window = list(self._state.volume_window)
        item = check_volume(config, observation, window)
        self._evaluations.append(item)
        value = measured_volume(config, observation)
        accepted = item.verdict.status is CheckStatus.OK and observation.valid
        if value is not None and accepted and not self._carried:
            self._state.volume_window = [*window, value][-config.reference_window :]

    def _mark_not_evaluable(self) -> None:
        """Make it explicit that the other checks said nothing about the data."""
        for category, enabled, data_only in (
            (IncidentCategory.CONTENT, self._checks.content.enabled, False),
            (IncidentCategory.SCHEMA, self._checks.structure.enabled, True),
            (IncidentCategory.VOLUME, self._checks.volume.enabled, True),
            (IncidentCategory.FRESHNESS, self._checks.freshness.enabled, False),
        ):
            if enabled and not (data_only and self._source.format is DataFormat.HTTP):
                self._evaluations.append(
                    evaluation(category, CheckStatus.NOT_EVALUABLE, "Aucune donnée reçue.")
                )

    def _remember(self, observation: Observation) -> None:
        """Update the working memory used by the next verification."""
        if self._carried or not observation.valid:
            if not observation.valid:
                self._state.etag = self._state.last_modified = None
            return
        self._state.observation = _dump(observation)
        # Validators are only kept for a complete observation: an empty or invalid answer
        # must be downloaded again rather than confirmed by a 304.
        usable = self._payload is not None and not observation.empty
        headers = self._payload.headers if self._payload and usable else {}
        self._state.etag = headers.get("etag")
        self._state.last_modified = headers.get("last-modified")

    def _metrics(self) -> list[Metric]:
        metrics: list[Metric] = []

        def add(name: str, value: float | None, unit: str) -> None:
            if value is not None:
                metrics.append(Metric(name=name, value=float(value), unit=unit))

        payload: Payload | None = self._payload
        observation = self._observation
        if payload is not None:
            add("latency_ms", payload.latency_ms, "ms")
            add("ttfb_ms", payload.ttfb_ms, "ms")
            if not self._carried and self._source.method != "HEAD":
                add("response_bytes", len(payload.body), "octets")
                add("transferred_bytes", payload.wire_bytes, "octets")
        if observation is not None:
            if not self._carried:  # a 304 carries no new measure
                add("record_count", observation.record_count, "enregistrements")
                add("announced_total", observation.announced_total, "enregistrements")
                add("column_count", observation.column_count, "colonnes")
                if observation.snapshot is not None:
                    add("field_count", len(observation.snapshot.fields), "champs")
            if self._checks.freshness.enabled:
                add("data_age_seconds", data_age(observation, self._now), "s")
        return metrics


def _reads(source: SourceConfig) -> bool:
    """Whether at least one enabled check needs the payload."""
    checks = source.checks
    return (
        checks.structure.enabled
        or checks.volume.enabled
        or checks.freshness.enabled
        or checks.content.enabled
    )


def _longest_duration(source: SourceConfig) -> float:
    """Upper bound of a verification, after which an abandoned reservation expires."""
    retry = source.retry
    wait = max(retry.max_delay_seconds, retry.max_retry_after_seconds)
    return retry.max_attempts * ((source.timeout_seconds or 0) + wait) + _LEASE_MARGIN_SECONDS


def _collection_key(source: SourceConfig) -> str:
    """Fingerprint of everything that changes how the content is obtained or read."""
    freshness = source.checks.freshness
    return sha256(
        canonical_json(
            {
                "url": source.url,
                "method": source.method,
                "format": source.format.value,
                "headers": source.headers,
                "parsing": source.parsing.model_dump(mode="json"),
                "volatile": source.checks.content.volatile_paths,
                "schema": source.checks.structure.enabled,
                "measure": source.checks.volume.measure,
                "freshness": [
                    freshness.enabled,
                    freshness.method.value,
                    freshness.path,
                    freshness.date_format,
                    freshness.timezone,
                ],
            }
        )
    )


def _version(repository: Repository, state: SourceStateRow) -> SchemaVersionRow | None:
    if state.schema_version_id is None:
        return None
    return repository.session.get(SchemaVersionRow, state.schema_version_id)


def _drift(
    source: SourceConfig, baseline: SchemaBaseline, snapshot: SchemaSnapshot, now: datetime
) -> list[SchemaMutation]:
    config = source.checks.structure
    return compare_schemas(
        baseline.snapshot,
        snapshot,
        source_id=source.id,
        reference="baseline",
        detected_at=now,
        presence_tolerance=config.presence_tolerance,
        severities=config.severities,
    )


def _comparable_fingerprint(observation: Observation) -> str | None:
    """An empty answer shows no structure, hence no structural change either."""
    if observation.snapshot is None or observation.empty:
        return None
    return observation.snapshot.fingerprint


def _dump(observation: Observation) -> dict[str, Any]:
    moment = observation.data_timestamp
    return {
        "raw_hash": observation.raw_hash,
        "normalized_hash": observation.normalized_hash,
        "fingerprint": _comparable_fingerprint(observation),
        "record_count": observation.record_count,
        "announced_total": observation.announced_total,
        "column_count": observation.column_count,
        "malformed_rows": observation.malformed_rows,
        "data_timestamp": moment.isoformat() if moment else None,
        "timestamp_issue": observation.timestamp_issue,
    }


def _restore(stored: dict[str, Any]) -> Observation:
    moment = stored.get("data_timestamp")
    return Observation(
        raw_hash=stored.get("raw_hash"),
        normalized_hash=stored.get("normalized_hash"),
        record_count=stored.get("record_count"),
        announced_total=stored.get("announced_total"),
        column_count=stored.get("column_count"),
        malformed_rows=stored.get("malformed_rows") or 0,
        data_timestamp=datetime.fromisoformat(moment) if moment else None,
        timestamp_issue=stored.get("timestamp_issue"),
    )
