"""Files made by version 1, where each bookmark had one tag in a column."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import create_app
import database

V1_TABLE = """CREATE TABLE IF NOT EXISTS bookmarks (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    tag TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
)"""
LONG_URL = "https://long.example/" + "%C3%A9" * 1000
ROWS = [
    (3, "Docs", "https://docs.python.org/3/", "Python", "2026-01-01T00:00:00.000Z"),
    (5, "News", "https://news.example/", "Économie", "2026-01-02T00:00:00.000Z"),
    (9, "Long", LONG_URL, "general", "2026-01-03T00:00:00.000Z"),
]


@pytest.fixture
def old(path):
    db = sqlite3.connect(path)
    db.execute(V1_TABLE)
    db.executemany("INSERT INTO bookmarks (id, title, url, tag, created_at) VALUES (?, ?, ?, ?, ?)", ROWS)
    db.commit()
    db.close()
    return path


def dump(path):
    db = sqlite3.connect(path)
    try:
        return list(db.iterdump())
    finally:
        db.close()


def test_upgrade_keeps_every_bookmark(old):
    with TestClient(create_app(old)) as client:
        items = client.get("/bookmarks?sort=oldest").json()
        assert [(b["id"], b["title"], b["url"], b["tags"], b["created_at"]) for b in items] == [
            (id, title, url, [tag.lower()], created) for id, title, url, tag, created in ROWS]
        assert client.get("/bookmarks", params={"tag": "Économie"}).json() == [items[1]]
        duplicate = {"title": "Again", "url": "https://news.example"}
        assert client.post("/bookmarks", json=duplicate).status_code == 409
        assert client.put("/bookmarks/3", json={**duplicate, "url": "https://new.example"}).status_code == 200


def test_upgrade_runs_once(old):
    database.prepare(old)
    after = dump(old)
    database.prepare(old)
    assert dump(old) == after


def test_failed_upgrade_leaves_the_file_as_it_was(old, monkeypatch):
    before = dump(old)

    def fail_on_second(tag):
        if tag == "Économie":
            raise ValueError("stopped halfway")
        return tag
    monkeypatch.setattr(database, "clean_tag", fail_on_second)
    with pytest.raises(ValueError):
        database.prepare(old)
    assert dump(old) == before


def test_two_servers_can_start_on_the_same_old_file(old):
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(database.prepare, [old, old]))
    with database.transaction(old) as db:
        assert db.execute("SELECT COUNT(*) FROM bookmark_tags").fetchone()[0] == 3


def test_a_file_from_another_version_is_refused(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 2")
    db.close()
    with pytest.raises(RuntimeError, match="different version"):
        database.prepare(path)
