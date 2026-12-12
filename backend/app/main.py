"""Creates the app, adds the /api routes, serves the built screens, seeds data on first start."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .core.audit import install_audit
from .core.database import make_engine, migrate
from .core.errors import CrashMiddleware, install_error_handlers
from .core.idempotency import IdempotencyMiddleware
from .core.language import LanguageMiddleware
from .core.settings import APP_VERSION, Settings, get_settings
from .routes import (assistant, bank, books, config, demo, federation, group, health, identity, ledger, livelihoods,
                     loans, lokos, meetings, members, notes, notify, notify_media, people, planner, proposals,
                     registry, reports, sakhi, sign_in, speech, sync, transactions, trust, understand, utterances)
from .routes import help as help_routes
from .routes.access import check_access
from .seed import seed_if_empty

# The Dockerfile copies the built screens to /app/static.
STATIC_DIR = (Path(__file__).resolve().parent.parent / "static").resolve()
log = logging.getLogger("lekhasakhi")


LOCAL_SITES = ("localhost", "127.0.0.1")
# Every routes module behind sign-in and routes.access (health, sign_in and notify_media are not:
# Twilio fetches a voice note's audio with a one-off token in its address).
API_MODULES = (config, group, meetings, understand, transactions, members, speech, demo, utterances, notes,
               assistant, people, proposals, books, ledger, loans, bank, identity, registry, lokos, sync, trust, notify,
               reports, planner, livelihoods, sakhi, federation, help_routes)


def operation_id(module_name: str):
    """`<module>_<function>`: the stable name the app's generated client calls each route by."""
    short = module_name.rsplit(".", 1)[-1]
    return lambda route: f"{short}_{route.name}"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.dev_sign_in and settings.webauthn_rp_id not in LOCAL_SITES:
        raise RuntimeError("DEV_SIGN_IN is for local development only (WEBAUTHN_RP_ID localhost); "
                           "set DEV_SIGN_IN=false for a real site")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=settings.log_level.upper(), format="%(levelname)s %(name)s: %(message)s")
        migrate(settings.database_url)
        engine = make_engine(settings.database_url)
        if settings.seed_on_start and seed_if_empty(engine):
            log.info("Loaded the demo group (database was empty).")
        app.state.engine = engine
        log.info("Providers: %s", settings.providers())  # statuses only, never keys
        if settings.dev_sign_in:
            log.warning("DEV_SIGN_IN is on: requests without a token run as the local development user.")
        else:
            log.info("Sign-in: phones with a device key and a token; office bearers sign with passkeys.")
        # Scheduled jobs (expiring proposals, the scans, the nightly checks) run in the worker,
        # `python -m app.jobs`; reads still expire their own group's proposals.
        yield
        engine.dispose()

    app = FastAPI(title="LekhaSakhi", version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    # Optional outside services; None means "not set" and their routes say so.
    app.state.integrity_checker = None     # Play Integrity (identity.devices.IntegrityChecker)
    app.state.voice_model = None           # speaker model with anti-spoofing (identity.voice.VoiceModel)
    app.state.aadhaar_partner = None       # licensed Aadhaar partner (identity.aadhaar.AadhaarPartner)
    app.state.notify_transport = None      # tests swap Twilio for a fake (httpx transport)
    install_error_handlers(app)
    install_audit(app)
    app.add_middleware(IdempotencyMiddleware)   # outside the audit: a replay writes nothing
    app.add_middleware(LanguageMiddleware)      # her language for every line said (X-Language)
    app.add_middleware(CrashMiddleware)         # a crash answers in the one shape, inside CORS
    # The Android app's page (https://localhost) calls this server from another origin. Added
    # last, so it is outermost and answers a preflight before anything else runs.
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.app_origins), allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Language"], max_age=600)

    # Health stays open (Docker and CI call it); every other route needs the current person, and
    # her role allows it (routes.access: one rule per route, and none means no). Sign-in makes the
    # token, so it cannot need one. /api/v1 is the contract (in the OpenAPI spec, each operation
    # named <module>_<function>); /api is the same routes for the web app until it moves.
    for prefix, documented in (("/api/v1", True), ("/api", False)):
        for module in (health, *API_MODULES, sign_in, notify_media):
            guarded = module not in (health, sign_in, notify_media)
            app.include_router(module.router, prefix=prefix, include_in_schema=documented,
                               dependencies=[Depends(check_access)] if guarded else None,
                               generate_unique_id_function=operation_id(module.__name__))

    # Digital Asset Links (S4): Android trusts the app's passkeys for this site only if the site
    # names the app's package and signing certificates here. Empty when no app is configured.
    @app.get("/.well-known/assetlinks.json", include_in_schema=False)
    def assetlinks() -> JSONResponse:
        if not settings.android_cert_fingerprints:
            return JSONResponse([])
        return JSONResponse([{
            "relation": ["delegate_permission/common.handle_all_urls",
                         "delegate_permission/common.get_login_creds"],
            "target": {"namespace": "android_app", "package_name": settings.android_package,
                       "sha256_cert_fingerprints": list(settings.android_cert_fingerprints)},
        }])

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
