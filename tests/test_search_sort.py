import pytest


@pytest.fixture
def three(add):
    add("Banana bread recipe", "https://food.example/banana", ["cooking"])
    add("apple pie", "https://food.example/apple", ["cooking"])
    add("Cherry picking tips", "https://garden.example/cherry", ["garden"])


def titles(response):
    return [b["title"] for b in response.json()]


def test_search_matches_title_case_insensitively(client, three):
    assert titles(client.get("/bookmarks?q=BANANA")) == ["Banana bread recipe"]


def test_search_matches_url(client, three):
    assert titles(client.get("/bookmarks?q=garden.example")) == ["Cherry picking tips"]


def test_search_combines_with_tag(client, three):
    assert titles(client.get("/bookmarks?q=food&tag=garden")) == []
    assert len(client.get("/bookmarks?q=food&tag=cooking").json()) == 2


def test_search_treats_wildcards_literally(client, add):
    add("100% useful", "https://percent.example")
    add("Plain", "https://plain.example")
    assert titles(client.get("/bookmarks", params={"q": "%"})) == ["100% useful"]
    assert titles(client.get("/bookmarks", params={"q": "_"})) == []


def test_blank_search_is_ignored(client, three):
    assert len(client.get("/bookmarks", params={"q": "   "}).json()) == 3


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("-created_at", ["Cherry picking tips", "apple pie", "Banana bread recipe"]),
        ("created_at", ["Banana bread recipe", "apple pie", "Cherry picking tips"]),
        ("title", ["apple pie", "Banana bread recipe", "Cherry picking tips"]),
        ("-title", ["Cherry picking tips", "Banana bread recipe", "apple pie"]),
    ],
)
def test_sort_orders(client, three, sort, expected):
    assert titles(client.get(f"/bookmarks?sort={sort}")) == expected


def test_default_sort_is_newest_first(client, three):
    assert titles(client.get("/bookmarks"))[0] == "Cherry picking tips"


def test_unknown_sort_rejected(client):
    response = client.get("/bookmarks?sort=url")
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "sort"


def test_total_count_header_ignores_pagination(client, three):
    response = client.get("/bookmarks?tag=cooking&limit=1")
    assert len(response.json()) == 1
    assert response.headers["X-Total-Count"] == "2"
