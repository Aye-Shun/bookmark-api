def test_not_found_shape(client):
    response = client.get("/bookmarks/999")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Bookmark not found", "details": []}
    }


def test_conflict_shape(client, add):
    add()
    response = client.post("/bookmarks", json={"title": "Again", "url": "https://example.com/"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_validation_shape_names_each_field(client):
    response = client.post("/bookmarks", json={"title": " ", "url": "not a url"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert {d["field"] for d in error["details"]} == {"title", "url"}


def test_query_validation_uses_same_shape(client):
    error = client.get("/bookmarks?limit=500").json()["error"]
    assert error["details"][0]["field"] == "limit"


def test_unknown_route_and_method_use_same_shape(client):
    assert client.get("/nope").json()["error"]["code"] == "not_found"
    response = client.patch("/bookmarks/1", json={})
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_openapi_documents_tags_and_examples(client):
    schema = client.get("/openapi.json").json()
    assert [t["name"] for t in schema["tags"]] == ["bookmarks", "meta"]
    assert schema["paths"]["/stats"]["get"]["tags"] == ["meta"]
    assert "examples" in schema["components"]["schemas"]["BookmarkInput"]
    assert "404" in schema["paths"]["/bookmarks/{bookmark_id}"]["get"]["responses"]
