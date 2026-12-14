"""FastAPI dependencies."""

from collections.abc import Iterator

from fastapi import Request

from app.db import connect
from app.repository import BookmarkRepository


def get_repository(request: Request) -> Iterator[BookmarkRepository]:
    # One connection (and one transaction) per request.
    with connect(request.app.state.database) as db:
        yield BookmarkRepository(db)
