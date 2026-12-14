"""Every error leaves the API as {"error": {"code", "message", "details"}}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.repository import ConflictError, NotFoundError

CODES = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
}


def error_response(status: int, message: str, details: list[dict] | None = None) -> JSONResponse:
    body = {"code": CODES.get(status, "http_error"), "message": message, "details": details or []}
    return JSONResponse({"error": body}, status_code=status)


def _field(location: tuple) -> str:
    # ("body", "tags", 0) -> "tags.0"; ("query", "limit") -> "limit"
    parts = [str(part) for part in location]
    if parts and parts[0] in {"body", "query", "path"}:
        parts = parts[1:]
    return ".".join(parts) or "request"


def register(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def not_found(request: Request, error: NotFoundError):
        return error_response(404, str(error))

    @app.exception_handler(ConflictError)
    async def conflict(request: Request, error: ConflictError):
        return error_response(409, str(error))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError):
        details = [
            {"field": _field(item["loc"]), "message": item["msg"]} for item in error.errors()
        ]
        return error_response(422, "Request is not valid", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        message = error.detail if isinstance(error.detail, str) else "Request failed"
        return error_response(error.status_code, message)
