"""Control of the demonstration space."""

from __future__ import annotations

from fastapi import APIRouter

from vigie_server.routes.common import RuntimeDep
from vigie_server.runtime.demo import EVENTS, DemoSpace
from vigie_server.schemas.api import DemoEvent, DemoEventChange, DemoStatus

router = APIRouter(prefix="/demo", tags=["demo"])


def _status(demo: DemoSpace) -> DemoStatus:
    return DemoStatus(
        state=demo.state,
        error=demo.error,
        progress=demo.progress,
        replayed_from=demo.replayed_from,
        events=[
            DemoEvent(
                id=event.id,
                source_id=event.source_id,
                label=event.label,
                cancel_label=event.cancel_label,
                description=event.description,
                active=event.id in demo.active_events,
            )
            for event in EVENTS
        ],
    )


@router.get("", operation_id="demo_status")
async def status(runtime: RuntimeDep) -> DemoStatus:
    return _status(runtime.demo)


@router.post("/start", operation_id="demo_start")
async def start(runtime: RuntimeDep) -> DemoStatus:
    """The replay lasts a few seconds: its progress is given by the status."""
    await runtime.demo.start()
    return _status(runtime.demo)


@router.post("/reset", operation_id="demo_reset")
async def reset(runtime: RuntimeDep) -> DemoStatus:
    await runtime.demo.reset()
    return _status(runtime.demo)


@router.post("/stop", operation_id="demo_stop")
async def stop(runtime: RuntimeDep) -> DemoStatus:
    """Leave the demonstration and delete its data."""
    await runtime.demo.stop()
    return _status(runtime.demo)


@router.post("/events/{event_id}", operation_id="demo_event")
async def event(runtime: RuntimeDep, event_id: str, change: DemoEventChange) -> DemoStatus:
    await runtime.demo.trigger(event_id, change.active)
    return _status(runtime.demo)
