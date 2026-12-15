"""Alembic environment.

At runtime, ``Database.upgrade`` provides the connection. For development commands run from
the repository (``alembic revision --autogenerate``), the database comes from VIGIE_DATABASE.
"""

from __future__ import annotations

import os
from typing import Any, Literal

from alembic import context
from sqlalchemy import create_engine

from vigie.storage.tables import Base, UTCDateTime


def render_item(kind: str, item: Any, _context: Any) -> str | Literal[False]:
    if kind == "type" and isinstance(item, UTCDateTime):
        return "sa.DateTime()"
    return False


def run(connection: Any) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    run(provided)
else:
    engine = create_engine(f"sqlite:///{os.environ.get('VIGIE_DATABASE', 'data/vigie.db')}")
    with engine.begin() as own_connection:
        run(own_connection)
