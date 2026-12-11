"""The one error shape: a code, a short Roman message, and a sentence to speak if she should hear it.

ApiError moved here from schemas.py and error_response from main.py (it was `_error`).
New code should raise with `fail`, which takes a phrase key so the reason can be said aloud.
"""

from __future__ import annotations

import logging
from typing import NoReturn

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .phrases import DEFAULT_LANGUAGE, Line, say

log = logging.getLogger("lekhasakhi.errors")


class ApiError(Exception):
    """Raised by routes; turned into {"error": {code, message, speak, show}}."""

    def __init__(self, status: int, code: str, message: str, speak: str | None = None,
                 show: str | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.speak, self.show = status, code, message, speak, show


def api_error(code: str, phrase_key: str, status: int = 400, *, lang: str = DEFAULT_LANGUAGE,
              **values: int | Line) -> ApiError:
    """The spoken error `fail` raises, built but not raised. Write `raise api_error(...)` in a guard
    that rules out None, so every reader, static analysis included, sees the branch end."""
    line = say(phrase_key, lang=lang, **values)
    return ApiError(status, code, line.show, speak=line.speak, show=line.show)


def fail(code: str, phrase_key: str, status: int = 400, *, lang: str = DEFAULT_LANGUAGE,
         **values: int | Line) -> NoReturn:
    """Raise a spoken error: the phrase is said aloud (speak) and shown (show, also the message)."""
    raise api_error(code, phrase_key, status, lang=lang, **values)


def error_response(status: int, code: str, message: str, speak: str | None = None,
                   show: str | None = None, **extra) -> JSONResponse:
    body = {"code": code, "message": message, "speak": speak, "show": show or message, **extra}
    return JSONResponse(status_code=status, content={"error": jsonable_encoder(body)})


def install_error_handlers(app: FastAPI) -> None:
    """Every error the API returns, in the one shape."""

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.speak, exc.show)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request", "Some values are missing or not whole rupees.",
                              details=exc.errors())

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(exc.status_code, "not_found" if exc.status_code == 404 else "http_error",
                              str(exc.detail))


class CrashMiddleware:
    """An unexpected exception becomes a 500 in the one error shape, answered inside CORS.

    Starlette's own handler for a crash sits outside every middleware, so its bare 500 has no
    CORS headers and the phone's page reads it as no network ("Server tak nahi pahunch paaye").
    The traceback is logged with the method and path only, never the request's body.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def watch(message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, watch)
        except Exception:
            log.exception("crash on %s %s", scope.get("method"), scope.get("path"))
            if started:
                raise
            line = say("server_error")
            response = error_response(500, "server_error", line.show, line.speak, line.show)
            await response(scope, receive, send)
