"""Consistent JSON error structure and exception handlers.

Every error response has the shape:
    {"error": {"code": "SOME_CODE", "message": "Human readable", "details": {...} | [...] | null}}
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("milkcast.errors")


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None, headers: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def bad_request(message: str, code: str = "BAD_REQUEST", details: Any = None) -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, code, message, details)


def unauthorized(message: str = "Authentication required", code: str = "UNAUTHENTICATED") -> AppError:
    return AppError(status.HTTP_401_UNAUTHORIZED, code, message, headers={"WWW-Authenticate": "Bearer"})


def forbidden(message: str = "You do not have permission to perform this action", code: str = "FORBIDDEN") -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, code, message)


def not_found(entity: str = "Resource") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", f"{entity} not found")


def conflict(message: str, code: str = "CONFLICT", details: Any = None) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, code, message, details)


def validation_error(message: str, details: Any = None, code: str = "VALIDATION_ERROR") -> AppError:
    return AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, code, message, details)


def _body(code: str, message: str, details: Any = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, exc.details), headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code = _STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(status_code=exc.status_code, content=_body(code, message), headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
            details.append({"field": ".".join(loc) or None, "message": err.get("msg", "Invalid value"), "type": err.get("type")})
        # Malformed JSON bodies are 400, field validation failures are 422.
        if any(d["type"] == "json_invalid" for d in details):
            return JSONResponse(status_code=400, content=_body("MALFORMED_REQUEST", "Malformed JSON request body", details))
        return JSONResponse(status_code=422, content=_body("VALIDATION_ERROR", "One or more fields are invalid", details))

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError):
        logger.warning("Integrity error: %s", exc.orig.__class__.__name__ if exc.orig else "unknown")
        return JSONResponse(status_code=409, content=_body("CONFLICT", "The operation conflicts with existing data"))

    @app.exception_handler(OperationalError)
    async def _db_unavailable(_: Request, exc: OperationalError):
        logger.error("Database operational error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=503, content=_body("DATABASE_UNAVAILABLE", "The database is temporarily unavailable. Please retry shortly.")
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        logger.exception("Unhandled server error")
        return JSONResponse(status_code=500, content=_body("INTERNAL_ERROR", "An unexpected error occurred"))
