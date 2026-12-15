"""Management of monitored sources and protocols."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from vigie.config.messages import describe_errors
from vigie.errors import ConfigurationError, ConflictError, NotFoundError
from vigie.models.config import ConfigFile, ProtocolConfig, Settings, SourceConfig
from vigie.protocols.presets import (
    BUILTIN_PROTOCOLS,
    deep_merge,
    resolve_protocol,
    resolve_source,
)
from vigie.security.secrets import shareable_header, shareable_url
from vigie.storage.database import Database
from vigie.storage.tables import ProtocolRow, SourceRow, SourceStateRow
from vigie.utils.clock import Clock, utc_now


@dataclass(frozen=True, slots=True)
class RegisteredSource:
    """A source as stored, along with its effective configuration."""

    config: SourceConfig
    effective: SourceConfig
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class RegisteredProtocol:
    """A protocol as stored, its complete values and the elements that depend on it."""

    config: ProtocolConfig
    effective: ProtocolConfig
    builtin: bool
    updated_at: datetime
    used_by: list[str]
    extended_by: list[str]


@dataclass(slots=True)
class ImportReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    protocols: list[str] = field(default_factory=list)


class _DryRunError(Exception):
    """Cancels the transaction of a simulated import."""


# Paths of the machine and local authorizations: they have no meaning elsewhere.
_LOCAL_SETTINGS = {"database", "log_file", "demo_server_port"}


class SourceRegistry:
    def __init__(self, database: Database, settings: Settings, clock: Clock = utc_now) -> None:
        self._database = database
        self._settings = settings
        self._clock = clock
        self._seed_protocols()

    def _seed_protocols(self) -> None:
        expected = {key: protocol.explicit() for key, protocol in BUILTIN_PROTOCOLS.items()}
        with self._database.read() as session:
            stored = {row.id: row for row in session.scalars(select(ProtocolRow))}
            outdated = [
                key
                for key, config in expected.items()
                if key not in stored or (stored[key].builtin and stored[key].config != config)
            ]
        if not outdated:
            return
        with self._database.write() as session:
            for key in outdated:
                session.merge(
                    ProtocolRow(
                        id=key, config=expected[key], builtin=True, updated_at=self._clock()
                    )
                )

    # Reading

    def protocols(self) -> dict[str, ProtocolConfig]:
        with self._database.read() as session:
            return self._protocols(session)

    @staticmethod
    def _protocols(session: Session) -> dict[str, ProtocolConfig]:
        rows = session.scalars(select(ProtocolRow).order_by(ProtocolRow.id))
        return {row.id: ProtocolConfig.model_validate(row.config) for row in rows}

    def all(self, *, enabled_only: bool = False) -> list[RegisteredSource]:
        with self._database.read() as session:
            query = select(SourceRow).order_by(SourceRow.id)
            if enabled_only:
                query = query.where(SourceRow.enabled)
            protocols = self._protocols(session)
            return [self._registered(row, protocols) for row in session.scalars(query)]

    def get(self, source_id: str) -> RegisteredSource:
        with self._database.read() as session:
            return self._registered(_row(session, source_id), self._protocols(session))

    def resolve(self, source: SourceConfig) -> SourceConfig:
        """Effective configuration of a source that is not registered yet."""
        return resolve_source(source, self.protocols(), self._settings)

    def _registered(self, row: SourceRow, protocols: dict[str, ProtocolConfig]) -> RegisteredSource:
        config = SourceConfig.model_validate({**row.config, "enabled": row.enabled})
        return RegisteredSource(
            config,
            resolve_source(config, protocols, self._settings),
            row.created_at,
            row.updated_at,
        )

    # Writing

    def add(self, source: SourceConfig) -> None:
        with self._database.write() as session:
            if session.get(SourceRow, source.id) is not None:
                raise ConflictError(f"La source « {source.id} » existe déjà.")
            self._save(session, source)

    def update(self, source_id: str, changes: dict[str, Any]) -> RegisteredSource:
        """Merge ``changes`` into the stored configuration, then validate the whole."""
        if changes.get("id", source_id) != source_id:
            raise ConfigurationError("L'identifiant d'une source ne peut pas être modifié.")
        with self._database.write() as session:
            row = _row(session, source_id)
            merged = deep_merge({**row.config, "enabled": row.enabled}, changes)
            if "format" in changes and "type" not in changes:
                merged.pop("type", None)
            try:
                source = SourceConfig.model_validate(merged)
            except ValidationError as error:
                raise ConfigurationError("Modification refusée.", describe_errors(error)) from None
            self._save(session, source)
        return self.get(source_id)

    def replace(self, source: SourceConfig) -> RegisteredSource:
        """Store a complete configuration, so that removed options really disappear."""
        with self._database.write() as session:
            _row(session, source.id)
            self._save(session, source)
        return self.get(source.id)

    def set_enabled(self, source_id: str, enabled: bool) -> bool:
        """Return False when the source was already in the requested state."""
        with self._database.write() as session:
            row = _row(session, source_id)
            if row.enabled is enabled:
                return False
            row.enabled, row.updated_at = enabled, self._clock()
            return True

    def remove(self, source_id: str) -> None:
        """Delete the source and its whole history."""
        with self._database.write() as session:
            session.delete(_row(session, source_id))

    # Protocols

    def registered_protocols(self) -> list[RegisteredProtocol]:
        with self._database.read() as session:
            rows = list(session.scalars(select(ProtocolRow).order_by(ProtocolRow.id)))
            protocols = {row.id: ProtocolConfig.model_validate(row.config) for row in rows}
            users: dict[str, list[str]] = {}
            for source_id, protocol_id in session.execute(
                select(SourceRow.id, SourceRow.protocol_id).order_by(SourceRow.id)
            ):
                users.setdefault(protocol_id, []).append(source_id)
        return [
            RegisteredProtocol(
                config=protocols[row.id],
                effective=resolve_protocol(row.id, protocols),
                builtin=row.builtin,
                updated_at=row.updated_at,
                used_by=users.get(row.id, []),
                extended_by=[key for key, item in protocols.items() if item.extends == row.id],
            )
            for row in rows
        ]

    def save_protocol(self, protocol: ProtocolConfig, *, create: bool) -> None:
        """Create or modify a custom protocol. The predefined ones are read-only."""
        with self._database.write() as session:
            row = session.get(ProtocolRow, protocol.id)
            if create and row is not None:
                raise ConflictError(f"Le protocole « {protocol.id} » existe déjà.")
            if not create and row is None:
                raise NotFoundError(f"Le protocole « {protocol.id} » n'existe pas.")
            if row is not None and row.builtin:
                raise ConflictError(
                    f"« {protocol.id} » est un protocole prédéfini. Créez un protocole qui "
                    "l'étend pour modifier ses règles."
                )
            session.merge(
                ProtocolRow(
                    id=protocol.id,
                    config=protocol.explicit(),
                    builtin=False,
                    updated_at=self._clock(),
                )
            )
            session.flush()
            self._check_consistency(session)

    def remove_protocol(self, protocol_id: str) -> None:
        with self._database.write() as session:
            row = session.get(ProtocolRow, protocol_id)
            if row is None:
                raise NotFoundError(f"Le protocole « {protocol_id} » n'existe pas.")
            if row.builtin:
                raise ConflictError(f"« {protocol_id} » est un protocole prédéfini.")
            users = list(
                session.scalars(select(SourceRow.id).where(SourceRow.protocol_id == protocol_id))
            )
            if users:
                raise ConflictError(
                    f"Le protocole « {protocol_id} » est utilisé par : {', '.join(users)}."
                )
            children = [
                key for key, item in self._protocols(session).items() if item.extends == protocol_id
            ]
            if children:
                raise ConflictError(
                    f"Le protocole « {protocol_id} » est étendu par : {', '.join(children)}."
                )
            session.delete(row)

    def _check_consistency(self, session: Session) -> None:
        """A modified protocol must stay compatible with everything that already uses it."""
        protocols = self._protocols(session)
        for key in protocols:
            resolve_protocol(key, protocols)
        for row in session.scalars(select(SourceRow)):
            self._registered(row, protocols)

    # Import and export

    def export_config(self) -> dict[str, Any]:
        """Portable configuration: no literal secret, no path of this machine."""
        with self._database.read() as session:
            protocols = [
                row.config
                for row in session.scalars(select(ProtocolRow).order_by(ProtocolRow.id))
                if not row.builtin
            ]
            rows = list(session.scalars(select(SourceRow).order_by(SourceRow.id)))
        settings = {
            key: value
            for key, value in self._settings.explicit().items()
            if key not in _LOCAL_SETTINGS
        }
        sources = []
        for row in rows:
            source = {**row.config, "url": shareable_url(row.config["url"])}
            if source.get("headers"):
                source["headers"] = {
                    name: shareable_header(name, value) for name, value in source["headers"].items()
                }
            sources.append({**source, "enabled": row.enabled})
        return {"version": 1, "settings": settings, "protocols": protocols, "sources": sources}

    def import_config(self, config: ConfigFile, *, dry_run: bool = False) -> ImportReport:
        """Create or update the declared items. Nothing is ever deleted by an import.

        With ``dry_run``, everything is checked and reported, then cancelled.
        """
        report = ImportReport()
        with contextlib.suppress(_DryRunError):
            self._import(config, report, dry_run=dry_run)
        return report

    def _import(self, config: ConfigFile, report: ImportReport, *, dry_run: bool) -> None:
        with self._database.write() as session:
            for protocol in config.protocols:
                row = session.get(ProtocolRow, protocol.id)
                explicit = protocol.explicit()
                if row is None or row.config != explicit:
                    session.merge(
                        ProtocolRow(
                            id=protocol.id,
                            config=explicit,
                            builtin=False,
                            updated_at=self._clock(),
                        )
                    )
                    report.protocols.append(protocol.id)
            session.flush()
            for source in config.sources:
                getattr(report, self._save(session, source)).append(source.id)
            self._check_consistency(session)
            if dry_run:
                raise _DryRunError

    def _save(self, session: Session, source: SourceConfig) -> str:
        resolve_source(source, self._protocols(session), self._settings)
        now = self._clock()
        explicit = source.explicit()
        explicit.pop("enabled", None)
        row = session.get(SourceRow, source.id)
        if row is None:
            session.add(
                SourceRow(
                    id=source.id,
                    name=source.name,
                    enabled=source.enabled,
                    protocol_id=source.protocol,
                    config=explicit,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.flush()
            session.add(SourceStateRow(source_id=source.id, volume_window=[]))
            return "added"
        if row.config == explicit and row.enabled is source.enabled:
            return "unchanged"
        row.name, row.enabled = source.name, source.enabled
        row.protocol_id, row.config, row.updated_at = source.protocol, explicit, now
        return "updated"


def _row(session: Session, source_id: str) -> SourceRow:
    row = session.get(SourceRow, source_id)
    if row is None:
        raise NotFoundError(f"La source « {source_id} » n'existe pas.")
    return row
