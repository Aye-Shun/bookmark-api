from concurrent.futures import ThreadPoolExecutor
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app import create_app
import database

BODY = {"title": "Example", "url": "https://example.com", "tags": ["python"]}
JSON = {"content-type": "application/json"}


def titles(client, **params):
    response = client.get("/bookmarks", params=params)
    assert response.status_code == 200, response.text
    return [item["title"] for item in response.json()]


# Saving, reading, replacing and deleting

def test_crud(client):
    response = client.post("/bookmarks", json=BODY)
    assert response.status_code == 201
    item = response.json()
    assert item["created_at"].endswith("Z")
    path = f"/bookmarks/{item['id']}"
    assert client.get(path).json() == item
    assert client.put(path, json={**BODY, "title": "Updated"}).json() == {**item, "title": "Updated"}
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_put_replaces_everything_so_missing_tags_are_removed(client, add):
    path = f"/bookmarks/{add(tags=['python', 'web'])['id']}"
    assert client.put(path, json={"title": "New", "url": "https://new.example"}).status_code == 200
    item = client.get(path).json()
    assert (item["title"], item["url"], item["tags"]) == ("New", "https://new.example/", [])


def test_a_bookmark_can_be_fetched_changed_and_put_back(client, add):
    item = add(tags=["python", "web"])
    item["title"] = "Better title"
    assert client.put(f"/bookmarks/{item['id']}", json=item).json() == item


def test_persists_across_restarts(path):
    with TestClient(create_app(path)) as first:
        first.post("/bookmarks", json=BODY)
    with TestClient(create_app(path)) as second:
        assert second.get("/bookmarks").json()[0]["tags"] == ["python"]


# URLs and duplicates

@pytest.mark.parametrize("same", [
    "https://example.com/", "https://EXAMPLE.com", "https://example.com:443", "https://example.com/a/..",
])
def test_equivalent_urls_are_duplicates(client, add, same):
    add(url="https://example.com")
    assert client.post("/bookmarks", json={**BODY, "url": same}).status_code == 409


@pytest.mark.parametrize("other", [
    "http://example.com/page", "https://example.com/page/", "https://example.com/page?a=1",
    "https://example.com/page#part",
])
def test_urls_that_could_be_different_pages_are_kept_apart(client, add, other):
    add(url="https://example.com/page")
    assert client.post("/bookmarks", json={**BODY, "url": other}).status_code == 201


def test_a_put_that_conflicts_changes_nothing(client, add):
    add()
    other = add(title="Other", url="https://other.example", tags=["sql"])
    path = f"/bookmarks/{other['id']}"
    assert client.put(path, json=BODY).status_code == 409
    assert client.get(path).json() == other


@pytest.mark.parametrize("url", [
    "http://localhost:3000/", "http://192.168.1.1/", "https://me@git.example/repo",
])
def test_local_addresses_and_usernames_are_allowed(add, url):
    assert add(url=url)["url"] == url


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///etc/passwd", "ftp://example.com", "example.com", "",
    "https://me:hunter2@example.com/",
    "https://example.com/" + "a" * 2083,
    "https://example.com/" + "é" * 1000,  # short enough as sent, 6,020 characters once encoded
])
def test_bad_urls(client, url):
    response = client.post("/bookmarks", json={**BODY, "url": url})
    assert response.status_code == 422
    assert [detail["field"] for detail in response.json()["details"]] == ["url"]
    assert "hunter2" not in response.text


# Tags

def test_tags_are_cleaned_sorted_and_not_repeated(add):
    assert add(tags=["web", " Python ", "python", "É", "é"])["tags"] == ["python", "web", "é"]


def test_filter_by_tag(client, add):
    add("Both", "https://a.example", ["python", "web"])
    add("One", "https://b.example", ["python"])
    add("Neither", "https://c.example")
    assert titles(client, tag="python") == ["One", "Both"]
    assert titles(client, tag=" PYTHON ") == ["One", "Both"]
    assert titles(client, tag=["python", "web"]) == ["Both"]
    assert titles(client, tag="py") == titles(client, tag="") == titles(client, tag="' OR 1=1 --") == []


def test_version_1_clients_can_still_send_one_tag(client):
    old = {"title": "Old", "url": "https://old.example", "tag": "Python"}
    assert client.post("/bookmarks", json=old).json()["tags"] == ["python"]
    assert client.post("/bookmarks", json={**BODY, "tag": "sql"}).status_code == 422


def test_stats(client, add):
    assert client.get("/stats").json() == {"bookmarks": 0, "untagged": 0, "tags": []}
    add(url="https://a.example", tags=["web", "sql"])
    add(url="https://b.example", tags=["web"])
    add(url="https://c.example")
    gone = add(url="https://d.example", tags=["old"])
    client.delete(f"/bookmarks/{gone['id']}")
    assert client.get("/stats").json() == {
        "bookmarks": 3, "untagged": 1,
        "tags": [{"tag": "web", "count": 2}, {"tag": "sql", "count": 1}],
    }


# Searching, sorting and paging

def test_search_title_and_url_in_any_case(client, add):
    add("CAFÉ guide", "https://food.example")
    add("Straße", "https://maps.example/Berlin")
    assert titles(client, q="café") == titles(client, q="FOOD.example") == ["CAFÉ guide"]
    assert titles(client, q="cafe\u0301") == ["CAFÉ guide"]  # e followed by a combining accent
    assert titles(client, q="STRASSE") == titles(client, q="berlin") == ["Straße"]
    assert len(titles(client, q="  ")) == 2


