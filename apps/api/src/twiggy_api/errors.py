"""Actionable API errors: every error says what went wrong *and* how to recover.

Body shape (also used for MCP tool errors):
    {"error": {"code": "CART_EXPIRED", "message": "...", "hint": "...", "details": {...}}}
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details or {}
        self.headers = headers

    def body(self) -> dict[str, Any]:
        err: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.hint:
            err["hint"] = self.hint
        if self.details:
            err["details"] = self.details
        return {"error": err}


def install_error_handlers(app: FastAPI) -> None:
    async def _handle(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ApiError)
        return JSONResponse(exc.body(), status_code=exc.status, headers=exc.headers)

    app.add_exception_handler(ApiError, _handle)


def unauthorized(message: str = "Missing or invalid credentials.") -> ApiError:
    return ApiError(
        401,
        "UNAUTHORIZED",
        message,
        hint="Send `Authorization: Bearer <token>`. Get one from POST /api/auth/login "
        "or POST /api/eval/token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
