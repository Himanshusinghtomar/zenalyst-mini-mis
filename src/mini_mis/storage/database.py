"""SQLite lifecycle, transactional migrations and a single-writer process lock."""

import fcntl
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

from mini_mis.domain.errors import StorageError


@contextmanager
def writer_lock(state_dir: Path) -> Iterator[None]:
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state_dir / "run.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise StorageError(
                "Another run owns this state directory; retry when it finishes"
            ) from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def open_database(path: Path) -> Iterator[sqlite3.Connection]:
    """Enable integrity checks on every connection and apply the packaged first migration."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            migration = files("mini_mis").joinpath("storage/migrations/001_initial.sql").read_text()
            connection.executescript(
                "BEGIN IMMEDIATE;\n" + migration + "\nPRAGMA user_version=1;\nCOMMIT;"
            )
        elif version != 1:
            raise StorageError(f"Unsupported database schema version: {version}")
        yield connection
    finally:
        connection.close()
