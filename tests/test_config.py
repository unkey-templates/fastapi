import ssl

import pytest

from app.config import Settings, load_settings
from app.database import normalize_database_url

_SECRET = "s" * 32
_URL = "postgresql://bookmarks:bookmarks@127.0.0.1:5432/bookmarks"


def test_reads_settings() -> None:
    settings = load_settings(
        {
            "PORT": "3000",
            "UNKEY_REGION": "us-east-1",
            "UNKEY_DEPLOYMENT_ID": "d_1",
            "DATABASE_URL": _URL,
            "DATABASE_UNPOOLED_URL": "postgresql://bookmarks:bookmarks@127.0.0.1:5432/direct",
            "JWT_SECRET": _SECRET,
            "JWT_ACCESS_TOKEN_MINUTES": "15",
            "LOG_LEVEL": "debug",
        }
    )
    assert settings == Settings(
        port=3000,
        region="us-east-1",
        deployment_id="d_1",
        database_url=_URL,
        database_unpooled_url="postgresql://bookmarks:bookmarks@127.0.0.1:5432/direct",
        jwt_secret=_SECRET,
        jwt_access_token_minutes=15,
        log_level="debug",
    )
    assert settings.migration_url.endswith("/direct")


def test_unpooled_url_falls_back_to_database_url() -> None:
    settings = load_settings({"DATABASE_URL": _URL, "JWT_SECRET": _SECRET})
    assert settings.migration_url == _URL
    assert settings.port == 8080
    assert settings.region == "local"
    assert settings.deployment_id is None


@pytest.mark.parametrize(
    ("env", "match"),
    [
        ({"PORT": "abc", "DATABASE_URL": _URL, "JWT_SECRET": _SECRET}, "PORT"),
        ({"PORT": "0", "DATABASE_URL": _URL, "JWT_SECRET": _SECRET}, "PORT"),
        ({"PORT": "70000", "DATABASE_URL": _URL, "JWT_SECRET": _SECRET}, "PORT"),
        ({"JWT_SECRET": _SECRET}, "DATABASE_URL"),
        ({"DATABASE_URL": "mysql://localhost/db", "JWT_SECRET": _SECRET}, "DATABASE_URL"),
        ({"DATABASE_URL": _URL, "JWT_SECRET": "short"}, "JWT_SECRET"),
        (
            {"DATABASE_URL": _URL, "JWT_SECRET": _SECRET, "JWT_ACCESS_TOKEN_MINUTES": "0"},
            "JWT_ACCESS_TOKEN_MINUTES",
        ),
        (
            {"DATABASE_URL": _URL, "JWT_SECRET": _SECRET, "LOG_LEVEL": "loud"},
            "LOG_LEVEL",
        ),
    ],
)
def test_rejects_invalid_settings(env: dict[str, str], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        load_settings(env)


def test_normalizes_postgres_url_and_disables_statement_cache() -> None:
    url, args = normalize_database_url(
        "postgresql://user:secret@db.example:6432/bookmarks?sslmode=verify-full"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in url
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_cache_size"] == 0
    assert isinstance(args["ssl"], ssl.SSLContext)


def test_normalizes_postgres_scheme_and_existing_asyncpg_url() -> None:
    postgres_url, _args = normalize_database_url("postgres://user:secret@db.example/bookmarks")
    async_url, args = normalize_database_url(
        "postgresql+asyncpg://user:secret@db.example/bookmarks"
    )
    assert postgres_url.startswith("postgresql+asyncpg://")
    assert async_url.startswith("postgresql+asyncpg://")
    assert args["statement_cache_size"] == 0
