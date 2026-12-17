import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_PORT = 8080


@dataclass(frozen=True, slots=True)
class Settings:
    port: int
    region: str
    deployment_id: str | None


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Read runtime settings from the environment.

    Unkey sets PORT (8080 by default), UNKEY_REGION and UNKEY_DEPLOYMENT_ID on every instance.
    """
    source = os.environ if env is None else env
    raw_port = source.get("PORT", str(DEFAULT_PORT))
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f'PORT must be an integer, got "{raw_port}"') from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got {port}")
    return Settings(
        port=port,
        region=source.get("UNKEY_REGION", "local"),
        deployment_id=source.get("UNKEY_DEPLOYMENT_ID"),
    )
