def test_stats_empty(client):
    assert client.get("/stats").json() == {"bookmarks": 0, "untagged": 0, "tags": []}


def test_stats_counts_per_tag_most_used_first(client, add):
    add(url="https://a.example", tags=["python", "web"])
    add(url="https://b.example", tags=["python"])
    add(url="https://c.example", tags=["sql"])
    add(url="https://d.example")
    assert client.get("/stats").json() == {
        "bookmarks": 4,
        "untagged": 1,
        "tags": [
            {"tag": "python", "count": 2},
            {"tag": "sql", "count": 1},
            {"tag": "web", "count": 1},
        ],
    }


def test_stats_drop_tags_no_longer_used(client, add):
    item = add(tags=["python"])
    other = add(url="https://other.example", tags=["sql"])
    client.delete(f"/bookmarks/{item['id']}")
    client.put(f"/bookmarks/{other['id']}", json={"title": "x", "url": "https://other.example"})
    assert client.get("/stats").json() == {"bookmarks": 1, "untagged": 1, "tags": []}
