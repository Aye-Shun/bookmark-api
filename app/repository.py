"""All SQL lives here, so the routes only deal with models and HTTP."""

from collections.abc import Sequence
import sqlite3

from app.schemas import SortOrder


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


ORDER_BY = {
    SortOrder.newest: "b.created_at DESC, b.id DESC",
    SortOrder.oldest: "b.created_at ASC, b.id ASC",
    SortOrder.title: "b.title COLLATE NOCASE ASC, b.id ASC",
    SortOrder.title_desc: "b.title COLLATE NOCASE DESC, b.id DESC",
}


def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class BookmarkRepository:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def get(self, bookmark_id: int) -> dict:
        row = self.db.execute(
            "SELECT id, title, url, created_at FROM bookmarks WHERE id = ?", (bookmark_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError("Bookmark not found")
        return self._with_tags([dict(row)])[0]

    def create(self, title: str, url: str, tags: Sequence[str]) -> dict:
        try:
            cursor = self.db.execute(
                "INSERT INTO bookmarks (title, url) VALUES (?, ?)", (title, url)
            )
        except sqlite3.IntegrityError:
            raise ConflictError("URL already saved") from None
        self._set_tags(cursor.lastrowid, tags)
        return self.get(cursor.lastrowid)

    def search(
        self,
        *,
        tags: Sequence[str] = (),
        q: str | None = None,
        sort: SortOrder = SortOrder.newest,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return one page of bookmarks and the total number that match."""
        where, params = [], []
        if q:
            where.append("(b.title LIKE ? ESCAPE '\\' OR b.url LIKE ? ESCAPE '\\')")
            params += [_like_pattern(q)] * 2
        if tags:
            # A bookmark must carry every requested tag.
            placeholders = ", ".join("?" * len(tags))
            where.append(
                f"""b.id IN (
                    SELECT bt.bookmark_id FROM bookmark_tags bt JOIN tags t ON t.id = bt.tag_id
                    WHERE t.name IN ({placeholders})
                    GROUP BY bt.bookmark_id HAVING COUNT(*) = ?
                )"""
            )
            params += [*tags, len(tags)]
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        total = self.db.execute(f"SELECT COUNT(*) FROM bookmarks b {clause}", params).fetchone()[0]
        rows = self.db.execute(
            f"SELECT b.id, b.title, b.url, b.created_at FROM bookmarks b {clause} "
            f"ORDER BY {ORDER_BY[sort]} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        )
        return self._with_tags([dict(row) for row in rows]), total

    def update(self, bookmark_id: int, title: str, url: str, tags: Sequence[str]) -> dict:
        self.get(bookmark_id)
        try:
            self.db.execute(
                "UPDATE bookmarks SET title = ?, url = ? WHERE id = ?", (title, url, bookmark_id)
            )
        except sqlite3.IntegrityError:
            raise ConflictError("URL already saved") from None
        self._set_tags(bookmark_id, tags)
        return self.get(bookmark_id)

    def delete(self, bookmark_id: int) -> None:
        self.get(bookmark_id)
        self.db.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
        self._prune_tags()

    def stats(self) -> dict:
        total = self.db.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0]
        untagged = self.db.execute(
            "SELECT COUNT(*) FROM bookmarks WHERE id NOT IN (SELECT bookmark_id FROM bookmark_tags)"
        ).fetchone()[0]
        rows = self.db.execute(
            """SELECT t.name AS tag, COUNT(*) AS count
               FROM tags t JOIN bookmark_tags bt ON bt.tag_id = t.id
               GROUP BY t.id ORDER BY count DESC, t.name ASC"""
        )
        return {"bookmarks": total, "untagged": untagged, "tags": [dict(row) for row in rows]}

    def _set_tags(self, bookmark_id: int, tags: Sequence[str]) -> None:
        self.db.execute("DELETE FROM bookmark_tags WHERE bookmark_id = ?", (bookmark_id,))
        for name in tags:
            self.db.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
            self.db.execute(
                "INSERT INTO bookmark_tags (bookmark_id, tag_id) "
                "SELECT ?, id FROM tags WHERE name = ?",
                (bookmark_id, name),
            )
        self._prune_tags()

    def _prune_tags(self) -> None:
        self.db.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM bookmark_tags)")

    def _with_tags(self, bookmarks: list[dict]) -> list[dict]:
        """Attach each bookmark's tags (sorted) with one query for the whole page."""
        if not bookmarks:
            return bookmarks
        ids = [b["id"] for b in bookmarks]
        rows = self.db.execute(
            f"""SELECT bt.bookmark_id, t.name FROM bookmark_tags bt JOIN tags t ON t.id = bt.tag_id
                WHERE bt.bookmark_id IN ({", ".join("?" * len(ids))}) ORDER BY t.name""",
            ids,
        )
        tags: dict[int, list[str]] = {i: [] for i in ids}
        for bookmark_id, name in rows:
            tags[bookmark_id].append(name)
        return [{**b, "tags": tags[b["id"]]} for b in bookmarks]
