import ssl

from sqlalchemy.engine import make_url

from app.database import create_db_engine, normalize_database_url
from app.logging import sanitize_log_message


def test_require_uses_unverified_tls_and_strips_libpq_params() -> None:
    url, args = normalize_database_url(
        "postgresql://user:pass@host:6432/postgres?sslmode=require&channel_binding=require"
    )
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.host == "host"
    assert parsed.port == 6432
    assert parsed.database == "postgres"
    assert parsed.username == "user"
    assert "sslmode" not in url
    assert "channel_binding" not in url
    assert "channel_binding" not in args
    context = args["ssl"]
    assert isinstance(context, ssl.SSLContext)
    assert context.check_hostname is False
    assert context.verify_mode == ssl.CERT_NONE
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_cache_size"] == 0


def test_verify_full_uses_default_context() -> None:
    url, args = normalize_database_url(
        "postgresql://user:pass@host:6432/postgres?sslmode=verify-full&sslrootcert=system"
    )
    assert "sslmode" not in url
    assert "sslrootcert" not in url
    context = args["ssl"]
    assert isinstance(context, ssl.SSLContext)
    assert context.check_hostname is True
    assert context.verify_mode == ssl.CERT_REQUIRED


def test_verify_ca_checks_the_certificate_without_the_hostname() -> None:
    _url, args = normalize_database_url(
        "postgres://user:pass@host:5432/postgres?sslmode=verify-ca&sslcert=client.crt&sslkey=client.key"
    )
    context = args["ssl"]
    assert isinstance(context, ssl.SSLContext)
    assert context.check_hostname is False
    assert context.verify_mode == ssl.CERT_REQUIRED


def test_disable_turns_ssl_off() -> None:
    url, args = normalize_database_url(
        "postgresql://user:pass@localhost:5432/bookmarks?sslmode=disable"
    )
    assert "sslmode" not in url
    assert args["ssl"] is False
    assert args["statement_cache_size"] == 0


def test_local_url_without_sslmode_leaves_ssl_unset() -> None:
    url, args = normalize_database_url("postgresql://bookmarks:bookmarks@127.0.0.1:5432/bookmarks")
    assert url.startswith("postgresql+asyncpg://")
    assert "ssl" not in args
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_cache_size"] == 0


def test_postgres_scheme_and_asyncpg_scheme() -> None:
    postgres_url, postgres_args = normalize_database_url("postgres://user:pass@host/postgres")
    async_url, async_args = normalize_database_url("postgresql+asyncpg://user:pass@host/postgres")
    assert postgres_url.startswith("postgresql+asyncpg://")
    assert async_url.startswith("postgresql+asyncpg://")
    assert "ssl" not in postgres_args
    assert "ssl" not in async_args


def test_engine_url_does_not_carry_libpq_query() -> None:
    engine = create_db_engine(
        "postgresql://user:pass@host:6432/postgres?sslmode=verify-full&channel_binding=require"
    )
    try:
        _cargs, params = engine.dialect.create_connect_args(engine.url)
    finally:
        engine.sync_engine.dispose()
    assert "sslmode" not in params
    assert "channel_binding" not in params
    assert "sslrootcert" not in params
    assert "sslmode" not in str(engine.url)


def test_sanitize_log_message_drops_credentials() -> None:
    message = "failed postgresql://appuser:planetscale-secret-xyz@host:6432/postgres sslmode"
    redacted = sanitize_log_message(message)
    assert "planetscale-secret-xyz" not in redacted
    assert "appuser" not in redacted
    assert "postgresql://***@" in redacted
