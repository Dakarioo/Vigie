"""Assemble what a screen needs. Every figure comes from ``vigie``, none is computed here."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vigie.analytics.history import summarize
from vigie.analytics.overview import SourceState, SourceStatus, build_overview, source_states
from vigie.analytics.stats import percentile
from vigie.analytics.timeline import (
    SourceTimeline,
    build_timelines,
    signal_series,
    slot_grid,
)
from vigie.models.config import DEFAULT_INTERVAL_SECONDS, SourceConfig
from vigie.models.enums import ContentState, IncidentState
from vigie.models.results import CheckResult, SchemaBaseline, SchemaVersion
from vigie.security.secrets import redact_url, shareable_header, shareable_url
from vigie.sources.registry import RegisteredSource
from vigie.storage.queries import MutationFilter, Window, find_mutations, pairs
from vigie.storage.repository import Repository
from vigie.storage.tables import CheckRunRow, IncidentRow, MonitorSessionRow
from vigie.utils.text import fold
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import (
    BaselineBrief,
    CheckBrief,
    CompactTimeline,
    ContentActivity,
    MonitoringStatus,
    OverviewPage,
    PlannedCheck,
    ProtocolView,
    RunningCheck,
    SignalsView,
    SourceDetail,
    SourceView,
    StructureComparison,
    VersionBrief,
    VolumeReference,
)

# Beyond this number, the Observatory refers to the list of sources.
OVERVIEW_TIMELINES = 12
_NEXT_CHECKS = 6

_URGENCY = {
    SourceStatus.UNAVAILABLE: 0,
    SourceStatus.DEGRADED: 1,
    SourceStatus.AVAILABLE: 2,
    SourceStatus.NOT_EVALUATED: 3,
    SourceStatus.DISABLED: 4,
}


def slot_count(period: timedelta) -> int:
    """Slots of a round length: 5 minutes over 2 hours, one hour over a day, then days."""
    if period <= timedelta(days=1):
        return 24
    if period <= timedelta(days=7):
        return 28
    return min(90, round(period / timedelta(days=1)))


def monitoring_status(workspace: Workspace) -> MonitoringStatus:
    engine, monitor = workspace.engine, workspace.monitor
    running = engine.running
    with engine.database.read() as session:
        names = {source.config.id: source for source in engine.registry.all()}
        last = session.scalar(select(func.max(CheckRunRow.finished_at)))
        stopped = session.scalar(select(func.max(MonitorSessionRow.stopped_at)))
        incidents = session.scalar(
            select(func.count()).where(IncidentRow.state != IncidentState.RESOLVED.value)
        )
    return MonitoringStatus(
        state=monitor.state,
        error=monitor.error,
        started_at=monitor.started_at,
        enabled_sources=sum(source.config.enabled for source in names.values()),
        running=[
            RunningCheck(source_id=key, name=names[key].config.name)
            for key in sorted(running)
            if key in names
        ],
        sweeping=monitor.sweeping,
        next_checks=[
            PlannedCheck(source_id=item.source_id, name=item.name, next_run_at=item.next_run_at)
            for item in monitor.schedule()[:_NEXT_CHECKS]
        ],
        last_check_at=last,
        last_stopped_at=stopped,
        external=monitor.external(),
        active_incidents=incidents or 0,
        server_time=engine.clock(),
    )


def compact(timeline: SourceTimeline, start: datetime, width: timedelta) -> CompactTimeline:
    return CompactTimeline(
        start=start,
        slot_seconds=width.total_seconds(),
        states=[slot.state for slot in timeline.slots],
        checks=[slot.evaluable for slot in timeline.slots],
        failures=[slot.failures for slot in timeline.slots],
        evaluable=timeline.evaluable,
        reachable=timeline.reachable,
        availability=timeline.availability,
    )


def brief(check: CheckResult) -> CheckBrief:
    return CheckBrief(
        run_id=check.run_id,
        at=check.started_at,
        outcome=check.outcome,
        error=check.error,
        message=check.message,
        http_status=check.http_status,
        latency_ms=check.latency_ms,
    )


class SourceViews:
    """Views of the sources at a given moment, sharing the same queries."""

    def __init__(self, workspace: Workspace, session: Session, period: timedelta) -> None:
        self._session = session
        self._period = period
        self._running = workspace.engine.running
        self.now = workspace.engine.clock()
        self.sources = {item.config.id: item for item in workspace.engine.registry.all()}
        self.states = source_states(session, list(self.sources.values()), self.now)
        self._planned = {item.source_id: item.next_run_at for item in workspace.monitor.schedule()}

    def timelines(self, identifiers: list[str]) -> dict[str, CompactTimeline]:
        start, width = slot_grid(self.now, self._period, slot_count(self._period))
        configs = [self.sources[key].effective for key in identifiers]
        found = build_timelines(
            self._session, configs, self.now, self._period, slot_count(self._period)
        )
        return {key: compact(value, start, width) for key, value in found.items()}

    def by_urgency_rank(self, key: str) -> int:
        return _URGENCY[self.states[key].status]

    def by_urgency(self) -> list[str]:
        return sorted(
            self.sources,
            key=lambda key: (
                self.by_urgency_rank(key),
                -self.states[key].active_incidents,
                fold(self.sources[key].config.name),
            ),
        )

    def view(self, key: str, timeline: CompactTimeline | None) -> SourceView:
        source, state = self.sources[key], self.states[key]
        return source_view(
            source, state, timeline, self._planned.get(key), running=key in self._running
        )


def source_view(
    source: RegisteredSource,
    state: SourceState,
    timeline: CompactTimeline | None,
    next_check_at: datetime | None,
    *,
    running: bool,
) -> SourceView:
    config = source.config
    return SourceView(
        id=config.id,
        name=config.name,
        description=config.description,
        url=redact_url(config.url),
        type=config.type,
        format=config.format,
        protocol=config.protocol,
        enabled=config.enabled,
        interval_seconds=source.effective.interval_seconds or DEFAULT_INTERVAL_SECONDS,
        status=state.status,
        stale=state.stale,
        running=running,
        active_incidents=state.active_incidents,
        last_check=brief(state.last_check) if state.last_check else None,
        next_check_at=next_check_at,
        timeline=timeline,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def overview_page(workspace: Workspace, period: timedelta) -> OverviewPage:
    with workspace.engine.database.read() as session:
        views = SourceViews(workspace, session, period)
        ordered = views.by_urgency()
        shown = [key for key in ordered if views.sources[key].config.enabled][:OVERVIEW_TIMELINES]
        timelines = views.timelines(shown)
        return OverviewPage(
            overview=build_overview(session, views.states, views.now, views.now - period),
            sources=[views.view(key, timelines.get(key)) for key in ordered],
            shown_timelines=len(shown),
        )


def shareable(config: SourceConfig) -> SourceConfig:
    """Copy without literal secret. References to environment variables are kept."""
    headers = {name: shareable_header(name, value) for name, value in config.headers.items()}
    return config.model_copy(update={"url": shareable_url(config.url), "headers": headers})


def source_detail(workspace: Workspace, source_id: str, period: timedelta) -> SourceDetail:
    source = workspace.engine.registry.get(source_id)
    with workspace.engine.database.read() as session:
        views = SourceViews(workspace, session, period)
        view = views.view(source_id, views.timelines([source_id])[source_id])
    explicit = source.config.explicit()
    shared = shareable(source.config)
    explicit["url"] = shared.url
    if "headers" in explicit:
        explicit["headers"] = shared.headers
    return SourceDetail(source=view, config=explicit, effective=shareable(source.effective))


def restore_masked(submitted: SourceConfig, stored: SourceConfig) -> SourceConfig:
    """A value sent back exactly as it was displayed is unchanged, masked parts included."""
    shown = shareable(stored)
    update: dict[str, object] = {}
    if submitted.url == shown.url:
        update["url"] = stored.url
    if submitted.headers:
        update["headers"] = {
            name: stored.headers[name] if shown.headers.get(name) == value else value
            for name, value in submitted.headers.items()
        }
    return submitted.model_copy(update=update)


def signals_view(workspace: Workspace, source_id: str, period: timedelta) -> SignalsView:
    engine = workspace.engine
    source = engine.registry.get(source_id).effective
    now = engine.clock()
    slots = slot_count(period)
    start, width = slot_grid(now, period, slots)
    end = now + timedelta(microseconds=1)
    with engine.database.read() as session:
        repository = Repository(session)
        timeline = build_timelines(session, [source], now, period, slots)[source_id]
        window = [float(value) for value in repository.state(source_id).volume_window]
        in_period = (
            CheckRunRow.source_id == source_id,
            CheckRunRow.started_at >= start,
            CheckRunRow.content_state.is_not(None),
        )
        counts = pairs(
            session.execute(
                select(CheckRunRow.content_state, func.count())
                .where(*in_period)
                .group_by(CheckRunRow.content_state)
            )
        )
        changes = (ContentState.DATA_CHANGED.value, ContentState.STRUCTURE_CHANGED.value)
        return SignalsView(
            source_id=source_id,
            source_name=source.name,
            format=source.format,
            start=start,
            end=now,
            summary=summarize(session, source, start, end),
            series=signal_series(session, source, start, end),
            timeline=compact(timeline, start, width),
            latest=next(iter(repository.runs(source_id, limit=1)), None),
            effective=shareable(source),
            volume_reference=VolumeReference(
                value=percentile(window, 50) if window else None, samples=len(window)
            ),
            content=ContentActivity(
                unchanged=counts.get(ContentState.UNCHANGED, 0),
                data_changed=counts.get(ContentState.DATA_CHANGED, 0),
                structure_changed=counts.get(ContentState.STRUCTURE_CHANGED, 0),
                last_change_at=session.scalar(
                    select(func.max(CheckRunRow.started_at)).where(
                        *in_period, CheckRunRow.content_state.in_(changes)
                    )
                ),
            ),
        )


def version_brief(version: SchemaVersion) -> VersionBrief:
    return VersionBrief(
        id=version.id,
        fingerprint=version.fingerprint,
        first_seen_at=version.first_seen_at,
        last_seen_at=version.last_seen_at,
        observations=version.observations,
        fields=len(version.snapshot.fields),
    )


def baseline_brief(baseline: SchemaBaseline) -> BaselineBrief:
    return BaselineBrief(
        id=baseline.id,
        origin=baseline.origin,
        fingerprint=baseline.fingerprint,
        approved_at=baseline.approved_at,
        superseded_at=baseline.superseded_at,
        note=baseline.note,
        fields=len(baseline.snapshot.fields),
    )


def compare(workspace: Workspace, source_id: str, against: str) -> StructureComparison | None:
    """Two comparisons that answer two different questions, see the methodology."""
    engine = workspace.engine
    if against == "previous":
        found = engine.compare_with_previous(source_id)
        if found is None:
            return None
        previous, current, mutations = found
        return StructureComparison(
            reference="previous",
            before=previous.snapshot,
            before_at=previous.last_seen_at,
            after=current.snapshot,
            after_at=current.last_seen_at,
            after_version_id=current.id,
            mutations=mutations,
        )
    with engine.database.read() as session:
        repository = Repository(session)
        version_id = repository.state(source_id).schema_version_id
        if version_id is None or repository.active_baseline(source_id) is None:
            return None
        version = next(item for item in repository.versions(source_id) if item.id == version_id)
        lasting = find_mutations(
            session,
            Window(everything=True),
            MutationFilter(source_id, "baseline", active_only=True),
        )
    recorded = {item.identity: item for item in lasting.items}
    baseline, snapshot, mutations = engine.compare_with_baseline(source_id)
    # The comparison is computed now: the gap itself was recorded when it was first observed.
    mutations = [recorded.get(item.identity, item) for item in mutations]
    return StructureComparison(
        reference="baseline",
        before=baseline.snapshot,
        before_at=baseline.approved_at,
        after=snapshot,
        after_at=version.last_seen_at,
        after_version_id=version.id,
        mutations=mutations,
    )


def protocol_views(workspace: Workspace) -> list[ProtocolView]:
    names = {item.config.id: item.config.name for item in workspace.engine.registry.all()}
    return [
        ProtocolView(
            config=item.config.explicit(),
            effective=item.effective,
            builtin=item.builtin,
            updated_at=item.updated_at,
            used_by=[RunningCheck(source_id=key, name=names[key]) for key in item.used_by],
            extended_by=item.extended_by,
        )
        for item in workspace.engine.registry.registered_protocols()
    ]
