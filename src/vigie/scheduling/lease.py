"""Guarantee that a single scheduler works on a database, whatever the process.

The per-source reservations already prevent two simultaneous verifications. This session goes
further: two schedulers would double the number of requests sent to every source.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import select

from vigie.errors import ConflictError
from vigie.models.results import ResultModel
from vigie.storage.database import Database
from vigie.storage.tables import MonitorSessionRow
from vigie.utils.clock import Clock

HEARTBEAT_SECONDS = 10
# A process killed without warning frees the database after this delay.
EXPIRY = timedelta(seconds=45)


class MonitorKind(StrEnum):
    CLI = "cli"
    APP = "app"
    LIBRARY = "library"


class StopReason(StrEnum):
    REQUESTED = "requested"
    LOST = "lost"


KINDS = {
    MonitorKind.CLI: "la commande « vigie watch »",
    MonitorKind.APP: "l'application web",
    MonitorKind.LIBRARY: "un programme Python",
}


class MonitorSession(ResultModel):
    id: int
    kind: MonitorKind
    started_at: datetime
    heartbeat_at: datetime
    stopped_at: datetime | None = None
    stop_reason: StopReason | None = None


def active_session(database: Database, now: datetime) -> MonitorSession | None:
    """Session of the scheduler currently working on the database, if any."""
    with database.read() as session:
        row = session.scalar(select(MonitorSessionRow).where(MonitorSessionRow.active))
        if row is None or _expired(row, now):
            return None
        return MonitorSession.model_validate(
            {name: getattr(row, name) for name in MonitorSession.model_fields}
        )


def _expired(row: MonitorSessionRow, now: datetime) -> bool:
    return now - row.heartbeat_at > EXPIRY


class MonitorLease:
    def __init__(self, database: Database, clock: Clock, kind: MonitorKind) -> None:
        self._database = database
        self._clock = clock
        self._kind = kind
        self._owner = uuid.uuid4().hex
        self._id: int | None = None

    def acquire(self) -> None:
        now = self._clock()
        with self._database.write() as session:
            current = session.scalar(select(MonitorSessionRow).where(MonitorSessionRow.active))
            if current is not None:
                if not _expired(current, now):
                    holder = KINDS[MonitorKind(current.kind)]
                    raise ConflictError(
                        f"Cette base est déjà surveillée par {holder} depuis le "
                        f"{current.started_at:%d/%m/%Y à %H:%M} UTC. Arrêtez cette surveillance "
                        "avant d'en démarrer une autre."
                    )
                current.active, current.stopped_at = False, current.heartbeat_at
                current.stop_reason = StopReason.LOST.value
                session.flush()
            row = MonitorSessionRow(
                owner=self._owner,
                kind=self._kind.value,
                active=True,
                started_at=now,
                heartbeat_at=now,
            )
            session.add(row)
            session.flush()
            self._id = row.id

    def renew(self) -> bool:
        """Return False when another scheduler took over, for instance after a long suspension."""
        with self._database.write() as session:
            row = session.get(MonitorSessionRow, self._id)
            if row is None or row.owner != self._owner or not row.active:
                return False
            row.heartbeat_at = self._clock()
            return True

    def release(self) -> None:
        with self._database.write() as session:
            row = session.get(MonitorSessionRow, self._id)
            if row is not None and row.owner == self._owner and row.active:
                row.active = False
                row.stopped_at = row.heartbeat_at = self._clock()
                row.stop_reason = StopReason.REQUESTED.value
