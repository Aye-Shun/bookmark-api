"""Everything that touches the SQLite file: transactions, tables, and the upgrade from version 1."""
from contextlib import contextmanager
import sqlite3
import unicodedata

# Stored in the file itself (PRAGMA user_version). Version 1 of this project left it at 0.
SCHEMA_VERSION = 1
LOCK_TIMEOUT = 10  # seconds to wait for another writer

TABLES = [
    """CREATE TABLE IF NOT EXISTS bookmarks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        url TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )""",
    """CREATE TABLE IF NOT EXISTS bookmark_tags (
        bookmark_id INTEGER NOT NULL REFERENCES bookmarks(id) ON DELETE CASCADE,
        tag TEXT NOT NULL,
        PRIMARY KEY (bookmark_id, tag)
    )""",
    "CREATE INDEX IF NOT EXISTS bookmark_tags_by_tag ON bookmark_tags(tag)",
]


def clean_tag(tag):
    """Tags ignore case and outer spaces, so "Python" and " python" are one tag."""
    return unicodedata.normalize("NFC", tag).strip().lower()


def fold(text):
    """Prepare text for comparing without case. SQLite only does this for A-Z."""
    return unicodedata.normalize("NFC", text).casefold()


@contextmanager
def transaction(path, write=False):
    """Run the block as one transaction on its own connection.

    Writers take the lock at the start, so nothing can change between a check and the write
    after it. If the block raises, COMMIT is skipped and closing the connection rolls back.
    """
    db = sqlite3.connect(path, timeout=LOCK_TIMEOUT, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.create_function("fold", 1, fold, deterministic=True)
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.execute("COMMIT")
    finally:
        db.close()


def prepare(path):
    """Create the tables, or upgrade a version 1 file in place. It all happens or none of it does."""
    with transaction(path, write=True) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"{path} was made by a different version of this app (schema {version})")
        for statement in TABLES:
            db.execute(statement)
        columns = [row["name"] for row in db.execute("PRAGMA table_info(bookmarks)")]
        if "tag" in columns:
            # Version 1 kept one tag in a column. Clean it in Python, because SQLite's lower()
            # skips letters like É and the filter would never find them.
            for row in db.execute("SELECT id, tag FROM bookmarks").fetchall():
                if tag := clean_tag(row["tag"]):
                    db.execute("INSERT INTO bookmark_tags VALUES (?, ?)", (row["id"], tag))
            db.execute("ALTER TABLE bookmarks DROP COLUMN tag")
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