def test_search_has_no_wildcards(client, add):
    add("100% useful", "https://a.example")
    add("snake_case", "https://b.example")
    add(r"back\slash", "https://c.example")
    assert titles(client, q="%") == ["100% useful"]
    assert titles(client, q="_") == ["snake_case"]
    assert titles(client, q="\\") == [r"back\slash"]
    assert titles(client, q="' OR 1=1 --") == []


def test_search_and_tag_combine(client, add):
    add("Python docs", "https://a.example", ["reference"])
    add("Python blog", "https://b.example", ["news"])
    assert titles(client, q="python", tag="news") == ["Python blog"]


def test_sort(client, add):
    for number, title in enumerate(["banana", "Apple", "cherry"]):
        add(title, f"https://{number}.example")
    assert titles(client) == ["cherry", "Apple", "banana"]
    assert titles(client, sort="oldest") == ["banana", "Apple", "cherry"]
    assert titles(client, sort="title") == ["Apple", "banana", "cherry"]


@pytest.mark.parametrize("sort", ["newest", "oldest", "title"])
def test_pages_cover_every_bookmark_once_even_when_titles_tie(client, add, sort):
    ids = {add("Same title", f"https://{n}.example")["id"] for n in range(7)}
    seen = []
    for offset in range(0, 9, 3):
        page = client.get("/bookmarks", params={"sort": sort, "limit": 3, "offset": offset}).json()
        seen += [item["id"] for item in page]
    assert len(seen) == 7 and set(seen) == ids


# Errors: always {"error": text, "details": list}

@pytest.mark.parametrize(("method", "url", "body", "status", "fields"), [
    ("GET", "/bookmarks/999", None, 404, []),
    ("PUT", "/bookmarks/999", BODY, 404, []),
    ("DELETE", "/bookmarks/999", None, 404, []),
    ("GET", "/nope", None, 404, []),
    ("PATCH", "/bookmarks/1", {}, 405, []),
    ("GET", "/bookmarks/abc", None, 422, ["bookmark_id"]),
    ("GET", "/bookmarks/9223372036854775808", None, 422, ["bookmark_id"]),
    ("GET", "/bookmarks?offset=9223372036854775808", None, 422, ["offset"]),
    ("GET", "/bookmarks?limit=0", None, 422, ["limit"]),
    ("GET", "/bookmarks?sort=url", None, 422, ["sort"]),
    ("GET", "/bookmarks?limit=101&offset=-1", None, 422, ["limit", "offset"]),
    ("GET", "/bookmarks?" + "&tag=a" * 11, None, 422, ["tag"]),
    ("POST", "/bookmarks", {}, 422, ["title", "url"]),
    ("POST", "/bookmarks", {**BODY, "title": "   "}, 422, ["title"]),
    ("POST", "/bookmarks", {**BODY, "title": "x" * 201}, 422, ["title"]),
    ("POST", "/bookmarks", {**BODY, "tags": ["ok", " "]}, 422, ["tags.1"]),
    ("POST", "/bookmarks", {**BODY, "tags": ["x" * 41]}, 422, ["tags.0"]),
    ("POST", "/bookmarks", {**BODY, "tags": [f"t{n}" for n in range(11)]}, 422, ["tags"]),
])
def test_error_shape(client, method, url, body, status, fields):
    response = client.request(method, url, json=body)
    assert response.status_code == status
    data = response.json()
    assert set(data) == {"error", "details"} and data["error"]
    assert [detail["field"] for detail in data["details"]] == fields


@pytest.mark.parametrize(("content", "status"), [
    (b'{"title": ', 422),
    (b'{"title": "\xff"}', 400),
    (b'{"title": "\\ud800", "url": "https://a.example"}', 422),  # half of a surrogate pair
    (b"[]", 422),
])
def test_unreadable_bodies_use_the_same_shape(client, content, status):
    response = client.post("/bookmarks", content=content, headers=JSON)
    assert response.status_code == status
    assert set(response.json()) == {"error", "details"}


def test_405_says_what_is_allowed(client):
    assert client.patch("/bookmarks").headers["allow"]


def test_crash_uses_the_same_shape_and_hides_the_cause(client, path):
    db = sqlite3.connect(path)
    db.execute("DROP TABLE bookmark_tags")
    db.close()
    response = client.get("/bookmarks")
    assert response.status_code == 500
    assert response.json() == {"error": "Internal server error", "details": []}


# Concurrent requests

def test_only_one_of_many_simultaneous_saves_wins(client):
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda _: client.post("/bookmarks", json=BODY).status_code, range(20)))
    assert sorted(codes) == [201] + [409] * 19


def test_simultaneous_saves_of_different_urls_all_work(client):
    def save(n):
        return client.post("/bookmarks", json={**BODY, "url": f"https://{n}.example"}).status_code
    with ThreadPoolExecutor(20) as pool:
        assert set(pool.map(save, range(40))) == {201}
    assert client.get("/stats").json()["tags"] == [{"tag": "python", "count": 40}]


def test_a_save_that_cannot_commit_is_not_reported_as_saved(client, path, monkeypatch):
    monkeypatch.setattr(database, "LOCK_TIMEOUT", 0.05)
    reader = sqlite3.connect(path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM bookmarks").fetchall()  # an open read blocks COMMIT, not INSERT
    response = client.post("/bookmarks", json=BODY)
    reader.close()
    assert response.status_code == 500
    assert client.get("/bookmarks").json() == []
