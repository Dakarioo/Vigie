"""SQLite engine: pragmas, explicit transactions and migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import URL, Connection, Engine, create_engine, event
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from vigie.errors import ConflictError, StorageError

BUSY_TIMEOUT_MS = 10_000
MIGRATIONS = Path(__file__).parent / "migrations"


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    return config


def _configure_connection(connection: sqlite3.Connection, _record: Any) -> None:
    # Transactions are opened explicitly below: sqlite3 must not start its own.
    connection.isolation_level = None
    cursor = connection.cursor()
    cursor.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA foreign_keys = ON")
    # WAL lets the CLI read the history while the monitoring service writes.
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.execute("PRAGMA synchronous = NORMAL")
    cursor.close()


def _begin(connection: Connection) -> None:
    # Taking the write lock immediately avoids failures in the middle of a transaction
    # when another process has written since the first read.
    write = connection.get_execution_options().get("vigie_write", False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._engine: Engine = create_engine(
            URL.create("sqlite", database=str(self.path)), pool_size=5, max_overflow=20
        )
        event.listen(self._engine, "connect", _configure_connection)
        event.listen(self._engine, "begin", _begin)
        self._writer = self._engine.execution_options(vigie_write=True)
        # Reading must never write, even when a missing row is completed in memory.
        self._read_session = sessionmaker(self._engine, expire_on_commit=False, autoflush=False)
        self._write_session = sessionmaker(self._writer, expire_on_commit=False)

    @classmethod
    def open(cls, path: str | Path, *, create: bool = False) -> Database:
        """Open the database and apply pending migrations."""
        file = Path(path)
        if not file.exists():
            if not create:
                raise StorageError(
                    f"La base {file} n'existe pas encore. Lancez d'abord « vigie init »."
                )
            try:
                file.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                raise StorageError(f"Le dossier {file.parent} ne peut pas être créé.") from None
        database = cls(file)
        try:
            database.upgrade()
        except BaseException:
            database.close()
            raise
        return database

    def upgrade(self) -> None:
        config = alembic_config()
        head = ScriptDirectory.from_config(config).get_current_head()
        with _translate_errors(self.path):
            if self.revision() == head:
                return
            # A single transaction: a failed migration leaves the database unchanged.
            with self._writer.begin() as connection:
                config.attributes["connection"] = connection
                try:
                    command.upgrade(config, "head")
                except CommandError:
                    raise StorageError(
                        f"La base {self.path} provient d'une version plus récente de Vigie."
                    ) from None

    def revision(self) -> str | None:
        with self._engine.connect() as connection:
            exists = connection.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'alembic_version'"
            ).first()
            if not exists:
                return None
            row = connection.exec_driver_sql("SELECT version_num FROM alembic_version").first()
            return row[0] if row else None

    @contextmanager
    def read(self) -> Iterator[Session]:
        with _translate_errors(self.path), self._read_session() as session:
            yield session

    @contextmanager
    def write(self) -> Iterator[Session]:
        """One atomic transaction, committed on exit and rolled back on error."""
        with _translate_errors(self.path), self._write_session.begin() as session:
            yield session

    def compact(self) -> None:
        with _translate_errors(self.path), self._engine.connect() as connection:
            driver = connection.connection.driver_connection
            assert driver is not None  # noqa: S101
            connection.rollback()
            driver.execute("VACUUM")

    def close(self) -> None:
        self._engine.dispose()


@contextmanager
def _translate_errors(path: Path) -> Iterator[None]:
    try:
        yield
    except IntegrityError:
        raise ConflictError(
            "L'opération contredit les données enregistrées. Aucune modification n'a été faite."
        ) from None
    except OperationalError as error:
        reason = (
            "est utilisée par un autre processus"
            if "locked" in str(error.orig)
            else "est inaccessible ou endommagée"
        )
        raise StorageError(f"La base {path} {reason}.") from error
    except SQLAlchemyError as error:
        raise StorageError(f"La base {path} est inaccessible ou endommagée.") from error
