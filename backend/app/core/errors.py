import json
import logging
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import Error as PsycopgError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

DATABASE_ERRORS = (SQLAlchemyError, PsycopgError)
generation_logger = logging.getLogger("posterai.generation")
generation_logger.setLevel(logging.INFO)
if not generation_logger.hasHandlers():
    generation_logger.addHandler(logging.StreamHandler())


def log_failure(
    service: str,
    category: str,
    workflow_id: str | None = None,
    status: int | None = None,
    stage: str | None = None,
    *,
    model: str | None = None,
    message: str | None = None,
) -> None:
    # Only internal enums and generated identifiers. Never include exception text.
    generation_logger.warning(
        json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "service": service,
                "category": category,
                "workflow_id": workflow_id or str(uuid4()),
                "http_status": status,
                "stage": stage,
                **(
                    {"model": model, "message": message, "fallback_attempted": False}
                    if message
                    else {}
                ),
            }
        )
    )


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def install_errors(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    async def domain(_: Request, exc: Problem):
        if exc.code in {"storage", "missing_image"}:
            log_failure("storage", exc.code, status=exc.status)
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        return error(422, "invalid_input", "Check your entries and try again.")

    @app.exception_handler(HTTPException)
    async def http(_: Request, exc: HTTPException):
        return error(exc.status_code, "http_error", "Request could not be completed.")

    @app.exception_handler(IntegrityError)
    async def conflict(_: Request, exc: IntegrityError):
        return error(
            409,
            "conflict",
            "Duplicate or conflicting data. Refresh and check your entries.",
        )

    @app.exception_handler(PsycopgError)
    @app.exception_handler(SQLAlchemyError)
    async def database(_: Request, exc: SQLAlchemyError):
        log_failure("database", "database_unavailable", status=503)
        return error(
            503,
            "database_unavailable",
            "The database is temporarily unavailable. Please try again shortly.",
        )

    @app.middleware("http")
    async def safe_errors(request: Request, call_next):
        if (
            hasattr(request.app.state, "sessions")
            and request.method == "POST"
            and (
                (
                    request.url.path.startswith("/api/businesses/")
                    and request.url.path.endswith("/assets")
                )
                or request.url.path == "/api/posters/with-reference"
            )
        ):
            length = request.headers.get("content-length", "")
            if (
                not length.isdigit()
                or len(length) > 12
                or int(length) > request.app.state.settings.asset_max_bytes + 65536
            ):
                return error(
                    413, "too_large", "Provide an image within the upload limit."
                )
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - final boundary for unhandled failures
            # Don't forward exceptions containing user input to the ASGI logger.
            return error(
                500, "internal_error", "Something went wrong. Please try again."
            )
        if request.url.path.startswith(
            ("/api/auth/", "/api/businesses", "/api/posters")
        ):
            response.headers["Cache-Control"] = "no-store"
        return response
