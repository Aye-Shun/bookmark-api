from fastapi.testclient import TestClient
import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield client


@pytest.fixture
def add(client):
    """Create a bookmark and return its JSON, failing the test if the API refuses."""

    def add(title="Example", url="https://example.com", tags=()):
        response = client.post("/bookmarks", json={"title": title, "url": url, "tags": list(tags)})
        assert response.status_code == 201, response.text
        return response.json()

    return add
