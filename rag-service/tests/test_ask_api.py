"""Tests for POST /ask with fake search and a fake model: response shape and error handling."""

from fastapi.testclient import TestClient

from app.answer import Answerer
from app.config import LlmSettings, Settings
from app.main import create_app
from app.pacing import MinuteBudget
from app.prompting import PROMPT_VERSION
from app.providers import ProviderError
from tests.test_answer import ENROLMENT, FakeLlm, FakeRetriever, match

SETTINGS = Settings(database_url="postgresql://unused")


class FakeDb:
    def open(self): ...
    def close(self): ...
    def ping(self): return True


class FailingRetriever:
    def retrieve(self, *args, **kwargs):
        raise ProviderError("HTTP 429: quota", 429)


def post(retriever, llm, body):
    answerer = Answerer(retriever, llm, LlmSettings(api_key="unused"), MinuteBudget(100, 10**6), "fake-embedding")
    with TestClient(create_app(SETTINGS, FakeDb(), retriever, answerer)) as client:
        return client.post("/ask", json=body)


def test_answered_response_matches_the_contract():
    matches = [match("scheme-a", "Scheme A - Benefits\nRs 3,000 per month.", ENROLMENT)]

    response = post(FakeRetriever(matches), FakeLlm("Scheme A gives Rs 3000 per month [1]."),
                    {"question": "How much does Scheme A give?", "lang": "en"})

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "answered" and data["lang"] == "en"
    assert data["answer"] == "Scheme A gives Rs 3000 per month [1]."
    assert data["sources"] == [{"ref": 1, "scheme_id": "scheme-a", "scheme_name": "SCHEME-A",
                                "url": "https://scheme-a.gov.in/", "last_verified": "2026-12-01",
                                "enrolment": {"status": "uncertain", "evidence": "Target already achieved."}}]
    assert data["grounding_warnings"] == []
    assert data["model"]["prompt_version"] == PROMPT_VERSION
    assert data["usage"] == {"prompt_tokens": 500, "completion_tokens": 40}
    assert len(data["retrieved"]) == 1


def test_no_match_has_null_answer_and_no_sources():
    data = post(FakeRetriever([]), FakeLlm(), {"question": "Weather tomorrow?"}).json()

    assert (data["status"], data["answer"], data["sources"]) == ("no_match", None, [])


def test_search_failure_gives_503():
    response = post(FailingRetriever(), FakeLlm(), {"question": "anything"})

    assert response.status_code == 503
    assert response.json() == {"error": "embedding_unavailable"}


def test_ask_without_answerer_is_503():
    with TestClient(create_app(SETTINGS, FakeDb(), retriever=object())) as client:
        assert client.post("/ask", json={"question": "x"}).json() == {"error": "answering_not_configured"}
