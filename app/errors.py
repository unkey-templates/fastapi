from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.constants import PROBLEM_DOCS
from app.logging import current_request_id

_TITLES = {
    400: ("Bad request", "bad-request"),
    401: ("Unauthorized", "unauthorized"),
    403: ("Forbidden", "forbidden"),
    404: ("Not found", "not-found"),
    405: ("Method not allowed", "method-not-allowed"),
    409: ("Conflict", "conflict"),
    422: ("Validation error", "validation-error"),
    500: ("Internal server error", "internal-error"),
    503: ("Service unavailable", "service-unavailable"),
}


class ProblemError(BaseModel):
    detail: str
    pointer: str | None = None


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str
    errors: list[ProblemError] = Field(default_factory=list)


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        title: str,
        detail: str,
        type_slug: str,
        errors: list[ProblemError] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.type_slug = type_slug
        self.errors = errors or []


def bad_request(detail: str) -> AppError:
    return AppError(400, "Bad request", detail, "bad-request")


def unauthorized(detail: str = "Authentication is required.") -> AppError:
    return AppError(401, "Unauthorized", detail, "unauthorized")


def forbidden(detail: str) -> AppError:
    return AppError(403, "Forbidden", detail, "forbidden")


def not_found(detail: str) -> AppError:
    return AppError(404, "Not found", detail, "not-found")


def conflict(detail: str) -> AppError:
    return AppError(409, "Conflict", detail, "conflict")


def validation_problem(detail: str, pointer: str) -> AppError:
    return AppError(
        422,
        "Validation error",
        "Request validation failed.",
        "validation-error",
        errors=[ProblemError(detail=detail, pointer=pointer)],
    )


def problem_type(slug: str) -> str:
    return f"{PROBLEM_DOCS}#{slug}"


def problem_response(
    request: Request,
    error: AppError,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = Problem(
        type=problem_type(error.type_slug),
        title=error.title,
        status=error.status_code,
        detail=error.detail,
        instance=request.url.path,
        request_id=current_request_id(),
        errors=error.errors,
    )
    response_headers = dict(headers or {})
    if error.status_code == 401:
        response_headers.setdefault("WWW-Authenticate", "Bearer")
    return JSONResponse(
        status_code=error.status_code,
        content=payload.model_dump(mode="json"),
        media_type="application/problem+json",
        headers=response_headers,
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [_problem_error(item) for item in exc.errors()]
        if not errors:
            errors = [ProblemError(detail="Request validation failed.")]
        return problem_response(
            request,
            AppError(
                422,
                "Validation error",
                "Request validation failed.",
                "validation-error",
                errors=errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        title, slug = _TITLES.get(exc.status_code, ("Error", "error"))
        detail = exc.detail if isinstance(exc.detail, str) else title
        return problem_response(request, AppError(exc.status_code, title, detail, slug))

    @app.exception_handler(IntegrityError)
    async def handle_integrity(request: Request, exc: IntegrityError) -> JSONResponse:
        state = _sqlstate(exc)
        if state == "23505":
            return problem_response(request, conflict("This record already exists."))
        if state == "23503":
            return problem_response(
                request, conflict("This record is still referenced by something else.")
            )
        return problem_response(
            request,
            AppError(
                500,
                "Internal server error",
                "An unexpected error occurred.",
                "internal-error",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        import structlog

        structlog.get_logger("app.error").error(
            "unhandled_exception",
            error_type=type(exc).__name__,
            exc_info=exc,
        )
        return problem_response(
            request,
            AppError(
                500,
                "Internal server error",
                "An unexpected error occurred.",
                "internal-error",
            ),
        )


def _problem_error(item: object) -> ProblemError:
    if not isinstance(item, dict):
        return ProblemError(detail="Invalid value.")
    message = item.get("msg", "Invalid value.")
    return ProblemError(detail=str(message), pointer=_pointer(item.get("loc")))


def _pointer(loc: object) -> str:
    if not isinstance(loc, (list, tuple)) or not loc:
        return "/"
    parts = [str(part).replace("~", "~0").replace("/", "~1") for part in loc]
    return "/" + "/".join(parts)


def _sqlstate(exc: IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state else None
