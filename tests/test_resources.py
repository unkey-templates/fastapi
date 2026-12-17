import uuid

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from app.errors import forbidden
from app.main import create_app
from app.seed import DEMO_EMAIL, DEMO_PASSWORD, seed
from tests.helpers import auth, create_collection, register


async def test_collection_bookmark_tag_and_note_crud(client: AsyncClient) -> None:
    token = await register(client)
    headers = auth(token)
    created = await client.post(
        "/v1/collections",
        headers=headers,
        json={"name": "Reading", "description": "Later"},
    )
    assert created.status_code == 201
    collection_id = created.json()["id"]
    assert created.json()["bookmark_count"] == 0

    bookmark = await client.post(
        "/v1/bookmarks",
        headers=headers,
        json={
            "url": "https://example.com/fastapi",
            "title": "FastAPI notes",
            "description": "A useful page",
            "notes": "Read the security chapter",
            "collection_id": collection_id,
            "tags": ["Python", "docs"],
            "is_favorite": True,
        },
    )
    assert bookmark.status_code == 201, bookmark.text
    body = bookmark.json()
    bookmark_id = body["id"]
    assert body["tags"] == ["docs", "python"]
    assert body["is_favorite"] is True
    assert body["notes"] == "Read the security chapter"

    listed = await client.get("/v1/collections", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["items"][0]["bookmark_count"] == 1

    note = await client.post(
        f"/v1/bookmarks/{bookmark_id}/notes",
        headers=headers,
        json={"body": "Come back to dependencies."},
    )
    assert note.status_code == 201
    note_id = note.json()["id"]
    patched = await client.patch(
        f"/v1/notes/{note_id}",
        headers=headers,
        json={"body": "Come back to dependency injection."},
    )
    assert patched.status_code == 200
    assert "injection" in patched.json()["body"]

    tags = await client.get("/v1/tags", headers=headers)
    assert tags.status_code == 200
    python = next(item for item in tags.json()["items"] if item["name"] == "python")
    renamed = await client.patch(
        f"/v1/tags/{python['id']}",
        headers=headers,
        json={"name": "py"},
    )
    assert renamed.status_code == 200
    again = await client.get(f"/v1/bookmarks/{bookmark_id}", headers=headers)
    assert again.json()["tags"] == ["docs", "py"]

    deleted_note = await client.delete(f"/v1/notes/{note_id}", headers=headers)
    assert deleted_note.status_code == 204
    missing_note = await client.get(f"/v1/notes/{note_id}", headers=headers)
    assert missing_note.status_code == 404

    blocked = await client.delete(f"/v1/collections/{collection_id}", headers=headers)
    assert blocked.status_code == 409
    await client.delete(f"/v1/bookmarks/{bookmark_id}", headers=headers)
    removed = await client.delete(f"/v1/collections/{collection_id}", headers=headers)
    assert removed.status_code == 204


async def test_filters_search_and_cursor_pagination(client: AsyncClient) -> None:
    token = await register(client)
    headers = auth(token)
    first = await create_collection(client, token, "Alpha")
    second = await create_collection(client, token, "Beta")
    for index, collection_id in enumerate([first, first, second, second, second]):
        response = await client.post(
            "/v1/bookmarks",
            headers=headers,
            json={
                "url": f"https://example.com/{index}",
                "title": "FastAPI guide" if index == 0 else f"Link {index}",
                "description": "search-target" if index == 3 else None,
                "notes": None,
                "collection_id": collection_id,
                "tags": ["keep"] if index % 2 == 0 else ["skip"],
                "is_favorite": index == 4,
            },
        )
        assert response.status_code == 201, response.text

    seen: list[str] = []
    cursor: str | None = None
    more = True
    while more:
        params: dict[str, str | int] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = await client.get("/v1/bookmarks", headers=headers, params=params)
        assert page.status_code == 200
        body = page.json()
        assert set(body) >= {"items", "next_cursor", "has_more"}
        seen.extend(item["id"] for item in body["items"])
        more = body["has_more"]
        cursor = body["next_cursor"]
        if more:
            assert cursor
        assert len(body["items"]) <= 2
    assert len(seen) == 5
    assert len(set(seen)) == 5

    favorites = await client.get("/v1/bookmarks", headers=headers, params={"is_favorite": True})
    assert favorites.status_code == 200
    assert len(favorites.json()["items"]) == 1
    assert favorites.json()["items"][0]["is_favorite"] is True

    tagged = await client.get("/v1/bookmarks", headers=headers, params={"tag": "keep"})
    assert len(tagged.json()["items"]) == 3

    in_alpha = await client.get("/v1/bookmarks", headers=headers, params={"collection_id": first})
    assert len(in_alpha.json()["items"]) == 2

    found = await client.get("/v1/bookmarks", headers=headers, params={"q": "search-target"})
    assert len(found.json()["items"]) == 1
    assert found.json()["items"][0]["description"] == "search-target"

    collections = await client.get(
        "/v1/collections", headers=headers, params={"q": "alp", "limit": 1}
    )
    assert collections.status_code == 200
    assert collections.json()["items"][0]["name"] == "Alpha"
    assert collections.json()["has_more"] is False

    bad_cursor = await client.get("/v1/bookmarks", headers=headers, params={"cursor": "nope"})
    assert bad_cursor.status_code == 400
    assert bad_cursor.headers["content-type"].startswith("application/problem+json")
    assert bad_cursor.json()["type"].endswith("#bad-request")


async def test_users_cannot_see_each_others_rows(client: AsyncClient) -> None:
    ada = await register(client, email="ada@example.com")
    grace = await register(client, email="grace@example.com")
    collection_id = await create_collection(client, ada, "Private")
    created = await client.post(
        "/v1/bookmarks",
        headers=auth(ada),
        json={
            "url": "https://example.com/private",
            "title": "Private",
            "collection_id": collection_id,
            "tags": ["secret"],
            "is_favorite": False,
        },
    )
    bookmark_id = created.json()["id"]
    hidden = await client.get(f"/v1/bookmarks/{bookmark_id}", headers=auth(grace))
    assert hidden.status_code == 404
    foreign = await client.get(
        "/v1/bookmarks", headers=auth(grace), params={"collection_id": collection_id}
    )
    assert foreign.status_code == 404
    grace_list = await client.get("/v1/bookmarks", headers=auth(grace))
    assert grace_list.json()["items"] == []


async def test_duplicate_names_and_validation(client: AsyncClient) -> None:
    token = await register(client)
    headers = auth(token)
    await create_collection(client, token, "Work")
    again = await client.post("/v1/collections", headers=headers, json={"name": "work"})
    assert again.status_code == 409
    missing = await client.post(
        "/v1/bookmarks",
        headers=headers,
        json={"url": "not a url", "title": "x", "collection_id": str(uuid.uuid4())},
    )
    assert missing.status_code == 422
    assert missing.headers["content-type"].startswith("application/problem+json")
    tag = await client.post("/v1/tags", headers=headers, json={"name": "Work"})
    assert tag.status_code == 201
    duplicate = await client.post("/v1/tags", headers=headers, json={"name": "work"})
    assert duplicate.status_code == 409


async def test_seed_is_idempotent(client: AsyncClient) -> None:
    await seed()
    await seed()
    logged_in = await client.post(
        "/v1/auth/login",
        json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
    )
    assert logged_in.status_code == 200
    bookmarks = await client.get("/v1/bookmarks", headers=auth(logged_in.json()["access_token"]))
    assert bookmarks.status_code == 200
    assert len(bookmarks.json()["items"]) == 2


async def test_forbidden_and_internal_errors_use_problem_json() -> None:
    application = create_app_for_errors()
    async with application.router.lifespan_context(application):
        transport = ASGITransport(app=application, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            denied = await http.get("/v1/_test/forbidden")
            failed = await http.get("/v1/_test/boom")
    assert denied.status_code == 403
    assert denied.json()["type"].endswith("#forbidden")
    assert denied.headers["content-type"].startswith("application/problem+json")
    assert failed.status_code == 500
    assert failed.json()["detail"] == "An unexpected error occurred."
    assert "secret" not in failed.text
    assert failed.json()["type"].endswith("#internal-error")


def create_app_for_errors() -> FastAPI:
    application = create_app()

    @application.get("/v1/_test/forbidden")
    async def _forbidden() -> dict[str, str]:
        raise forbidden("You cannot do that.")

    @application.get("/v1/_test/boom")
    async def _boom() -> dict[str, str]:
        raise RuntimeError("secret boom")

    return application
