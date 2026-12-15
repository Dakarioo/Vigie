"""Parameters shared by the routes."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Query, Request, Response

from vigie.errors import ConfigurationError
from vigie.storage.queries import MAX_PAGE, Window
from vigie.utils.durations import parse_duration
from vigie_server.runtime.app_runtime import Runtime
from vigie_server.runtime.workspace import Workspace

MAX_PERIOD = timedelta(days=90)


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime = request.app.state.runtime
    return runtime


def use_main(request: Request) -> None:
    request.state.workspace = get_runtime(request).main


def use_demo(request: Request) -> None:
    request.state.workspace = get_runtime(request).demo_workspace()


def _workspace(request: Request) -> Workspace:
    workspace: Workspace = request.state.workspace
    return workspace


def _period(
    period: Annotated[
        str, Query(description="Durée : 2h, 24h, 7d, 30d.", pattern=r"^\d{1,4}(min|m|h|d|j)$")
    ] = "24h",
) -> timedelta:
    length = timedelta(seconds=parse_duration(period))
    if not timedelta(minutes=10) <= length <= MAX_PERIOD:
        raise ConfigurationError("La période doit être comprise entre 10 minutes et 90 jours.")
    return length


def _window(
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 25,
) -> Window:
    return Window(page_size, (page - 1) * page_size)


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
WorkspaceDep = Annotated[Workspace, Depends(_workspace)]
PeriodDep = Annotated[timedelta, Depends(_period)]
WindowDep = Annotated[Window, Depends(_window)]


def download(content: str, filename: str, media_type: str) -> Response:
    return Response(
        content,
        media_type=f"{media_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
