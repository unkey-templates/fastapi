import ssl
from collections.abc import Mapping
from typing import Any

from sqlalchemy import MetaData
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import Pool

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

_ASYNC_DRIVERS = {
    "postgres": "postgresql+asyncpg",
    "postgresql": "postgresql+asyncpg",
    "postgresql+psycopg": "postgresql+asyncpg",
    "postgresql+psycopg2": "postgresql+asyncpg",
    "postgresql+asyncpg": "postgresql+asyncpg",
}

_SSL_DISABLE = {"disable", "allow", "false", "0"}
_SSL_NO_VERIFY = {"require", "prefer"}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def normalize_database_url(url: str) -> tuple[str, dict[str, Any]]:
    """Return an asyncpg URL and connect args that work with PlanetScale.

    `postgres://` and `postgresql://` become `postgresql+asyncpg://`. Libpq query
    parameters are removed from the URL. `asyncpg.connect()` rejects keys such
    as `sslmode` and `channel_binding`, and a `sslmode=verify-full` string makes
    asyncpg look for `~/.postgresql/root.crt` and fail before it opens a socket.
    `sslmode` is translated to `connect_args["ssl"]` instead. The statement
    cache is off so PgBouncer on port 6432 can serve the connection.
    """
    parsed = make_url(url)
    driver = _ASYNC_DRIVERS.get(parsed.drivername)
    if driver is None:
        raise ValueError(f"Unsupported database URL scheme: {parsed.drivername}")

    query = _query_map(parsed.query)
    sslmode = query.get("sslmode") or query.get("ssl")
    # Drop every libpq query parameter. Unknown keys become unexpected kwargs
    # on asyncpg.connect() and the connection never leaves the process.
    rendered = parsed.set(drivername=driver, query={}).render_as_string(hide_password=False)
    connect_args: dict[str, Any] = {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "timeout": 10,
        "server_settings": {"application_name": "bookmarks-api"},
    }
    if sslmode:
        connect_args["ssl"] = _ssl_from_mode(sslmode)
    return rendered, connect_args


def _query_map(query: Mapping[str, str | tuple[str, ...]]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for key, value in query.items():
        mapped[key] = value if isinstance(value, str) else value[-1]
    return mapped


def _ssl_from_mode(mode: str) -> ssl.SSLContext | bool:
    normalized = mode.strip().lower().replace("_", "-")
    if normalized in _SSL_DISABLE:
        return False
    if normalized in _SSL_NO_VERIFY:
        return _unverified_tls_context()
    if normalized == "verify-ca":
        context = ssl.create_default_context()
        context.check_hostname = False
        return context
    if normalized == "verify-full":
        return ssl.create_default_context()
    raise ValueError(f"Unsupported sslmode {mode!r}")


def _unverified_tls_context() -> ssl.SSLContext:
    """Encrypt without verifying the peer certificate (`sslmode=require`)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def create_db_engine(url: str, *, poolclass: type[Pool] | None = None) -> AsyncEngine:
    async_url, connect_args = normalize_database_url(url)
    kwargs: dict[str, Any] = {
        "connect_args": connect_args,
        "pool_pre_ping": True,
    }
    if poolclass is not None:
        kwargs["poolclass"] = poolclass
    else:
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10
    return create_async_engine(async_url, **kwargs)


def connect_args_for(url: str) -> Mapping[str, Any]:
    return normalize_database_url(url)[1]
