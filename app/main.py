"""App factory. Run with: uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI

from app import errors
from app.db import init_schema
from app.routers import bookmarks, health

DESCRIPTION = """
Save links with a title and any number of tags, then search, sort, update or delete them.
Data is kept in a local SQLite file. There are no accounts, so keep it local.

Every error response has the same shape: `{"error": {"code", "message", "details"}}`.
"""

TAGS = [
    {"name": "bookmarks", "description": "Create, read, update and delete bookmarks."},
    {"name": "meta", "description": "Health check and counts."},
]


def create_app(database: str | Path = "bookmarks.db") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_schema(database)
        yield

    app = FastAPI(
        title="Bookmark API",
        version="2.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.state.database = database
    errors.register(app)
    app.include_router(bookmarks.router)
    app.include_router(health.router)
    return app


app = create_app(os.environ.get("BOOKMARK_DB", "bookmarks.db"))
