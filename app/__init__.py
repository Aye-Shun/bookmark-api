"""Bookmark API package. Run with: uvicorn app.main:app --reload"""

from app.main import app, create_app

__all__ = ["app", "create_app"]
