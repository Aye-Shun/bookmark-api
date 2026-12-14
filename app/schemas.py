"""Request and response models."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

MAX_TAGS = 10

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Tags are trimmed and lowercased so "Python" and " python" are the same tag.
Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40)
]


class BookmarkInput(BaseModel):
    """What a client sends to create or replace a bookmark."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Python docs",
                    "url": "https://docs.python.org/3/",
                    "tags": ["python", "reference"],
                }
            ]
        }
    )

    title: Title
    url: HttpUrl
    tags: list[Tag] = Field(default_factory=list, max_length=MAX_TAGS)
    tag: Tag | None = Field(
        default=None,
        json_schema_extra={"deprecated": True},
        description="Older single-tag field. Still accepted and added to `tags`.",
    )

    @model_validator(mode="after")
    def merge_legacy_tag(self):
        tags = [*self.tags, self.tag] if self.tag else self.tags
        # Drop repeats but keep the order the client gave.
        self.tags = list(dict.fromkeys(tags))
        if len(self.tags) > MAX_TAGS:
            raise ValueError(f"A bookmark can have at most {MAX_TAGS} tags")
        self.tag = None
        return self


class Bookmark(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "title": "Python docs",
                    "url": "https://docs.python.org/3/",
                    "tags": ["python", "reference"],
                    "created_at": "2026-12-01T18:30:00.000Z",
                }
            ]
        }
    )

    id: int
    title: str
    url: HttpUrl
    tags: list[str]
    created_at: str


class SortOrder(StrEnum):
    newest = "-created_at"
    oldest = "created_at"
    title = "title"
    title_desc = "-title"


class TagCount(BaseModel):
    tag: str
    count: int


class Stats(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "bookmarks": 3,
                    "untagged": 1,
                    "tags": [{"tag": "python", "count": 2}, {"tag": "sql", "count": 1}],
                }
            ]
        }
    )

    bookmarks: int
    untagged: int
    tags: list[TagCount]


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    """The shape of every 4xx response."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"error": {"code": "not_found", "message": "Bookmark not found"}}]
        }
    )

    error: ErrorBody
