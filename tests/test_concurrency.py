import asyncio

import pytest
from httpx2 import AsyncClient
from sqlalchemy import func, select

from app.config import load_settings
from app.database import create_db_engine
from app.models import Collection
from tests.helpers import auth, create_collection, register


async def test_same_new_tag_from_parallel_writes_all_succeed(client: AsyncClient) -> None:
    """Two bookmarks naming the same brand new tag must not collide."""
    token = await register(client)
    headers = auth(token)
    collection_id = await create_collection(client, token)

    async def save(index: int) -> int:
        response = await client.post(
            "/v1/bookmarks",
            headers=headers,
            json={
                "url": f"https://example.com/{index}",
                "title": f"Link {index}",
                "collection_id": collection_id,
                "tags": ["shared", "also-shared"],
            },
        )
        return response.status_code

    codes = await asyncio.gather(*[save(index) for index in range(5)])
    assert codes == [201] * 5

    tags = await client.get("/v1/tags", headers=headers)
    names = sorted(item["name"] for item in tags.json()["items"])
    assert names == ["also-shared", "shared"]

    listed = await client.get("/v1/bookmarks", headers=headers, params={"tag": "shared"})
    assert len(listed.json()["items"]) == 5
    for item in listed.json()["items"]:
        assert item["tags"] == ["also-shared", "shared"]


async def test_repeated_tag_names_reuse_one_row(client: AsyncClient) -> None:
    token = await register(client)
    headers = auth(token)
    collection_id = await create_collection(client, token)
    first = await client.post(
        "/v1/bookmarks",
        headers=headers,
        json={
            "url": "https://example.com/a",
            "title": "A",
            "collection_id": collection_id,
            "tags": ["reuse"],
        },
    )
    assert first.status_code == 201
    second = await client.post(
        "/v1/bookmarks",
        headers=headers,
        json={
            "url": "https://example.com/b",
            "title": "B",
            "collection_id": collection_id,
            "tags": ["reuse"],
        },
    )
    assert second.status_code == 201
    tags = await client.get("/v1/tags", headers=headers)
    assert [item["name"] for item in tags.json()["items"]] == ["reuse"]


async def test_delete_blocked_by_a_late_reference_is_problem_json(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A foreign key violation at commit must still become problem+json.

    The guard in delete_collection races a bookmark written just after the
    count. Forcing the count to 0 reproduces that window: the DELETE then fails
    on fk_bookmarks_collection_id_collections while the handler is still able
    to replace the response.
    """
    token = await register(client)
    headers = auth(token)
    collection_id = await create_collection(client, token)
    bookmark = await client.post(
        "/v1/bookmarks",
        headers=headers,
        json={
            "url": "https://example.com/pinned",
            "title": "Pinned",
            "collection_id": collection_id,
        },
    )
    assert bookmark.status_code == 201

    import app.api.collections as collections_module

    async def no_bookmarks(session: object, collection_id: object) -> int:
        return 0

    monkeypatch.setattr(collections_module, "_count", no_bookmarks)

    response = await client.delete(f"/v1/collections/{collection_id}", headers=headers)
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("#conflict")
    assert response.json()["request_id"]

    monkeypatch.undo()
    still_there = await client.get(f"/v1/collections/{collection_id}", headers=headers)
    assert still_there.status_code == 200
    assert still_there.json()["bookmark_count"] == 1


async def test_failed_write_leaves_nothing_behind(client: AsyncClient) -> None:
    """A rejected duplicate must not persist a half written row."""
    token = await register(client)
    headers = auth(token)
    await create_collection(client, token, "Work")
    rejected = await client.post("/v1/collections", headers=headers, json={"name": "WORK"})
    assert rejected.status_code == 409

    listed = await client.get("/v1/collections", headers=headers)
    assert [item["name"] for item in listed.json()["items"]] == ["Work"]


async def test_writes_are_durable_across_sessions(client: AsyncClient) -> None:
    """Endpoints commit themselves now, so the row must outlive the request."""
    token = await register(client)
    headers = auth(token)
    created = await client.post("/v1/collections", headers=headers, json={"name": "Durable"})
    assert created.status_code == 201

    engine = create_db_engine(load_settings().database_url)
    try:
        async with engine.connect() as connection:
            total = await connection.scalar(
                select(func.count()).select_from(Collection).where(Collection.name == "Durable")
            )
    finally:
        await engine.dispose()
    assert total == 1
