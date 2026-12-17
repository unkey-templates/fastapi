from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.router import api_router
from app.config import Settings, load_settings
from app.constants import API_TITLE, API_VERSION
from app.database import create_db_engine
from app.errors import AppError, install_exception_handlers
from app.logging import RequestLoggingMiddleware, configure_logging, sanitize_log_message
from app.schemas import HealthResponse, RootResponse

_PROBLEM_CODES = {
    "400": "Bad request",
    "401": "Unauthorized",
    "403": "Forbidden",
    "404": "Not found",
    "409": "Conflict",
    "422": "Validation error",
    "500": "Internal server error",
}

_DESCRIPTION = (
    "Save links into collections, tag them, mark favorites, and keep notes. "
    "Create an account at /v1/auth/register, then send the JWT as "
    "Authorization: Bearer. List endpoints use cursor pagination. "
    "Errors use RFC 9457 application/problem+json."
)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or load_settings()
    configure_logging(config.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(config.database_url)
        app.state.engine = engine
        app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=_DESCRIPTION,
        lifespan=lifespan,
        license_info={"name": "MIT", "identifier": "MIT"},
        openapi_tags=[
            {"name": "Meta", "description": "Service info and health."},
            {"name": "Auth", "description": "Register, log in, and read the current user."},
            {"name": "Collections", "description": "Group bookmarks."},
            {"name": "Bookmarks", "description": "Saved links."},
            {"name": "Tags", "description": "Labels on your bookmarks."},
            {"name": "Notes", "description": "Notes attached to a bookmark."},
        ],
        swagger_ui_parameters={"docExpansion": "list", "filter": True, "tryItOutEnabled": True},
    )
    app.state.settings = config
    install_exception_handlers(app)
    app.include_router(api_router)

    @app.get("/", tags=["Meta"])
    async def root() -> RootResponse:
        return RootResponse(
            name=API_TITLE,
            version=API_VERSION,
            docs="/docs",
            redoc="/redoc",
            openapi="/openapi.json",
            health="/healthz",
            region=config.region,
            deployment_id=config.deployment_id,
        )

    @app.get("/healthz", tags=["Meta"], response_model=HealthResponse)
    async def healthz(request: Request) -> HealthResponse:
        # Confirms Postgres accepts a connection. It does not migrate or write.
        try:
            async with request.app.state.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception as exc:
            structlog.get_logger("app.health").error(
                "database_unreachable",
                error_type=type(exc).__name__,
                error=sanitize_log_message(str(exc)),
            )
            raise AppError(
                503,
                "Service unavailable",
                "Database is unreachable.",
                "service-unavailable",
            ) from exc
        return HealthResponse(status="ok", database="ok")

    app.add_middleware(RequestLoggingMiddleware)
    app.openapi = _openapi_with_problems(app)  # type: ignore[method-assign]
    return app


def _openapi_with_problems(app: FastAPI) -> Callable[[], dict[str, Any]]:
    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            openapi_version=app.openapi_version,
            description=app.description,
            routes=app.routes,
            tags=app.openapi_tags,
            license_info=app.license_info,
        )
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        components["Problem"] = _problem_schema()
        for path, path_item in schema.get("paths", {}).items():
            if not isinstance(path_item, dict):
                continue
            for method, operation in path_item.items():
                if method not in {"get", "post", "patch", "put", "delete"} or not isinstance(
                    operation, dict
                ):
                    continue
                responses = operation.setdefault("responses", {})
                responses["422"] = _problem_response("Validation error")
                if str(path).startswith("/v1"):
                    for code, title in _PROBLEM_CODES.items():
                        responses[code] = _problem_response(title)
                if path == "/healthz":
                    responses["503"] = _problem_response("Service unavailable")
        _drop_unused_validation_schemas(schema)
        app.openapi_schema = schema
        return schema

    return custom_openapi


def _problem_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "type",
            "title",
            "status",
            "detail",
            "instance",
            "request_id",
            "errors",
        ],
        "properties": {
            "type": {"type": "string"},
            "title": {"type": "string"},
            "status": {"type": "integer"},
            "detail": {"type": "string"},
            "instance": {"type": "string"},
            "request_id": {"type": "string"},
            "errors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["detail"],
                    "properties": {
                        "detail": {"type": "string"},
                        "pointer": {"type": "string"},
                    },
                },
            },
        },
    }


def _problem_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {
            "application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}
        },
    }


def _drop_unused_validation_schemas(schema: dict[str, Any]) -> None:
    blob = str(schema.get("paths", {}))
    components = schema.get("components", {}).get("schemas", {})
    for name in ("HTTPValidationError", "ValidationError"):
        if name in components and f"#/components/schemas/{name}" not in blob:
            del components[name]


# Imported by root main.py. Uvicorn loads this object. Migrations are not run here.
app = create_app()
