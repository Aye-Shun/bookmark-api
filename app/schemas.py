"""Request and response models."""

from pydantic import BaseModel, Field, HttpUrl


class BookmarkInput(BaseModel):
    title: str = Field(min_length=1, max_length=200, pattern=r"\S")
    url: HttpUrl
    tag: str = Field(default="general", min_length=1, max_length=40, pattern=r"\S")


class Bookmark(BookmarkInput):
    id: int
    created_at: str
