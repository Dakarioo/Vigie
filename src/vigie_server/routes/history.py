"""Mutations, incidents and exports."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from vigie.models.enums import IncidentCategory, IncidentState, MutationKind, Severity
from vigie.models.results import CheckResult, Incident, SchemaMutation
from vigie.reporting.exports import to_csv
from vigie.storage.queries import (
    IncidentFilter,
    IncidentSort,
    MutationFilter,
    Window,
    count_incidents,
    find_checks,
    find_incidents,
    find_mutations,
    get_mutation,
)
from vigie.storage.repository import Repository
from vigie.utils.durations import parse_duration
from vigie_server.routes.common import MAX_PERIOD, WindowDep, WorkspaceDep, download
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import (
    IncidentDecision,
    IncidentPage,
    IncidentSummary,
    MutationPage,
)

router = APIRouter()

# Lists cover the whole history unless a period is chosen.
OptionalPeriod = Annotated[str | None, Query(pattern=r"^\d{1,4}(min|m|h|d|j)$")]


def _since(workspace: Workspace, period: str | None) -> datetime | None:
    if period is None:
        return None
    return workspace.engine.clock() - min(timedelta(seconds=parse_duration(period)), MAX_PERIOD)


def _mutation_filter(
    workspace: WorkspaceDep,
    source_id: str | None = None,
    reference: Literal["previous", "baseline"] | None = None,
    active: bool = False,
    severity: Annotated[list[Severity] | None, Query()] = None,
    kind: Annotated[list[MutationKind] | None, Query()] = None,
    period: OptionalPeriod = None,
    q: Annotated[str, Query(max_length=200)] = "",
) -> MutationFilter:
    return MutationFilter(
        source_id, reference, active, severity or (), kind or (), _since(workspace, period), q
    )


def _incident_filter(
    workspace: WorkspaceDep,
    source_id: str | None = None,
    state: Annotated[list[IncidentState] | None, Query()] = None,
    category: Annotated[list[IncidentCategory] | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    period: OptionalPeriod = None,
    q: Annotated[str, Query(max_length=200)] = "",
) -> IncidentFilter:
    return IncidentFilter(
        source_id, state or (), category or (), severity or (), _since(workspace, period), q
    )


MutationFilterDep = Annotated[MutationFilter, Depends(_mutation_filter)]
IncidentFilterDep = Annotated[IncidentFilter, Depends(_incident_filter)]


@router.get("/mutations", tags=["mutations"], operation_id="list_mutations")
def mutations(
    workspace: WorkspaceDep, window: WindowDep, criteria: MutationFilterDep
) -> MutationPage:
    with workspace.engine.database.read() as session:
        page = find_mutations(session, window, criteria)
    return MutationPage(items=page.items, total=page.total)


@router.get("/mutations/{mutation_id}", tags=["mutations"], operation_id="get_mutation")
def mutation(workspace: WorkspaceDep, mutation_id: int) -> SchemaMutation:
    with workspace.engine.database.read() as session:
        return get_mutation(session, mutation_id)


@router.get("/incidents", tags=["incidents"], operation_id="list_incidents")
def incidents(
    workspace: WorkspaceDep,
    window: WindowDep,
    criteria: IncidentFilterDep,
    sort: IncidentSort = "last_observed",
    order: Literal["asc", "desc"] = "desc",
) -> IncidentPage:
    with workspace.engine.database.read() as session:
        page = find_incidents(session, window, criteria, sort, descending=order == "desc")
    return IncidentPage(items=page.items, total=page.total)


@router.get("/incidents/summary", tags=["incidents"], operation_id="incident_summary")
def summary(workspace: WorkspaceDep, criteria: IncidentFilterDep) -> IncidentSummary:
    with workspace.engine.database.read() as session:
        totals = count_incidents(session, criteria)
    return IncidentSummary(
        by_state=totals.by_state, by_category=totals.by_category, by_severity=totals.by_severity
    )


@router.get("/incidents/{incident_id}", tags=["incidents"], operation_id="get_incident")
def incident(workspace: WorkspaceDep, incident_id: int) -> Incident:
    with workspace.engine.database.read() as session:
        return Repository(session).incident(incident_id)


@router.post(
    "/incidents/{incident_id}/acknowledge", tags=["incidents"], operation_id="acknowledge_incident"
)
def acknowledge(workspace: WorkspaceDep, incident_id: int, decision: IncidentDecision) -> Incident:
    """The incident stays active: acknowledging only says that someone takes care of it."""
    return workspace.engine.acknowledge_incident(incident_id, decision.note)


@router.post("/incidents/{incident_id}/close", tags=["incidents"], operation_id="close_incident")
def close(workspace: WorkspaceDep, incident_id: int, decision: IncidentDecision) -> Incident:
    """Manual closure, recorded as such. A defect still present opens a new incident."""
    return workspace.engine.close_incident(incident_id, decision.note)


FileFormat = Annotated[Literal["csv", "json"], Query(alias="format")]
_EVERYTHING = Window(everything=True)


def _export(
    workspace: Workspace,
    name: Literal["checks", "metrics", "mutations", "incidents"],
    items: Sequence[CheckResult | SchemaMutation | Incident],
    file_format: str,
) -> Response:
    stamp = f"{workspace.engine.clock():%Y%m%d-%H%M}"
    if file_format == "csv":
        return download(to_csv(name, items), f"vigie-{name}-{stamp}.csv", "text/csv")
    content = {"export_version": 1, name: [item.model_dump(mode="json") for item in items]}
    text = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
    return download(text, f"vigie-{name}-{stamp}.json", "application/json")


@router.get("/exports/checks", tags=["exports"], operation_id="export_checks")
def export_checks(
    workspace: WorkspaceDep,
    source_id: str | None = None,
    period: OptionalPeriod = None,
    metrics: bool = False,
    file_format: FileFormat = "csv",
) -> Response:
    workspace.heavy.spend()
    since = _since(workspace, period)
    with workspace.engine.database.read() as session:
        page = find_checks(session, _EVERYTHING, source_id=source_id, since=since)
    return _export(workspace, "metrics" if metrics else "checks", page.items, file_format)


@router.get("/exports/mutations", tags=["exports"], operation_id="export_mutations")
def export_mutations(
    workspace: WorkspaceDep, criteria: MutationFilterDep, file_format: FileFormat = "csv"
) -> Response:
    workspace.heavy.spend()
    with workspace.engine.database.read() as session:
        page = find_mutations(session, _EVERYTHING, criteria)
    return _export(workspace, "mutations", page.items, file_format)


@router.get("/exports/incidents", tags=["exports"], operation_id="export_incidents")
def export_incidents(
    workspace: WorkspaceDep, criteria: IncidentFilterDep, file_format: FileFormat = "csv"
) -> Response:
    workspace.heavy.spend()
    with workspace.engine.database.read() as session:
        page = find_incidents(session, _EVERYTHING, criteria)
    return _export(workspace, "incidents", page.items, file_format)
