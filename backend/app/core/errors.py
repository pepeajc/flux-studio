"""Normalized API errors: every domain error reaches the client as
`{"error": {"kind": ..., "message": ...}}` so the UI can tell failures apart (plan §8).
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.jobs import ErrorKind


class AppError(Exception):
    def __init__(self, kind: ErrorKind, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status_code = status_code


class NotFoundError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(ErrorKind.NOT_FOUND, message, status_code=404)


class InvalidInputError(AppError):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(ErrorKind.INVALID_INPUT, message, status_code=status_code)


class ConflictError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(ErrorKind.CONFLICT, message, status_code=409)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, error: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content={"error": {"kind": error.kind.value, "message": error.message}},
        )
