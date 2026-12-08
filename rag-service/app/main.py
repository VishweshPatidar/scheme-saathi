"""rag-service entry point.

Run with:  uvicorn app.main:create_app --factory
The factory reads the settings at startup, so importing this module (for example in tests) never needs env vars.
"""

import logging
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import Settings
from app.db import Database
from app.log import setup_logging

log = logging.getLogger(__name__)


class Pingable(Protocol):
    """What the app needs from the database layer. Tests pass a fake with the same methods."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def ping(self) -> bool: ...


def create_app(settings: Settings | None = None, db: Pingable | None = None) -> FastAPI:
    settings = settings or Settings.from_env()  # raises ConfigError (service stops) if a setting is missing
    setup_logging(settings.log_level)
    db = db or Database(settings.database_url, settings.db_pool_max)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once at startup and once at shutdown, like @PostConstruct / @PreDestroy.
        db.open()
        log.info("rag-service started", extra={"settings": repr(settings)})
        yield
        db.close()
        log.info("rag-service stopped")

    app = FastAPI(title="Scheme Saathi rag-service", lifespan=lifespan)

    # A plain "def" (not "async def"): FastAPI runs it in a worker thread, so the blocking DB call is fine here.
    @app.get("/health")
    def health() -> JSONResponse:
        if db.ping():
            return JSONResponse({"status": "ok", "db": "ok"})
        # 503 lets Docker and the backend see "not ready" from the status code alone.
        return JSONResponse({"status": "degraded", "db": "error"}, status_code=503)

    return app
