from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.deps import get_repository
from app.repository import BookmarkRepository
from app.schemas import Bookmark, BookmarkInput, ErrorResponse, SortOrder, Tag

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])
Repo = Annotated[BookmarkRepository, Depends(get_repository)]

NOT_FOUND = {404: {"model": ErrorResponse, "description": "No bookmark with that ID"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Another bookmark has this URL"}}
INVALID = {422: {"model": ErrorResponse, "description": "The request failed validation"}}


def _fields(bookmark: BookmarkInput) -> tuple[str, str, list[str]]:
    return bookmark.title, str(bookmark.url), bookmark.tags


@router.post(
    "",
    response_model=Bookmark,
    status_code=201,
    responses={**CONFLICT, **INVALID},
    summary="Save a bookmark",
)
def create(bookmark: BookmarkInput, repo: Repo):
    return repo.create(*_fields(bookmark))


@router.get("", response_model=list[Bookmark], responses=INVALID, summary="List bookmarks")
def list_bookmarks(
    repo: Repo,
    response: Response,
    tag: Annotated[
        list[Tag], Query(description="Only bookmarks with this tag. Repeat to require several.")
    ] = [],  # noqa: B006 - FastAPI copies query defaults per request
    q: Annotated[
        str | None,
        Query(max_length=200, description="Case-insensitive text to find in the title or URL."),
    ] = None,
    sort: Annotated[SortOrder, Query(description="Sort order; newest first by default.")] = (
        SortOrder.newest
    ),
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """One page of bookmarks. The `X-Total-Count` header holds how many match in all."""
    items, total = repo.search(
        tags=list(dict.fromkeys(tag)),
        q=q.strip() if q else None,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/{bookmark_id}", response_model=Bookmark, responses=NOT_FOUND, summary="Get one")
def get(bookmark_id: int, repo: Repo):
    return repo.get(bookmark_id)


@router.put(
    "/{bookmark_id}",
    response_model=Bookmark,
    responses={**NOT_FOUND, **CONFLICT, **INVALID},
    summary="Replace a bookmark",
)
def update(bookmark_id: int, bookmark: BookmarkInput, repo: Repo):
    """Replaces every field. Leaving out `tags` clears them."""
    return repo.update(bookmark_id, *_fields(bookmark))


@router.delete("/{bookmark_id}", status_code=204, responses=NOT_FOUND, summary="Delete one")
def delete(bookmark_id: int, repo: Repo):
    repo.delete(bookmark_id)
    return Response(status_code=204)
