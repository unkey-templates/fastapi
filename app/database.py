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

# libpq query keys asyncpg.connect() does not accept as keywords.
_LIBPQ_ONLY_QUERY_KEYS = {
    "channel_binding",
    "gssencmode",
    "options",
    "passfile",
    "service",
    "servicefile",
    "sslcert",
    "sslcrl",
    "sslkey",
    "sslnegotiation",
    "sslpassword",
    "sslrootcert",
    "ssl_max_protocol_version",
    "ssl_min_protocol_version",
    "target_session_attrs",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def normalize_database_url(url: str) -> tuple[str, dict[str, Any]]:
    """Return an asyncpg URL and connect args that work behind PgBouncer.

    `postgresql://` and `postgresql+asyncpg://` both become the async driver.
    `statement_cache_size=0` turns off asyncpg's prepared-statement cache, which
    PgBouncer in transaction mode (PlanetScale's pooled port) cannot serve.
    SQLAlchemy's own cache is `prepared_statement_cache_size` and is cleared too.
    `sslmode` is translated to asyncpg's `ssl` argument.
    """
    parsed = make_url(url)
    driver = _ASYNC_DRIVERS.get(parsed.drivername)
    if driver is None:
        raise ValueError(f"Unsupported database URL scheme: {parsed.drivername}")

    query: dict[str, str] = {
        key: value if isinstance(value, str) else value[-1] for key, value in parsed.query.items()
    }
    sslmode = query.pop("sslmode", None)
    ssl = query.pop("ssl", None)
    query.pop("statement_cache_size", None)
    query.pop("prepared_statement_cache_size", None)
    for key in _LIBPQ_ONLY_QUERY_KEYS:
        query.pop(key, None)

    rendered = parsed.set(drivername=driver, query=query).render_as_string(hide_password=False)
    connect_args: dict[str, Any] = {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "timeout": 10,
        "server_settings": {"application_name": "bookmarks-api"},
    }
    if sslmode:
        connect_args["ssl"] = sslmode
    elif ssl:
        connect_args["ssl"] = ssl
    return rendered, connect_args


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
