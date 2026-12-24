"""A small bookmark API. Run with: uvicorn app:app --reload"""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, Field, HttpUrl, StringConstraints, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import clean_tag, fold, prepare, transaction

MAX_TAGS = 10
MAX_URL = 2083  # the limit HttpUrl puts on its input
MAX_INTEGER = 2**63 - 1  # the largest number SQLite can store

# Each order ends in id, so rows that tie on title can't move between pages.
ORDER_BY = {"newest": "id DESC", "oldest": "id", "title": "fold(title), id"}

SELECT_BOOKMARKS = """
    SELECT id, title, url, created_at,
           (SELECT json_group_array(tag) FROM bookmark_tags WHERE bookmark_id = bookmarks.id) AS tags
    FROM bookmarks"""


def check_url(url: HttpUrl) -> str:
    """Return the normalized URL as text, which is what gets stored and compared."""
    if url.password:
        raise ValueError("URL must not contain a password")
    text = str(url)
    if len(text) > MAX_URL:  # é in a path becomes %C3%A9, so this can be longer than what was sent
        raise ValueError(f"URL must be at most {MAX_URL} characters once encoded")
    return text


def check_tag(tag: str) -> str:
    tag = clean_tag(tag)
    if not tag:
        raise ValueError("Tag must not be blank")
    return tag


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Tag = Annotated[str, Field(max_length=40), AfterValidator(check_tag)]
BookmarkId = Annotated[int, PathParam(ge=1, le=MAX_INTEGER)]


class BookmarkInput(BaseModel):
    title: Title
    url: Annotated[HttpUrl, AfterValidator(check_url)]
    tags: list[Tag] = Field(default=[], max_length=MAX_TAGS)

    @model_validator(mode="before")
    @classmethod
    def accept_single_tag(cls, data):
        """Version 1 clients send "tag". Ignoring it would lose the tag without any error."""
        if isinstance(data, dict) and "tag" in data:
            if "tags" in data:
                raise ValueError("Send either tags or tag, not both")
            data = {**data, "tags": [data["tag"]]}
        return data


class Bookmark(BaseModel):
    id: int
    title: str
    url: str
    tags: list[str]
    created_at: str


class TagCount(BaseModel):
    tag: str
    count: int


class Stats(BaseModel):
    bookmarks: int
    untagged: int
    tags: list[TagCount]


class ErrorDetail(BaseModel):
    field: str
    message: str


class Error(BaseModel):
    error: str
    details: list[ErrorDetail]


def error_response(status, message, details=(), headers=None):
    return JSONResponse({"error": message, "details": list(details)}, status, headers)


def errors(*statuses):
    """Tell the /docs page which statuses use the Error shape."""
    return {status: {"model": Error} for status in statuses}


def find(db, bookmark_id):
    row = db.execute(f"{SELECT_BOOKMARKS} WHERE id = ?", (bookmark_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Bookmark not found")
    return to_bookmark(row)


def to_bookmark(row):
    return {**dict(row), "tags": sorted(json.loads(row["tags"]))}


def save_tags(db, bookmark_id, tags):
    db.execute("DELETE FROM bookmark_tags WHERE bookmark_id = ?", (bookmark_id,))
    for tag in set(tags):
        db.execute("INSERT INTO bookmark_tags (bookmark_id, tag) VALUES (?, ?)", (bookmark_id, tag))


def create_app(database: str | Path = "bookmarks.db") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        prepare(database)
        yield

    app = FastAPI(title="Bookmark API", version="2.0.0", lifespan=lifespan)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return error_response(exc.status_code, exc.detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        details = []
        for item in exc.errors():
            # loc is like ("body", "tags", 0). For broken JSON it holds a character position instead.
            path = [] if item["type"] == "json_invalid" else item["loc"][1:]
            field = ".".join(str(part) for part in path) or "body"
            details.append({"field": field, "message": item["msg"].removeprefix("Value error, ")})
        return error_response(422, "Request is not valid", details)

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        # Starlette still raises the exception after this, so the traceback reaches the log.
        return error_response(500, "Internal server error")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    # The routes open the transaction themselves, so it has committed before a response exists.
    # A dependency with yield would commit after the response was sent. See the README.

    @app.post("/bookmarks", response_model=Bookmark, status_code=201, responses=errors(409, 422))
    def create(bookmark: BookmarkInput):
        try:
            with transaction(database, write=True) as db:
                cursor = db.execute("INSERT INTO bookmarks (title, url) VALUES (?, ?)",
                                    (bookmark.title, bookmark.url))
                save_tags(db, cursor.lastrowid, bookmark.tags)
                return find(db, cursor.lastrowid)
        except sqlite3.IntegrityError:
            raise HTTPException(409, "URL already saved") from None

    @app.get("/bookmarks", response_model=list[Bookmark], responses=errors(422))
    def list_bookmarks(
        tag: Annotated[list[str], Query(max_length=MAX_TAGS, description="Repeat to require several")] = [],
        q: Annotated[str, Query(max_length=200, description="Text to find in the title or URL")] = "",
        sort: Literal["newest", "oldest", "title"] = "newest",
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=MAX_INTEGER)] = 0,
    ):
        where, values = ["1"], []
        for name in tag:
            where.append("id IN (SELECT bookmark_id FROM bookmark_tags WHERE tag = ?)")
            values.append(clean_tag(name))
        if text := fold(q.strip()):
            where.append("(instr(fold(title), ?) OR instr(fold(url), ?))")
            values += [text, text]
        with transaction(database) as db:
            rows = db.execute(
                f"{SELECT_BOOKMARKS} WHERE {' AND '.join(where)} "
                f"ORDER BY {ORDER_BY[sort]} LIMIT ? OFFSET ?", (*values, limit, offset))
            return [to_bookmark(row) for row in rows]

    @app.get("/bookmarks/{bookmark_id}", response_model=Bookmark, responses=errors(404, 422))
    def get(bookmark_id: BookmarkId):
        with transaction(database) as db:
            return find(db, bookmark_id)

    @app.put("/bookmarks/{bookmark_id}", response_model=Bookmark, responses=errors(404, 409, 422))
    def update(bookmark_id: BookmarkId, bookmark: BookmarkInput):
        """Replaces the whole bookmark, so leaving out tags removes them."""
        try:
            with transaction(database, write=True) as db:
                find(db, bookmark_id)
                db.execute("UPDATE bookmarks SET title = ?, url = ? WHERE id = ?",
                           (bookmark.title, bookmark.url, bookmark_id))
                save_tags(db, bookmark_id, bookmark.tags)
                return find(db, bookmark_id)
        except sqlite3.IntegrityError:
            raise HTTPException(409, "URL already saved") from None

    @app.delete("/bookmarks/{bookmark_id}", status_code=204, responses=errors(404, 422))
    def delete(bookmark_id: BookmarkId):
        with transaction(database, write=True) as db:
            find(db, bookmark_id)
            db.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
        return Response(status_code=204)

    @app.get("/stats", response_model=Stats)
    def stats():
        with transaction(database) as db:
            total = db.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0]
            tagged = db.execute("SELECT COUNT(DISTINCT bookmark_id) FROM bookmark_tags").fetchone()[0]
            tags = db.execute("SELECT tag, COUNT(*) AS count FROM bookmark_tags "
                              "GROUP BY tag ORDER BY count DESC, tag").fetchall()
        return {"bookmarks": total, "untagged": total - tagged, "tags": [dict(row) for row in tags]}

    return app


app = create_app(os.environ.get("BOOKMARK_DB", "bookmarks.db"))
