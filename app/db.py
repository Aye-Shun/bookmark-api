"""SQLite connection handling and schema setup."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3


@contextmanager
def connect(database: str | Path) -> Iterator[sqlite3.Connection]:
    """Open a connection for one unit of work and commit it if nothing fails."""
    db = sqlite3.connect(str(database), timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def init_schema(database: str | Path) -> None:
    with connect(database) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS bookmarks (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            url TEXT NOT NULL UNIQUE,
            tag TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""")
