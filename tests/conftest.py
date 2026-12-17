import os
from collections.abc import AsyncIterator

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://bookmarks:bookmarks@127.0.0.1:5432/bookmarks",
)
os.environ.setdefault("DATABASE_UNPOOLED_URL", os.environ["DATABASE_URL"])
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-that-is-at-least-32-characters")
os.environ.setdefault("JWT_ACCESS_TOKEN_MINUTES", "60")
os.environ.setdefault("LOG_LEVEL", "info")

import pytest
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic import command
from app.main import create_app

_TRUNCATE = (
    "TRUNCATE TABLE bookmark_tags, notes, bookmarks, tags, collections, users "
    "RESTART IDENTITY CASCADE"
)


@pytest.fixture(scope="session", autouse=True)
def apply_migrations() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    application = create_app()
    async with application.router.lifespan_context(application):
        engine: AsyncEngine = application.state.engine
        await _truncate(engine)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            yield http
        await _truncate(engine)


async def _truncate(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text(_TRUNCATE))
