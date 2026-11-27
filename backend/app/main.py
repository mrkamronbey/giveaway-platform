from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routers import admin_misc, analytics, auth, channels, contests, participants, referrals, winners
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import setup_logging
from app.core.ratelimit import RateLimitMiddleware, SecurityHeadersMiddleware
from app.services.settings_service import bootstrap
from app.services.telegram_api import TelegramClient

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings = get_settings()
    Path(settings.MEDIA_DIR).mkdir(parents=True, exist_ok=True)
    async with SessionLocal() as session:
        await bootstrap(session)
    app.state.telegram = TelegramClient(rate=25)
    log.info("API started (%s)", settings.ENVIRONMENT)
    yield
    await app.state.telegram.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Telegram Giveaway Platform API",
        version="1.0.0",
        description="Konkurs, referal, ishtirokchilar va g'olib aniqlash API",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
        )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    for r in (auth, contests, channels, participants, referrals, winners, analytics, admin_misc):
        app.include_router(r.router)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        errors = [
            {"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": str(e.get("msg", "")).removeprefix("Value error, ")}
            for e in exc.errors()
        ]
        detail = "; ".join(f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors)
        return JSONResponse({"detail": detail or "Noto'g'ri ma'lumot", "errors": errors}, status_code=422)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error: %s", exc)
        return JSONResponse({"detail": "Ichki server xatosi"}, status_code=500)

    media = Path(settings.MEDIA_DIR)
    media.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=str(media)), name="media")  # nginx serves this in production
    return app


app = create_app()
