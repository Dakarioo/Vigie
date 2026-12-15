"""Protocols and configuration files."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Response

from vigie.config.loader import dump_config, parse_config
from vigie.errors import ConfigurationError, NotFoundError
from vigie.models.config import ProtocolConfig
from vigie_server.routes.common import WorkspaceDep, download
from vigie_server.runtime.workspace import Workspace
from vigie_server.schemas.api import ConfigText, ImportPreview, ProtocolView
from vigie_server.services.views import protocol_views

router = APIRouter()


@router.get("/protocols", tags=["protocols"], operation_id="list_protocols")
def protocols(workspace: WorkspaceDep) -> list[ProtocolView]:
    return protocol_views(workspace)


@router.get("/protocols/{protocol_id}", tags=["protocols"], operation_id="get_protocol")
def protocol(workspace: WorkspaceDep, protocol_id: str) -> ProtocolView:
    for view in protocol_views(workspace):
        if view.effective.id == protocol_id:
            return view
    raise NotFoundError(f"Le protocole « {protocol_id} » n'existe pas.")


@router.post("/protocols", tags=["protocols"], operation_id="create_protocol", status_code=201)
async def create(workspace: WorkspaceDep, config: ProtocolConfig) -> ProtocolView:
    await asyncio.to_thread(workspace.engine.registry.save_protocol, config, create=True)
    return await asyncio.to_thread(protocol, workspace, config.id)


@router.put("/protocols/{protocol_id}", tags=["protocols"], operation_id="replace_protocol")
async def replace(
    workspace: WorkspaceDep, protocol_id: str, config: ProtocolConfig
) -> ProtocolView:
    if config.id != protocol_id:
        raise ConfigurationError("L'identifiant d'un protocole ne peut pas être modifié.")
    await asyncio.to_thread(workspace.engine.registry.save_protocol, config, create=False)
    await workspace.monitor.reload()
    return await asyncio.to_thread(protocol, workspace, protocol_id)


@router.delete(
    "/protocols/{protocol_id}", tags=["protocols"], operation_id="delete_protocol", status_code=204
)
def delete(workspace: WorkspaceDep, protocol_id: str) -> None:
    workspace.engine.registry.remove_protocol(protocol_id)


def _import(workspace: Workspace, text: str, *, dry_run: bool) -> ImportPreview:
    config = parse_config(text)
    report = workspace.engine.registry.import_config(config, dry_run=dry_run)
    return ImportPreview(
        valid=True,
        added=report.added,
        updated=report.updated,
        unchanged=report.unchanged,
        protocols=report.protocols,
        settings_ignored=bool(config.settings.model_fields_set),
    )


@router.post("/config/preview", tags=["configuration"], operation_id="preview_config")
def preview(workspace: WorkspaceDep, body: ConfigText) -> ImportPreview:
    """Validate a file and tell what its import would change, without changing anything."""
    workspace.heavy.spend()
    try:
        return _import(workspace, body.content, dry_run=True)
    except ConfigurationError as error:
        return ImportPreview(valid=False, message=error.message, problems=error.details)


@router.post("/config/import", tags=["configuration"], operation_id="import_config")
async def apply(workspace: WorkspaceDep, body: ConfigText) -> ImportPreview:
    workspace.heavy.spend()
    report = await asyncio.to_thread(_import, workspace, body.content, dry_run=False)
    await workspace.monitor.reload()
    return report


@router.get("/config/export", tags=["configuration"], operation_id="export_config")
def export(workspace: WorkspaceDep) -> Response:
    """Sources and custom protocols, without literal secret nor local path."""
    workspace.heavy.spend()
    header = (
        "# Configuration exportée par Vigie. Les secrets restent des variables d'environnement.\n"
    )
    content = header + dump_config(workspace.engine.registry.export_config())
    return download(content, "vigie-configuration.yaml", "application/yaml")
