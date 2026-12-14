"""App factory. Run with: uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI

from app.db import init_schema
from app.routers import bookmarks, health


def create_app(database: str | Path = "bookmarks.db") -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_schema(database)
        yield

    app = FastAPI(title="Bookmark API", version="1.0.0", lifespan=lifespan)
    app.state.database = database
    app.include_router(health.router)
    app.include_router(bookmarks.router)
    return app


app = create_app(os.environ.get("BOOKMARK_DB", "bookmarks.db"))
