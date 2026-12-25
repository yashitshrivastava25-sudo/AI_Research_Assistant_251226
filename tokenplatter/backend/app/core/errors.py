import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Standardized error payload with no stack traces."""

    code: str
    message: str
    retryable: bool
    requestId: str


class AppError(Exception):
    """Application-level structured error."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        retryable: bool = False,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers returning ErrorResponse."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        payload = ErrorResponse(
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            requestId=request_id,
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        payload = ErrorResponse(
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            retryable=exc.status_code >= 500,
            requestId=request_id,
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        payload = ErrorResponse(
            code="INTERNAL_ERROR",
            message="An unexpected error occurred.",
            retryable=True,
            requestId=request_id,
        )
        return JSONResponse(status_code=500, content=payload.model_dump())
