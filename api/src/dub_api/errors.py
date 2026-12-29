"""One error shape for every failure the API reports: {code, message}."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger("dub_api")

CODES = {404: "not_found", 405: "method_not_allowed"}


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(status, message)
        self.code = code
        self.message = message


def not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"This {what} does not exist.")


def response(status: int, code: str, message: str, headers=None) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status, headers)


def _http(_: Request, error: HTTPException) -> JSONResponse:
    code = getattr(error, "code", None) or CODES.get(error.status_code, "bad_request")
    return response(error.status_code, code, str(error.detail), error.headers)


def _validation(_: Request, error: RequestValidationError) -> JSONResponse:
    parts = []
    for item in error.errors():
        where = ".".join(str(x) for x in item["loc"][1:])
        text = item["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {text}" if where else text)
    return response(422, "invalid_request", "; ".join(parts))


def install(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http)
    app.add_exception_handler(RequestValidationError, _validation)
