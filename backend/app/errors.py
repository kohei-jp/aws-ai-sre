"""API のエラー形式。仕様は docs/04-api.md の「エラー」。"""

import logging
from collections.abc import Awaitable, Callable
from enum import StrEnum

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    INCIDENT_NOT_FOUND = "incident_not_found"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    INVALID_REQUEST = "invalid_request"
    INTERNAL_ERROR = "internal_error"


class ErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ErrorDetail


class ApiError(Exception):
    def __init__(self, status_code: int, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def install_error_handlers(app: FastAPI) -> None:
    """すべてのエラーを ErrorResponse の形にそろえる。

    CORSMiddleware より先に呼ぶ。後から足したミドルウェアほど外側で動くためである。
    """

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return _error_response(error.status_code, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def handle_invalid_request(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        names = ", ".join(str(item["loc"][-1]) for item in error.errors())
        return _error_response(422, ErrorCode.INVALID_REQUEST, f"Invalid parameter: {names}")

    # ルートは ApiError だけを使う。404 と 405 は、パスやメソッドの不一致で Starlette が送出する。
    @app.exception_handler(404)
    async def handle_not_found(request: Request, error: HTTPException) -> JSONResponse:
        return _error_response(404, ErrorCode.NOT_FOUND, "Path not found.")

    @app.exception_handler(405)
    async def handle_method_not_allowed(request: Request, error: HTTPException) -> JSONResponse:
        response = _error_response(405, ErrorCode.METHOD_NOT_ALLOWED, "Method not allowed.")
        response.headers.update(error.headers or {})
        return response

    # exception_handler(Exception) は CORSMiddleware の外側で動き、CORS ヘッダーが付かない。
    @app.middleware("http")
    async def handle_unexpected_error(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            return await call_next(request)
        except Exception:
            logger.exception("Unexpected error")
            return _error_response(500, ErrorCode.INTERNAL_ERROR, "Internal server error.")


def _error_response(status_code: int, code: ErrorCode, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(body.model_dump(mode="json"), status_code=status_code)
