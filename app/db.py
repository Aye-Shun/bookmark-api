"""SQLite connection handling, schema setup and the one migration."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA_VERSION = 2

TABLES = [
    """CREATE TABLE IF NOT EXISTS bookmarks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        url TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )""",
    """CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS bookmark_tags (
        bookmark_id INTEGER NOT NULL REFERENCES bookmarks(id) ON DELETE CASCADE,
        tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
        PRIMARY KEY (bookmark_id, tag_id)
    )""",
    "CREATE INDEX IF NOT EXISTS bookmark_tags_tag ON bookmark_tags(tag_id)",
]


@contextmanager
def connect(database: str | Path) -> Iterator[sqlite3.Connection]:
    """Open a connection for one unit of work and commit it if nothing fails."""
    db = sqlite3.connect(str(database), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def init_schema(database: str | Path) -> None:
    """Create the tables, moving a version 1 database (one `tag` column) to tag tables."""
    db = sqlite3.connect(str(database), timeout=10, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version < SCHEMA_VERSION:
            columns = {row[1] for row in db.execute("PRAGMA table_info(bookmarks)")}
            if "tag" in columns:
                _migrate_single_tag(db)
            for statement in TABLES:
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def _migrate_single_tag(db: sqlite3.Connection) -> None:
    # SQLite can't drop a NOT NULL column everywhere we run, so rebuild the table.
    db.execute("ALTER TABLE bookmarks RENAME TO bookmarks_v1")
    for statement in TABLES:
        db.execute(statement)
    db.execute(
        "INSERT INTO bookmarks (id, title, url, created_at) "
        "SELECT id, title, url, created_at FROM bookmarks_v1"
    )
    db.execute(
        "INSERT OR IGNORE INTO tags (name) "
        "SELECT DISTINCT lower(trim(tag)) FROM bookmarks_v1 WHERE trim(tag) != ''"
    )
    db.execute(
        "INSERT OR IGNORE INTO bookmark_tags (bookmark_id, tag_id) "
        "SELECT b.id, t.id FROM bookmarks_v1 b JOIN tags t ON t.name = lower(trim(b.tag))"
    )
    db.execute("DROP TABLE bookmarks_v1")
