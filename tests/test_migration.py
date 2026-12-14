"""A database made by version 1 (one `tag` column) should keep its data."""

import sqlite3

from fastapi.testclient import TestClient

from app import create_app


def make_v1_database(path):
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE bookmarks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        url TEXT NOT NULL UNIQUE,
        tag TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    )""")
    db.executemany(
        "INSERT INTO bookmarks (title, url, tag, created_at) VALUES (?, ?, ?, ?)",
        [
            ("Docs", "https://docs.python.org/3/", "Python", "2026-01-01T00:00:00.000Z"),
            ("SQL", "https://sqlite.org/", "sql", "2026-01-02T00:00:00.000Z"),
            ("Blog", "https://blog.example/", "python", "2026-01-03T00:00:00.000Z"),
        ],
    )
    db.commit()
    db.close()


def test_v1_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    make_v1_database(path)
    with TestClient(create_app(path)) as client:
        items = client.get("/bookmarks").json()
        assert [(b["title"], b["tags"]) for b in items] == [
            ("Blog", ["python"]),
            ("SQL", ["sql"]),
            ("Docs", ["python"]),
        ]
        assert items[-1]["created_at"] == "2026-01-01T00:00:00.000Z"
        assert len(client.get("/bookmarks?tag=python").json()) == 2
        # New writes work against the migrated tables.
        new = client.post("/bookmarks", json={"title": "New", "url": "https://new.example"})
        assert new.status_code == 201
        dup = client.post("/bookmarks", json={"title": "Dup", "url": "https://sqlite.org/"})
        assert dup.status_code == 409
    columns = [row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(bookmarks)")]
    assert "tag" not in columns


def test_migration_runs_once(tmp_path):
    path = tmp_path / "old.db"
    make_v1_database(path)
    with TestClient(create_app(path)):
        pass
    with TestClient(create_app(path)) as client:
        assert client.get("/stats").json()["bookmarks"] == 3
