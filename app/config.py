import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 8000
MIN_JWT_SECRET_LENGTH = 32
_POSTGRES_PREFIXES = (
    "postgres://",
    "postgresql://",
    "postgresql+asyncpg://",
    "postgresql+psycopg://",
    "postgresql+psycopg2://",
)
_LOG_LEVELS = {"debug", "info", "warning", "error", "critical"}


@dataclass(frozen=True, slots=True)
class Settings:
    port: int
    region: str
    deployment_id: str | None
    database_url: str
    database_unpooled_url: str | None
    jwt_secret: str
    jwt_access_token_minutes: int
    log_level: str

    @property
    def migration_url(self) -> str:
        return self.database_unpooled_url or self.database_url


def load_dotenv_file(path: Path | None = None) -> None:
    """Load a local .env without overriding variables that are already set."""
    env_path = path or Path(".env")
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Read runtime settings.

    Unkey sets PORT, UNKEY_REGION, and UNKEY_DEPLOYMENT_ID on every instance.
    DATABASE_URL is the pooled Postgres URL. Alembic prefers DATABASE_UNPOOLED_URL.
    """
    if env is None:
        load_dotenv_file()
        source: Mapping[str, str] = os.environ
    else:
        source = env

    raw_port = source.get("PORT", str(DEFAULT_PORT))
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f'PORT must be an integer, got "{raw_port}"') from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got {port}")

    database_url = _postgres_url(source.get("DATABASE_URL", ""), "DATABASE_URL")
    unpooled_raw = source.get("DATABASE_UNPOOLED_URL", "").strip()
    database_unpooled_url = (
        _postgres_url(unpooled_raw, "DATABASE_UNPOOLED_URL") if unpooled_raw else None
    )

    jwt_secret = source.get("JWT_SECRET", "")
    if len(jwt_secret) < MIN_JWT_SECRET_LENGTH:
        raise ValueError(f"JWT_SECRET must be at least {MIN_JWT_SECRET_LENGTH} characters")

    raw_minutes = source.get("JWT_ACCESS_TOKEN_MINUTES", "60")
    try:
        jwt_minutes = int(raw_minutes)
    except ValueError as exc:
        raise ValueError("JWT_ACCESS_TOKEN_MINUTES must be an integer") from exc
    if not 1 <= jwt_minutes <= 60 * 24 * 14:
        raise ValueError("JWT_ACCESS_TOKEN_MINUTES must be between 1 and 20160")

    log_level = source.get("LOG_LEVEL", "info").strip().lower()
    if log_level not in _LOG_LEVELS:
        raise ValueError("LOG_LEVEL must be debug, info, warning, error, or critical")

    return Settings(
        port=port,
        region=source.get("UNKEY_REGION", "local"),
        deployment_id=source.get("UNKEY_DEPLOYMENT_ID") or None,
        database_url=database_url,
        database_unpooled_url=database_unpooled_url,
        jwt_secret=jwt_secret,
        jwt_access_token_minutes=jwt_minutes,
        log_level=log_level,
    )


def _postgres_url(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned.startswith(_POSTGRES_PREFIXES):
        raise ValueError(
            f"{label} must be a PostgreSQL URL such as postgresql:// or postgresql+asyncpg://"
        )
    return cleaned
