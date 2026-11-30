"""Creates the app, adds the /api routes, serves the built screens, seeds data on first start."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .db import database_url, make_engine
from .routes import (assistant, config, demo, group, health, meetings, members, notes, speech, transactions,
                     understand, utterances)
from .schemas import ApiError
from .seed import seed_if_empty
from .settings import APP_VERSION, Settings

# The Dockerfile copies the built screens to /app/static.
STATIC_DIR = (Path(__file__).resolve().parent.parent / "static").resolve()
log = logging.getLogger("bolti")


def _error(status: int, code: str, message: str, speak: str | None = None,
           show: str | None = None, **extra) -> JSONResponse:
    """The one error shape: a code, a short Roman message, and a sentence to speak if she should hear it."""
    body = {"code": code, "message": message, "speak": speak, "show": show or message, **extra}
    return JSONResponse(status_code=status, content={"error": jsonable_encoder(body)})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=settings.log_level.upper(), format="%(levelname)s %(name)s: %(message)s")
        engine = make_engine(database_url(settings.data_dir or None))
        if settings.seed_on_start and seed_if_empty(engine):
            log.info("Loaded the demo group (database was empty).")
        app.state.engine = engine
        log.info("Providers: %s", settings.providers())  # statuses only, never keys
        yield
        engine.dispose()

    app = FastAPI(title="LekhaSakhi", version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.message, exc.speak, exc.show)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, "invalid_request", "Some values are missing or not whole rupees.",
                      details=exc.errors())

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(exc.status_code, "not_found" if exc.status_code == 404 else "http_error",
                      str(exc.detail))

    for module in (health, config, group, meetings, understand, transactions, members, speech, demo,
                   utterances, notes, assistant):
        app.include_router(module.router, prefix="/api")

    # Keep this route LAST: it serves the screens and falls back to index.html.
    @app.get("/{full_path:path}", include_in_schema=False)
    def screens(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or not STATIC_DIR.is_dir():
            raise HTTPException(status_code=404, detail="Not found")
        file = (STATIC_DIR / full_path).resolve()
        if file.is_file() and file.is_relative_to(STATIC_DIR):
            return FileResponse(file)
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
