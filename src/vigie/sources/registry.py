"""Management of monitored sources and protocols."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from vigie.config.messages import describe_errors
from vigie.errors import ConfigurationError, ConflictError, NotFoundError
from vigie.models.config import ConfigFile, ProtocolConfig, Settings, SourceConfig
from vigie.protocols.presets import BUILTIN_PROTOCOLS, deep_merge, resolve_source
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


@dataclass(slots=True)
class ImportReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    protocols: list[str] = field(default_factory=list)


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

    def import_config(self, config: ConfigFile) -> ImportReport:
        """Create or update the declared items. Nothing is ever deleted by an import."""
        report = ImportReport()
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
            # A modified protocol must stay compatible with the sources already using it.
            protocols = self._protocols(session)
            for row in session.scalars(select(SourceRow)):
                self._registered(row, protocols)
        return report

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
