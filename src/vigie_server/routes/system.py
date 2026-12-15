"""State of the server, monitoring control, overview, journal and change feed."""

from __future__ import annotations

import asyncio
import platform
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from vigie import __version__
from vigie.analytics.journal import JournalKind, read_journal
from vigie.errors import ConflictError
from vigie_server.routes.common import PeriodDep, RuntimeDep, WorkspaceDep
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import (
    Journal,
    MonitoringStatus,
    OverviewPage,
    SweepStarted,
    SystemInfo,
)
from vigie_server.services.views import monitoring_status, overview_page

router = APIRouter()


@router.get("/system/info", tags=["system"], operation_id="system_info")
def info(workspace: WorkspaceDep, runtime: RuntimeDep) -> SystemInfo:
    settings, path = workspace.engine.settings, Path(workspace.engine.database.path)
    return SystemInfo(
        version=__version__,
        python=platform.python_version(),
        demo=workspace.demo,
        database=path.name,
        database_bytes=path.stat().st_size if path.exists() else 0,
        retention_days=settings.retention_days,
        max_concurrent_checks=settings.max_concurrent_checks,
        max_concurrent_per_host=settings.max_concurrent_per_host,
        default_timeout_seconds=settings.default_timeout_seconds,
        max_response_size_mb=settings.max_response_size_mb,
        started_at=runtime.started_at,
    )


@router.get("/monitoring", tags=["monitoring"], operation_id="monitoring_status")
def status(workspace: WorkspaceDep) -> MonitoringStatus:
    return monitoring_status(workspace)


@router.post("/monitoring/start", tags=["monitoring"], operation_id="monitoring_start")
async def start(workspace: WorkspaceDep) -> MonitoringStatus:
    await workspace.monitor.start()
    return await asyncio.to_thread(monitoring_status, workspace)


@router.post("/monitoring/stop", tags=["monitoring"], operation_id="monitoring_stop")
async def stop(workspace: WorkspaceDep) -> MonitoringStatus:
    await workspace.monitor.stop()
    return await asyncio.to_thread(monitoring_status, workspace)


@router.post(
    "/monitoring/check-all", tags=["monitoring"], operation_id="check_all", status_code=202
)
async def check_all(workspace: WorkspaceDep) -> SweepStarted:
    """Verifications run in the background and are announced by the change feed."""
    sources = await asyncio.to_thread(workspace.engine.registry.all, enabled_only=True)
    if not sources:
        raise ConflictError("Aucune source active à vérifier.")
    workspace.sweeps.spend()
    workspace.monitor.check_all()
    return SweepStarted(sources=len(sources))


@router.get("/overview", tags=["analytics"], operation_id="overview")
def overview(workspace: WorkspaceDep, period: PeriodDep) -> OverviewPage:
    return overview_page(workspace, period)


@router.get("/journal", tags=["analytics"], operation_id="journal")
def journal(
    workspace: WorkspaceDep,
    before: datetime | None = None,
    source_id: str | None = None,
    kind: Annotated[list[JournalKind] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> Journal:
    if before is not None and before.tzinfo is None:
        before = before.astimezone()
    with workspace.engine.database.read() as session:
        page = read_journal(
            session,
            before=before,
            source_id=source_id,
            kinds=set(kind) if kind else None,
            limit=limit,
        )
    return Journal(entries=page.entries, next_before=page.next_before)


@router.get("/events", tags=["system"], include_in_schema=False)
async def events(workspace: WorkspaceDep) -> StreamingResponse:
    """Server-sent events: ``status`` carries the monitoring state, ``data`` only a signal."""
    workspace.feed.ensure_capacity()
    return StreamingResponse(_stream(workspace), media_type="text/event-stream")


async def _stream(workspace: Workspace) -> AsyncIterator[str]:
    async for topic in workspace.feed.subscribe():
        if topic is None:
            yield "event: ping\ndata: {}\n\n"
        elif topic == "status":
            current = await asyncio.to_thread(monitoring_status, workspace)
            yield f"event: status\ndata: {current.model_dump_json()}\n\n"
        else:
            yield f"event: {topic}\ndata: {{}}\n\n"
