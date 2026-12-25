import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import NullPool

from app.config import load_settings
from app.database import create_db_engine
from app.main import create_app
from app.models import Bookmark
from app.sample_data import SAMPLE_BOOKMARKS, SAMPLE_COLLECTIONS, SHOWCASE_EMAIL, SampleBookmark
from app.seed import seed, seed_showcase
from tests.helpers import auth, create_collection, register


def _order(row: SampleBookmark) -> tuple[datetime, uuid.UUID]:
    return row.created_at, row.id


@asynccontextmanager
async def _database() -> AsyncIterator[AsyncSession]:
    engine = create_db_engine(load_settings().database_url, poolclass=NullPool)
    try:
        async with AsyncSession(engine) as session:
            yield session
    finally:
        await engine.dispose()


async def test_root_serves_the_demo_page(client: AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    for link in ("/docs", "/redoc", "/openapi.json"):
        assert f'href="{link}"' in response.text
    for asset in ("/assets/app.js", "/assets/styles.css", "/assets/favicon.svg"):
        assert asset in response.text
        assert (await client.get(asset)).status_code == 200


async def test_public_responses_have_no_runtime_metadata(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UNKEY_DEPLOYMENT_ID", "d_leakcheck")
    monkeypatch.setenv("UNKEY_REGION", "region-leakcheck")
    for path in ("/", "/healthz", "/openapi.json", "/demo/collections", "/demo/bookmarks"):
        text = (await client.get(path)).text
        for leak in ("leakcheck", "deployment_id", "deploymentId", '"region"', '"port"'):
            assert leak not in text, f"{leak} in {path}"


async def test_demo_serves_samples_without_rows_or_a_token(client: AsyncClient) -> None:
    collections = await client.get("/demo/collections")
    bookmarks = await client.get("/demo/bookmarks", params={"limit": 100})
    assert collections.status_code == bookmarks.status_code == 200
    assert bookmarks.headers["x-demo-source"] == "sample"
    assert len(collections.json()["items"]) == len(SAMPLE_COLLECTIONS)
    assert len(bookmarks.json()["items"]) == len(SAMPLE_BOOKMARKS)
    counts = sum(row["bookmark_count"] for row in collections.json()["items"])
    assert counts == len(SAMPLE_BOOKMARKS)


async def test_demo_filters(client: AsyncClient) -> None:
    async def titles(**params: str | int) -> list[str]:
        response = await client.get("/demo/bookmarks", params={"limit": 100, **params})
        assert response.status_code == 200, response.text
        return [row["title"] for row in response.json()["items"]]

    assert await titles(q="OFFSET") == ["Use The Index, Luke"]
    assert await titles(q="nothing matches this") == []
    assert "uv" in await titles(tag="python")
    assert "uv" not in await titles(tag="python", q="fastapi")
    favorites = await titles(is_favorite="true")
    assert len(favorites) == sum(row.is_favorite for row in SAMPLE_BOOKMARKS)
    postgres = next(row for row in SAMPLE_COLLECTIONS if row.name == "Postgres")
    expected = sum(row.collection == "Postgres" for row in SAMPLE_BOOKMARKS)
    assert len(await titles(collection_id=str(postgres.id))) == expected

    missing = "00000000-0000-0000-0000-000000000000"
    unknown = await client.get("/demo/bookmarks", params={"collection_id": missing})
    assert unknown.status_code == 404
    assert (await client.get(f"/demo/bookmarks/{missing}")).status_code == 404
    assert (await client.get("/demo/bookmarks", params={"cursor": "nope"})).status_code == 400


async def test_demo_pagination_visits_every_bookmark_once(client: AsyncClient) -> None:
    seen: list[str] = []
    cursor = ""
    while True:
        page = (await client.get("/demo/bookmarks", params={"limit": 7, "cursor": cursor})).json()
        seen += [row["id"] for row in page["items"]]
        if not page["has_more"]:
            break
        cursor = page["next_cursor"]
    assert seen == [str(row.id) for row in sorted(SAMPLE_BOOKMARKS, key=_order, reverse=True)]
    detail = await client.get(f"/demo/bookmarks/{seen[0]}")
    assert detail.json()["id"] == seen[0]


async def test_demo_reads_seeded_rows_from_postgres(client: AsyncClient) -> None:
    await seed()
    await seed()
    async with _database() as session:
        row = await session.scalar(select(Bookmark).where(Bookmark.id == SAMPLE_BOOKMARKS[0].id))
        assert row is not None
        row.title = "Edited in Postgres"
        await session.commit()
    response = await client.get("/demo/bookmarks", params={"limit": 100})
    assert response.headers["x-demo-source"] == "postgres"
    titles = [item["title"] for item in response.json()["items"]]
    assert titles[0] == "Edited in Postgres"
    assert len(titles) == len(SAMPLE_BOOKMARKS)


async def test_demo_tops_up_a_nearly_empty_library(client: AsyncClient) -> None:
    async with _database() as session:
        await seed_showcase(session)
        keep = [row.id for row in SAMPLE_BOOKMARKS[:2]]
        await session.execute(delete(Bookmark).where(Bookmark.id.not_in(keep)))
        await session.commit()
    response = await client.get("/demo/bookmarks", params={"limit": 100})
    assert response.headers["x-demo-source"] == "postgres+sample"
    assert len(response.json()["items"]) == len(SAMPLE_BOOKMARKS)


async def test_demo_never_shows_registered_users_rows(client: AsyncClient) -> None:
    token = await register(client)
    collection_id = await create_collection(client, token, "Private")
    created = await client.post(
        "/v1/bookmarks",
        headers=auth(token),
        json={
            "url": "https://example.com/secret",
            "title": "Secret",
            "collection_id": collection_id,
        },
    )
    assert created.status_code == 201
    assert "Private" not in (await client.get("/demo/collections")).text
    listing = await client.get("/demo/bookmarks", params={"limit": 100})
    assert "example.com/secret" not in listing.text
    detail = await client.get(f"/demo/bookmarks/{created.json()['id']}")
    assert detail.status_code == 404


async def test_nobody_can_sign_in_as_the_showcase_account(client: AsyncClient) -> None:
    credentials = {"email": SHOWCASE_EMAIL, "password": "correct-horse"}
    assert (await client.post("/v1/auth/register", json=credentials)).status_code == 422
    assert (await client.post("/v1/auth/login", json=credentials)).status_code == 422


async def test_demo_is_read_only_and_writes_need_a_token(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    for path, item in spec["paths"].items():
        if path.startswith("/demo"):
            assert set(item) == {"get"}
            assert "401" not in item["get"]["responses"]
    for method in ("POST", "PATCH", "DELETE"):
        assert (await client.request(method, "/demo/bookmarks")).status_code == 405
    body = {
        "url": "https://example.com/",
        "title": "Example",
        "collection_id": str(SAMPLE_COLLECTIONS[0].id),
    }
    assert (await client.post("/v1/bookmarks", json=body)).status_code == 401
    path = f"/v1/bookmarks/{SAMPLE_BOOKMARKS[0].id}"
    assert (await client.patch(path, json={"title": "x"})).status_code == 401
    assert (await client.delete(path)).status_code == 401


async def test_demo_works_while_postgres_is_down() -> None:
    settings = load_settings(
        {
            "DATABASE_URL": "postgresql://appuser:secret@127.0.0.1:1/postgres",
            "JWT_SECRET": "test-jwt-secret-that-is-at-least-32-characters",
        }
    )
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            response = await http.get("/demo/bookmarks")
    assert response.status_code == 200
    assert response.headers["x-demo-source"] == "sample"
