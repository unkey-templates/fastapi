import json

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

import main
from app.config import load_settings
from app.database import create_db_engine
from app.main import create_app


async def test_root_points_at_docs(client: AsyncClient) -> None:
    response = await client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Bookmarks & Collections API"
    assert body["docs"] == "/docs"
    assert body["redoc"] == "/redoc"
    assert body["openapi"] == "/openapi.json"
    assert body["health"] == "/healthz"
    assert body["port"] == load_settings().port
    assert response.headers["x-request-id"]


async def test_request_id_is_propagated(client: AsyncClient) -> None:
    response = await client.get("/", headers={"X-Request-Id": "trace-123"})
    assert response.headers["x-request-id"] == "trace-123"


async def test_healthz_checks_postgres(client: AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


async def test_healthz_reports_unreachable_database(capsys: pytest.CaptureFixture[str]) -> None:
    settings = load_settings(
        {
            "DATABASE_URL": (
                "postgresql://appuser:planetscale-secret-xyz@127.0.0.1:1/postgres"
                "?sslmode=verify-full&channel_binding=require"
            ),
            "JWT_SECRET": "test-jwt-secret-that-is-at-least-32-characters",
        }
    )
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = ASGITransport(app=application, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            response = await http.get("/healthz")
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Service unavailable"
    assert "planetscale-secret-xyz" not in response.text
    captured = capsys.readouterr().out
    assert "planetscale-secret-xyz" not in captured
    records = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    health = [record for record in records if record.get("event") == "database_unreachable"]
    assert health
    assert health[-1]["error_type"]
    assert "root certificate" not in health[-1]["error"]


async def test_docs_openapi_and_redoc(client: AsyncClient) -> None:
    docs = await client.get("/docs")
    redoc = await client.get("/redoc")
    spec = await client.get("/openapi.json")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()
    assert redoc.status_code == 200
    assert "redoc" in redoc.text.lower()
    assert spec.status_code == 200
    document = spec.json()
    assert document["openapi"] == "3.1.0"
    assert document["info"]["title"] == "Bookmarks & Collections API"
    assert "/v1/bookmarks" in document["paths"]
    assert "/v1/auth/register" in document["paths"]
    assert "Problem" in document["components"]["schemas"]
    bookmark_post = document["paths"]["/v1/bookmarks"]["post"]["responses"]["422"]
    assert "application/problem+json" in bookmark_post["content"]
    assert "422" not in document["paths"]["/"]["get"]["responses"]
    assert "422" not in document["paths"]["/healthz"]["get"]["responses"]
    assert "503" in document["paths"]["/healthz"]["get"]["responses"]


def test_root_main_exports_app() -> None:
    from app.main import app as package_app

    assert main.app is package_app


async def test_startup_does_not_migrate() -> None:
    admin = create_db_engine(load_settings().database_url)
    autocommit = admin.execution_options(isolation_level="AUTOCOMMIT")
    async with autocommit.connect() as connection:
        await connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = 'bookmarks_nomigrate' AND pid <> pg_backend_pid()"
            )
        )
        await connection.execute(text("DROP DATABASE IF EXISTS bookmarks_nomigrate"))
        await connection.execute(text("CREATE DATABASE bookmarks_nomigrate"))
    await admin.dispose()

    empty = make_url(load_settings().database_url).set(database="bookmarks_nomigrate")
    settings = load_settings(
        {
            "DATABASE_URL": empty.render_as_string(hide_password=False),
            "JWT_SECRET": "test-jwt-secret-that-is-at-least-32-characters",
        }
    )
    application = create_app(settings)
    try:
        async with application.router.lifespan_context(application):
            transport = ASGITransport(app=application)
            async with AsyncClient(transport=transport, base_url="http://test") as http:
                health = await http.get("/healthz")
            async with application.state.engine.connect() as connection:
                regclass = await connection.scalar(text("SELECT to_regclass('public.users')"))
    finally:
        await _drop_scratch_database()
    assert health.status_code == 200
    assert regclass is None


async def _drop_scratch_database() -> None:
    admin = create_db_engine(load_settings().database_url)
    autocommit = admin.execution_options(isolation_level="AUTOCOMMIT")
    async with autocommit.connect() as connection:
        await connection.execute(text("DROP DATABASE IF EXISTS bookmarks_nomigrate"))
    await admin.dispose()


async def test_request_log_is_json(client: AsyncClient, capsys: pytest.CaptureFixture[str]) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    captured = capsys.readouterr().out
    records = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    matches = [record for record in records if record.get("event") == "http_request"]
    assert matches
    record = matches[-1]
    assert record["method"] == "GET"
    assert record["path"] == "/healthz"
    assert record["status"] == 200
    assert isinstance(record["duration_ms"], (int, float))
    assert record["request_id"]
