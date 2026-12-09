"""rag-service entry point.

Run with:  uvicorn app.main:create_app --factory
The factory reads the settings at startup, so importing this module (for example in tests) never needs env vars.
"""

import logging
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import EmbeddingSettings, RetrievalSettings, Settings
from app.db import Database
from app.log import setup_logging
from app.models import RetrievedChunk, RetrieveRequest, RetrieveResponse, Source
from app.pacing import BudgetExceeded, MinuteBudget
from app.providers import OpenAICompatClient, ProviderError
from app.retrieval import PgRetriever, Retriever

log = logging.getLogger(__name__)


class Pingable(Protocol):
    """What the app needs from the database layer. Tests pass a fake with the same methods."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def ping(self) -> bool: ...


def create_app(settings: Settings | None = None, db: Pingable | None = None,
               retriever: Retriever | None = None) -> FastAPI:
    settings = settings or Settings.from_env()  # raises ConfigError (service stops) if a setting is missing
    setup_logging(settings.log_level)
    db = db or Database(settings.database_url, settings.db_pool_max)

    client = None
    if retriever is None:
        # Real wiring, like Spring creating beans at startup. A missing EMBEDDING_API_KEY stops the service here.
        embedding = EmbeddingSettings.from_env()
        client = OpenAICompatClient(embedding.base_url, embedding.api_key, embedding.timeout_s,
                                    embedding.max_retries)
        budget = MinuteBudget(embedding.max_texts_per_min, embedding.max_tokens_per_min)
        retriever = PgRetriever(db, client, embedding, RetrievalSettings.from_env(), budget)
        log.info("retrieval configured", extra={"embedding": repr(embedding)})

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once at startup and once at shutdown, like @PostConstruct / @PreDestroy.
        db.open()
        log.info("rag-service started", extra={"settings": repr(settings)})
        yield
        if client is not None:
            client.close()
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

    @app.post("/retrieve", response_model=RetrieveResponse)
    def retrieve(request: RetrieveRequest):
        """Debug and eval endpoint: which schemes and chunks match this question? No answer is generated."""
        try:
            result = retriever.retrieve(
                request.question,
                [(t.role, t.text) for t in request.history],
                request.profile.state_code if request.profile else None,
                request.top_k,
                request.min_score,
            )
        except (ProviderError, BudgetExceeded) as e:
            # Never the question text in logs here: it is user data. The request id links log lines instead.
            log.warning("embedding unavailable", extra={"request_id": str(request.request_id),
                                                        "error": type(e).__name__, "detail": str(e)})
            return JSONResponse({"error": "embedding_unavailable"}, status_code=503)
        except Exception as e:  # database down or similar: report it, don't crash the worker
            log.exception("retrieval failed", extra={"request_id": str(request.request_id)})
            return JSONResponse({"error": "retrieval_failed", "type": type(e).__name__}, status_code=503)

        retrieved = [RetrievedChunk(chunk_id=hit.chunk_id, scheme_id=hit.scheme_id, section=hit.section,
                                    score=round(score, 4), content_hash=hit.content_hash)
                     for match in result.matches for hit, score in match.chunks]
        sources = [Source(ref=i, scheme_id=m.scheme_id, scheme_name=m.scheme_name, url=m.url,
                          last_verified=m.last_verified) for i, m in enumerate(result.matches, start=1)]
        return RetrieveResponse(request_id=request.request_id, retrieved=retrieved, sources=sources,
                                timings_ms=result.timings_ms)

    return app
