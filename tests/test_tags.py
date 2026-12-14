def test_several_tags_are_saved_sorted(client, add):
    item = add(tags=["web", "python", "reference"])
    assert item["tags"] == ["python", "reference", "web"]
    assert client.get(f"/bookmarks/{item['id']}").json()["tags"] == item["tags"]


def test_tags_are_trimmed_lowercased_and_deduplicated(add):
    assert add(tags=[" Python ", "python", "PYTHON", "sql"])["tags"] == ["python", "sql"]


def test_tags_default_to_none(add):
    assert add()["tags"] == []


def test_legacy_tag_field_still_works(client):
    body = {"title": "Old client", "url": "https://old.example", "tag": "Python"}
    response = client.post("/bookmarks", json=body)
    assert response.status_code == 201
    assert response.json()["tags"] == ["python"]
    assert "tag" not in response.json()


def test_legacy_tag_merges_with_tags(client):
    body = {"title": "Both", "url": "https://both.example", "tag": "sql", "tags": ["python"]}
    assert client.post("/bookmarks", json=body).json()["tags"] == ["python", "sql"]


def test_too_many_tags_rejected(client):
    body = {"title": "Busy", "url": "https://busy.example", "tags": [f"t{i}" for i in range(11)]}
    response = client.post("/bookmarks", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "tags"


def test_tag_too_long_rejected(client):
    body = {"title": "Long", "url": "https://long.example", "tags": ["x" * 41]}
    assert client.post("/bookmarks", json=body).status_code == 422


def test_put_replaces_tags_and_omitting_them_clears(client, add):
    item = add(tags=["python", "web"])
    path = f"/bookmarks/{item['id']}"
    body = {"title": "Example", "url": "https://example.com"}
    assert client.put(path, json={**body, "tags": ["sql"]}).json()["tags"] == ["sql"]
    assert client.put(path, json=body).json()["tags"] == []


def test_filter_by_one_tag_is_case_insensitive(client, add):
    add(url="https://a.example", tags=["python"])
    add(url="https://b.example", tags=["sql"])
    assert [b["url"] for b in client.get("/bookmarks?tag=Python").json()] == ["https://a.example/"]


def test_repeated_tag_filter_requires_all(client, add):
    add(url="https://a.example", tags=["python", "web"])
    add(url="https://b.example", tags=["python"])
    add(url="https://c.example", tags=["web"])
    urls = [b["url"] for b in client.get("/bookmarks?tag=python&tag=web").json()]
    assert urls == ["https://a.example/"]
    # Repeating the same tag doesn't change the result.
    assert len(client.get("/bookmarks?tag=python&tag=python").json()) == 2


def test_unknown_tag_returns_empty_list(client, add):
    add(tags=["python"])
    assert client.get("/bookmarks?tag=rust").json() == []
