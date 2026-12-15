"""Tests for POST /retrieve with a fake retriever: request checks, response shape and error handling."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.pacing import BudgetExceeded
from app.providers import ProviderError
from app.retrieval import ChunkHit, RetrievalResult, SchemeMatch

SETTINGS = Settings(database_url="postgresql://unused")


class FakeDb:
    def open(self): ...
    def close(self): ...
    def ping(self): return True


class FakeRetriever:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls = []

    def retrieve(self, question, history, state_code, top_k, min_score=None, deadline=None):
        self.calls.append((question, history, state_code, top_k, min_score))
        if self.error:
            raise self.error
        chunk = ChunkHit(12, "test-scheme", "benefits", "text", "sha256:abc", 0.8, "Test Scheme", ("Test",),
                         "https://example.gov.in/test", date(2026, 12, 1))
        match = SchemeMatch("test-scheme", "Test Scheme", "https://example.gov.in/test", date(2026, 12, 1), 0.8,
                            [(chunk, 0.8)])
        return RetrievalResult([match], {"embed": 120, "retrieve": 5})


def post(retriever, body):
    with TestClient(create_app(SETTINGS, FakeDb(), retriever)) as client:
        return client.post("/retrieve", json=body)


def test_returns_chunks_and_sources_from_the_data():
    retriever = FakeRetriever()
    body = {"question": "Test question?", "profile": {"state_code": "MP"},
            "history": [{"role": "user", "text": "Earlier"}], "top_k": 3, "min_score": 0}

    response = post(retriever, body)

    assert response.status_code == 200
    data = response.json()
    assert data["retrieved"] == [{"chunk_id": 12, "scheme_id": "test-scheme", "section": "benefits",
                                  "score": 0.8, "content_hash": "sha256:abc"}]
    assert data["sources"] == [{"ref": 1, "scheme_id": "test-scheme", "scheme_name": "Test Scheme",
                                "url": "https://example.gov.in/test", "last_verified": "2026-12-01",
                                "enrolment": None}]
    assert data["timings_ms"] == {"embed": 120, "retrieve": 5}
    assert data["request_id"]  # generated when the caller sends none
    assert retriever.calls == [("Test question?", [("user", "Earlier")], "MP", 3, 0)]


@pytest.mark.parametrize("body", [
    {"question": "   "},                       # blank
    {"question": "x" * 501},                   # too long
    {"question": "ok", "top_k": 50},           # top_k above 10
    {"question": "ok", "questoin": "typo"},    # unknown field
    {"question": "ok", "profile": {"state_code": "Madhya Pradesh"}},  # not a 2-letter code
])
def test_bad_requests_get_422(body):
    assert post(FakeRetriever(), body).status_code == 422


@pytest.mark.parametrize("error", [ProviderError("HTTP 429: quota", 429), BudgetExceeded("busy")])
def test_provider_trouble_gives_503_embedding_unavailable(error):
    response = post(FakeRetriever(error), {"question": "ok"})

    assert response.status_code == 503
    assert response.json() == {"error": "embedding_unavailable"}


def test_other_failures_give_503_without_crashing():
    response = post(FakeRetriever(RuntimeError("db down")), {"question": "ok"})

    assert response.status_code == 503
    assert response.json()["error"] == "retrieval_failed"
