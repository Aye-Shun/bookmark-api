from typing import Annotated

from fastapi import APIRouter, Depends

from app.deps import get_repository
from app.repository import BookmarkRepository
from app.schemas import Stats

router = APIRouter(tags=["meta"])


@router.get("/health", summary="Liveness check")
def health():
    """Says the process is up. It doesn't touch the database."""
    return {"status": "ok"}


@router.get("/stats", response_model=Stats, summary="Counts per tag")
def stats(repo: Annotated[BookmarkRepository, Depends(get_repository)]):
    """Total bookmarks, how many have no tags, and how many use each tag (most used first)."""
    return repo.stats()
