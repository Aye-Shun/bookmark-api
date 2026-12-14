from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.deps import get_repository
from app.repository import BookmarkRepository, ConflictError, NotFoundError
from app.schemas import Bookmark, BookmarkInput

router = APIRouter(prefix="/bookmarks")
Repo = Annotated[BookmarkRepository, Depends(get_repository)]


def _fields(bookmark: BookmarkInput) -> tuple[str, str, str]:
    return bookmark.title.strip(), str(bookmark.url), bookmark.tag.strip()


@router.post("", response_model=Bookmark, status_code=201)
def create(bookmark: BookmarkInput, repo: Repo):
    try:
        return repo.create(*_fields(bookmark))
    except ConflictError as error:
        raise HTTPException(409, str(error)) from None


@router.get("", response_model=list[Bookmark])
def list_bookmarks(repo: Repo, tag: str | None = None,
                   limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return repo.list(tag, limit, offset)


@router.get("/{bookmark_id}", response_model=Bookmark)
def get(bookmark_id: int, repo: Repo):
    try:
        return repo.get(bookmark_id)
    except NotFoundError as error:
        raise HTTPException(404, str(error)) from None


@router.put("/{bookmark_id}", response_model=Bookmark)
def update(bookmark_id: int, bookmark: BookmarkInput, repo: Repo):
    try:
        return repo.update(bookmark_id, *_fields(bookmark))
    except NotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except ConflictError as error:
        raise HTTPException(409, str(error)) from None


@router.delete("/{bookmark_id}", status_code=204)
def delete(bookmark_id: int, repo: Repo):
    try:
        repo.delete(bookmark_id)
    except NotFoundError as error:
        raise HTTPException(404, str(error)) from None
    return Response(status_code=204)
