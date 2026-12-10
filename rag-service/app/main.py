"""rag-service entry point.

Run with:  uvicorn app.main:create_app --factory
The factory reads the settings at startup, so importing this module (for example in tests) never needs env vars.
"""

import logging
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.answer import Answerer
from app.config import EmbeddingSettings, LlmSettings, RetrievalSettings, Settings
from app.db import Database
from app.log import setup_logging
from app.models import (AskRequest, AskResponse, EnrolmentNote, RetrievedChunk, RetrieveRequest,
                        RetrieveResponse, Source)
from app.pacing import BudgetExceeded, MinuteBudget
from app.providers import OpenAICompatClient, ProviderError
from app.retrieval import PgRetriever, Retriever, SchemeMatch

log = logging.getLogger(__name__)


class Pingable(Protocol):
    """What the app needs from the database layer. Tests pass a fake with the same methods."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def ping(self) -> bool: ...


def _source(ref: int, match: SchemeMatch) -> Source:
    enrolment = match.enrolment
    note = EnrolmentNote(status=enrolment["status"], evidence=enrolment["evidence"]) if enrolment else None
    return Source(ref=ref, scheme_id=match.scheme_id, scheme_name=match.scheme_name, url=match.url,
                  last_verified=match.last_verified, enrolment=note)


def _retrieved(matches: list[SchemeMatch]) -> list[RetrievedChunk]:
    return [RetrievedChunk(chunk_id=hit.chunk_id, scheme_id=hit.scheme_id, section=hit.section,
                           score=round(score, 4), content_hash=hit.content_hash)
            for match in matches for hit, score in match.chunks]


def create_app(settings: Settings | None = None, db: Pingable | None = None,
               retriever: Retriever | None = None, answerer: Answerer | None = None) -> FastAPI:
    settings = settings or Settings.from_env()  # raises ConfigError (service stops) if a setting is missing
    setup_logging(settings.log_level)
    db = db or Database(settings.database_url, settings.db_pool_max)

    clients: list[OpenAICompatClient] = []
    if retriever is None:
        # Real wiring, like Spring creating beans at startup. A missing API key stops the service here.
        embedding = EmbeddingSettings.from_env()
        llm = LlmSettings.from_env()
        embed_client = OpenAICompatClient(embedding.base_url, embedding.api_key, embedding.timeout_s,
                                          embedding.max_retries)
        llm_client = OpenAICompatClient(llm.base_url, llm.api_key, llm.timeout_s, llm.max_retries)
        clients = [embed_client, llm_client]
        retriever = PgRetriever(db, embed_client, embedding, RetrievalSettings.from_env(),
                                MinuteBudget(embedding.max_texts_per_min, embedding.max_tokens_per_min))
        answerer = Answerer(retriever, llm_client, llm,
                            MinuteBudget(llm.max_requests_per_min, llm.max_tokens_per_min), embedding.model)
        log.info("models configured", extra={"embedding": repr(embedding), "llm": repr(llm)})

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once at startup and once at shutdown, like @PostConstruct / @PreDestroy.
        db.open()
        log.info("rag-service started", extra={"settings": repr(settings)})
        yield
        for client in clients:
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

        return RetrieveResponse(request_id=request.request_id, retrieved=_retrieved(result.matches),
                                sources=[_source(i, m) for i, m in enumerate(result.matches, start=1)],
                                timings_ms=result.timings_ms)

    @app.post("/ask", response_model=AskResponse)
    def ask(request: AskRequest):
        """Answer a question from the verified data, with sources. See app/answer.py for the steps."""
        if answerer is None:
            return JSONResponse({"error": "answering_not_configured"}, status_code=503)
        try:
            result = answerer.ask(request)
        except (ProviderError, BudgetExceeded) as e:
            # Search itself failed, so there are no sources to offer either.
            log.warning("embedding unavailable", extra={"request_id": str(request.request_id),
                                                        "error": type(e).__name__, "detail": str(e)})
            return JSONResponse({"error": "embedding_unavailable"}, status_code=503)
        except Exception as e:
            log.exception("ask failed", extra={"request_id": str(request.request_id)})
            return JSONResponse({"error": "ask_failed", "type": type(e).__name__}, status_code=503)

        # One log line per question, without the question text (user data): ids, status and warnings only.
        log.info("ask", extra={"request_id": str(request.request_id), "status": result.status,
                               "lang": result.lang, "warnings": result.warnings, "timings_ms": result.timings_ms})
        return AskResponse(request_id=request.request_id, status=result.status, lang=result.lang,
                           answer=result.answer, sources=[_source(ref, m) for ref, m in result.sources],
                           retrieved=_retrieved(result.matches), grounding_warnings=result.warnings,
                           model=result.model, usage=result.usage, timings_ms=result.timings_ms)

    return app
