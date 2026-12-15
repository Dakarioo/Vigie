"""Sources: management, verification, measures, structure and report."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from vigie.analytics.overview import SourceStatus
from vigie.errors import ConfigurationError
from vigie.models.config import SourceConfig
from vigie.models.enums import DataFormat, Outcome, Trigger
from vigie.models.results import CheckResult, ProbeResult
from vigie.reporting.markdown import build_report
from vigie.security.secrets import MASK
from vigie.storage.queries import find_checks, get_check
from vigie.storage.repository import Repository
from vigie.utils.text import fold
from vigie_server.routes.common import PeriodDep, WindowDep, WorkspaceDep, download
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import (
    ApproveSchema,
    CheckDetail,
    CheckPage,
    SchemaApproved,
    SchemaView,
    SignalsView,
    SourceDetail,
    SourcePage,
    StructureComparison,
    VolumeApproved,
)
from vigie_server.services.views import (
    SourceViews,
    baseline_brief,
    compare,
    restore_masked,
    signals_view,
    source_detail,
    version_brief,
)

router = APIRouter(tags=["sources"])

SourceSort = Literal[
    "name", "status", "last_check", "latency", "availability", "incidents", "interval"
]
_DAY = timedelta(days=1)


@router.get("/sources", operation_id="list_sources")
def list_sources(
    workspace: WorkspaceDep,
    window: WindowDep,
    q: Annotated[str, Query(max_length=200)] = "",
    status: Annotated[list[SourceStatus] | None, Query()] = None,
    data_format: Annotated[list[DataFormat] | None, Query(alias="format")] = None,
    protocol: str | None = None,
    sort: SourceSort = "name",
    order: Literal["asc", "desc"] = "asc",
) -> SourcePage:
    """Availability and timelines cover the last 24 hours."""
    with workspace.engine.database.read() as session:
        views = SourceViews(workspace, session, _DAY)
        text = fold(q.strip())
        keys = [
            key
            for key, source in views.sources.items()
            if (not text or text in fold(f"{key} {source.config.name} {source.config.url}"))
            and (not status or views.states[key].status in status)
            and (not data_format or source.config.format in data_format)
            and (protocol is None or (source.config.protocol or "") == protocol)
        ]
        keys.sort(key=lambda key: fold(views.sources[key].config.name))
        timelines = views.timelines(keys) if sort == "availability" else {}

        def measure(key: str) -> float | None:
            state = views.states[key]
            check = state.last_check
            match sort:
                case "status":
                    return views.by_urgency_rank(key)
                case "last_check":
                    return check.started_at.timestamp() if check else None
                case "latency":
                    return check.latency_ms if check else None
                case "availability":
                    return timelines[key].availability
                case "incidents":
                    return state.active_incidents
                case "interval":
                    return views.sources[key].effective.interval_seconds
            return None

        descending = order == "desc"
        if sort == "name":
            keys = keys[::-1] if descending else keys
        else:
            # Unknown values always come last, whatever the order.
            measured = {key: value for key in keys if (value := measure(key)) is not None}
            known = sorted(measured, key=measured.__getitem__, reverse=descending)
            keys = known + [key for key in keys if key not in measured]
        page = keys[window.offset : window.offset + window.limit]
        timelines = timelines or views.timelines(page)
        return SourcePage(
            items=[views.view(key, timelines.get(key)) for key in page],
            total=len(keys),
            configured=len(views.sources),
        )


async def _change[T](workspace: Workspace, action: Callable[[], T]) -> T:
    """Apply a modification, then let the scheduler take it into account."""
    result = await asyncio.to_thread(action)
    await workspace.monitor.reload()
    return result


@router.post("/sources", operation_id="create_source", status_code=201)
async def create(workspace: WorkspaceDep, config: SourceConfig) -> SourceDetail:
    _refuse_masked(config)
    await _change(workspace, lambda: workspace.engine.registry.add(config))
    return await asyncio.to_thread(source_detail, workspace, config.id, _DAY)


@router.post("/sources/probe", operation_id="probe_source")
async def probe(workspace: WorkspaceDep, config: SourceConfig) -> ProbeResult:
    """Send one request with this configuration. Nothing is recorded."""
    sources = await asyncio.to_thread(workspace.engine.registry.all)
    stored = next((item.config for item in sources if item.config.id == config.id), None)
    if stored is not None:
        config = restore_masked(config, stored)
    _refuse_masked(config)
    workspace.probes.spend()
    async with workspace.probing:
        return await workspace.engine.probe(config)


@router.get("/sources/{source_id}", operation_id="get_source")
def detail(workspace: WorkspaceDep, source_id: str) -> SourceDetail:
    return source_detail(workspace, source_id, _DAY)


@router.put("/sources/{source_id}", operation_id="replace_source")
async def replace(workspace: WorkspaceDep, source_id: str, config: SourceConfig) -> SourceDetail:
    if config.id != source_id:
        raise ConfigurationError("L'identifiant d'une source ne peut pas être modifié.")
    stored = await asyncio.to_thread(workspace.engine.registry.get, source_id)
    restored = restore_masked(config, stored.config)
    _refuse_masked(restored)
    await _change(workspace, lambda: workspace.engine.registry.replace(restored))
    return await asyncio.to_thread(source_detail, workspace, source_id, _DAY)


@router.delete("/sources/{source_id}", operation_id="delete_source", status_code=204)
async def delete(workspace: WorkspaceDep, source_id: str) -> None:
    """Delete the source with its whole history."""
    await _change(workspace, lambda: workspace.engine.registry.remove(source_id))


@router.post("/sources/{source_id}/enable", operation_id="enable_source")
async def enable(workspace: WorkspaceDep, source_id: str) -> SourceDetail:
    await _change(workspace, lambda: workspace.engine.registry.set_enabled(source_id, True))
    return await asyncio.to_thread(source_detail, workspace, source_id, _DAY)


@router.post("/sources/{source_id}/disable", operation_id="disable_source")
async def disable(workspace: WorkspaceDep, source_id: str) -> SourceDetail:
    await _change(workspace, lambda: workspace.engine.registry.set_enabled(source_id, False))
    return await asyncio.to_thread(source_detail, workspace, source_id, _DAY)


@router.post("/sources/{source_id}/check", operation_id="check_source")
async def check(workspace: WorkspaceDep, source_id: str) -> CheckResult:
    await asyncio.to_thread(workspace.engine.registry.get, source_id)
    workspace.checks.spend()
    return await workspace.engine.check_source(source_id, Trigger.MANUAL)


@router.get("/sources/{source_id}/checks", operation_id="list_checks")
def checks(
    workspace: WorkspaceDep,
    source_id: str,
    window: WindowDep,
    outcome: Annotated[list[Outcome] | None, Query()] = None,
) -> CheckPage:
    workspace.engine.registry.get(source_id)
    with workspace.engine.database.read() as session:
        page = find_checks(session, window, source_id=source_id, outcomes=outcome or ())
    return CheckPage(items=page.items, total=page.total)


@router.get("/checks/{run_id}", operation_id="get_check")
def one_check(workspace: WorkspaceDep, run_id: str) -> CheckDetail:
    with workspace.engine.database.read() as session:
        result, mutations = get_check(session, run_id)
    return CheckDetail(check=result, mutations=mutations)


@router.get("/sources/{source_id}/signals", operation_id="get_signals")
def signals(workspace: WorkspaceDep, source_id: str, period: PeriodDep) -> SignalsView:
    return signals_view(workspace, source_id, period)


@router.get("/sources/{source_id}/schema", operation_id="get_schema")
def schema(workspace: WorkspaceDep, source_id: str) -> SchemaView:
    workspace.engine.registry.get(source_id)
    with workspace.engine.database.read() as session:
        repository = Repository(session)
        versions = repository.versions(source_id)
        baselines = repository.baselines(source_id)
        current = repository.state(source_id).schema_version_id
    active = next((item for item in baselines if item.superseded_at is None), None)
    observed = next((item for item in versions if item.id == current), None)
    return SchemaView(
        source_id=source_id,
        baseline=baseline_brief(active) if active else None,
        observed=version_brief(observed) if observed else None,
        versions=[version_brief(item) for item in versions],
        baselines=[baseline_brief(item) for item in baselines],
    )


@router.get("/sources/{source_id}/schema/comparison", operation_id="compare_schema")
def comparison(
    workspace: WorkspaceDep,
    source_id: str,
    against: Literal["baseline", "previous"] = "baseline",
) -> StructureComparison | None:
    """Null when there is nothing to compare yet."""
    workspace.engine.registry.get(source_id)
    return compare(workspace, source_id, against)


@router.post("/sources/{source_id}/schema/approve", operation_id="approve_schema")
def approve(workspace: WorkspaceDep, source_id: str, decision: ApproveSchema) -> SchemaApproved:
    baseline, changes = workspace.engine.approve_schema(
        source_id, version_id=decision.version_id, note=decision.note
    )
    return SchemaApproved(baseline=baseline_brief(baseline), incident_changes=changes)


@router.post("/sources/{source_id}/volume/approve", operation_id="approve_volume")
def approve_volume(workspace: WorkspaceDep, source_id: str) -> VolumeApproved:
    value, changes = workspace.engine.approve_volume(source_id)
    return VolumeApproved(value=value, incident_changes=changes)


@router.get("/sources/{source_id}/report", operation_id="get_report", tags=["exports"])
def report(workspace: WorkspaceDep, source_id: str, period: PeriodDep) -> Response:
    workspace.heavy.spend()
    source = workspace.engine.registry.get(source_id).effective
    end = workspace.engine.clock()
    with workspace.engine.database.read() as session:
        content = build_report(session, source, end - period, end)
    return download(content, f"vigie-{source_id}.md", "text/markdown")


def _refuse_masked(config: SourceConfig) -> None:
    if MASK in config.url or any(MASK in value for value in config.headers.values()):
        raise ConfigurationError(
            "Une valeur masquée doit être saisie de nouveau.",
            ["headers : remplacez *** par une variable d'environnement, comme ${MA_VARIABLE}"],
        )
