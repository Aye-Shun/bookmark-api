"""All SQL lives here, so the routes only deal with models and HTTP."""

import sqlite3


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class BookmarkRepository:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def get(self, bookmark_id: int) -> dict:
        row = self.db.execute("SELECT * FROM bookmarks WHERE id = ?", (bookmark_id,)).fetchone()
        if row is None:
            raise NotFoundError("Bookmark not found")
        return dict(row)

    def create(self, title: str, url: str, tag: str) -> dict:
        try:
            cursor = self.db.execute(
                "INSERT INTO bookmarks (title, url, tag) VALUES (?, ?, ?)", (title, url, tag)
            )
        except sqlite3.IntegrityError:
            raise ConflictError("URL already saved") from None
        return self.get(cursor.lastrowid)

    def list(self, tag: str | None, limit: int, offset: int) -> list[dict]:
        if tag is None:
            rows = self.db.execute(
                "SELECT * FROM bookmarks ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
            )
        else:
            rows = self.db.execute(
                "SELECT * FROM bookmarks WHERE tag = ? ORDER BY id DESC LIMIT ? OFFSET ?",
                (tag, limit, offset),
            )
        return [dict(row) for row in rows]

    def update(self, bookmark_id: int, title: str, url: str, tag: str) -> dict:
        self.get(bookmark_id)
        try:
            self.db.execute(
                "UPDATE bookmarks SET title = ?, url = ?, tag = ? WHERE id = ?",
                (title, url, tag, bookmark_id),
            )
        except sqlite3.IntegrityError:
            raise ConflictError("URL already saved") from None
        return self.get(bookmark_id)

    def delete(self, bookmark_id: int) -> None:
        self.get(bookmark_id)
        self.db.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
