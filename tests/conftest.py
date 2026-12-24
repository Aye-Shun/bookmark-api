from fastapi.testclient import TestClient
import pytest

from app import create_app


@pytest.fixture
def path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(path):
    # Report a crash as the 500 a real client would see, instead of raising it in the test.
    with TestClient(create_app(path), raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def add(client):
    """Save a bookmark and return it, failing the test if the API refuses."""
    def add(title="Example", url="https://example.com", tags=()):
        response = client.post("/bookmarks", json={"title": title, "url": url, "tags": list(tags)})
        assert response.status_code == 201, response.text
        return response.json()
    return add
