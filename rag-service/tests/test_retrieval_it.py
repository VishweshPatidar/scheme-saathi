"""Integration tests for PgRetriever against real Postgres + pgvector (the `conn` fixture from conftest.py).

Made-up schemes and hand-made vectors, so each similarity is known exactly:
the fake provider embeds every question as [1, 0, 0, ...], and a chunk stored as [s, sqrt(1 - s^2), 0, ...]
then has similarity s to it. Example: s = 0.7 gives a chunk that is 0.7 similar to any question.
"""

import math
from contextlib import contextmanager
from datetime import date

from psycopg.types.json import Jsonb

from app.config import EmbeddingSettings, RetrievalSettings
from app.pacing import MinuteBudget
from app.retrieval import PgRetriever

DIM = 768
MODEL = "fake-model"


def vector_with_similarity(s: float) -> str:
    values = [s, math.sqrt(1 - s * s)] + [0.0] * (DIM - 2)
    return "[" + ",".join(repr(v) for v in values) + "]"


class FakeClient:
    def __init__(self):
        self.texts = []

    def embed(self, texts, model, dim, deadline=None):
        self.texts.extend(texts)
        return [[1.0] + [0.0] * (dim - 1) for _ in texts]


class OneConnection:
    """Gives the retriever the test's connection, the way app.db.Database lends a pooled one."""

    def __init__(self, conn):
        self._conn = conn

    @contextmanager
    def connection(self):
        yield self._conn


def add_scheme(conn, scheme_id, similarity, level="central", state_code=None, aliases=(), model=MODEL):
    conn.execute(
        """INSERT INTO scheme (id, name_en, aliases, level, state_code, categories, source_urls, last_verified,
                               raw, file_hash)
           VALUES (%s, %s, %s, %s, %s, '{testing}', %s, '2026-12-01', %s, 'sha256:test')""",
        (scheme_id, f"Name of {scheme_id}", list(aliases), level, state_code,
         [f"https://{scheme_id}.gov.in/"], Jsonb({})))
    conn.execute(
        """INSERT INTO scheme_chunk (scheme_id, section, content, content_hash, embedding, embedding_model)
           VALUES (%s, 'benefits', 'Test text.', 'sha256:chunk', %s::vector, %s)""",
        (scheme_id, vector_with_similarity(similarity), model))


def retriever(conn, client=None, min_score=0.5):
    embedding = EmbeddingSettings(api_key="unused", model=MODEL, dim=DIM)
    return PgRetriever(OneConnection(conn), client or FakeClient(), embedding,
                       RetrievalSettings(min_score=min_score), MinuteBudget(100, 10**6))


def ids(result):
    return [m.scheme_id for m in result.matches]


def test_finds_central_schemes_best_first_with_sources_from_the_data(conn):
    add_scheme(conn, "scheme-a", 0.6)
    add_scheme(conn, "scheme-b", 0.9)

    result = retriever(conn).retrieve("question", [], None, top_k=5)

    assert ids(result) == ["scheme-b", "scheme-a"]
    best = result.matches[0]
    assert round(best.score, 3) == 0.9
    assert best.url == "https://scheme-b.gov.in/" and best.last_verified == date(2026, 12, 1)
    assert set(result.timings_ms) == {"embed", "retrieve"}


def test_about_is_the_first_line_of_the_verified_overview(conn):
    add_scheme(conn, "scheme-a", 0.9)
    add_scheme(conn, "scheme-b", 0.8)  # its raw JSON has no overview
    conn.execute("UPDATE scheme SET raw = %s WHERE id = 'scheme-a'",
                 (Jsonb({"sections": {"overview": "A is accident insurance.\nSecond line."}}),))

    result = retriever(conn).retrieve("question", [], None, top_k=5)

    assert [m.about for m in result.matches] == ["A is accident insurance.", None]


def test_age_limits_come_from_the_verified_target_block(conn):
    add_scheme(conn, "scheme-a", 0.9)
    add_scheme(conn, "scheme-b", 0.8)  # no age limits
    conn.execute("UPDATE scheme SET target = %s WHERE id = 'scheme-a'", (Jsonb({"min_age": 18, "max_age": 40}),))

    result = retriever(conn).retrieve("question", [], None, top_k=5)

    assert [(m.min_age, m.max_age) for m in result.matches] == [(18, 40), (None, None)]


def test_state_scheme_only_for_its_own_state(conn):
    add_scheme(conn, "central-scheme", 0.6)
    add_scheme(conn, "mp-scheme", 0.9, level="state", state_code="MP")

    assert ids(retriever(conn).retrieve("q", [], "MP", 5)) == ["mp-scheme", "central-scheme"]
    assert ids(retriever(conn).retrieve("q", [], "RJ", 5)) == ["central-scheme"]
    assert ids(retriever(conn).retrieve("q", [], None, 5)) == ["central-scheme"]  # no state known


def test_naming_a_scheme_lifts_it_to_first_place(conn):
    add_scheme(conn, "scheme-a", 0.80)
    add_scheme(conn, "scheme-b", 0.70, aliases=["Bee Yojana", "बी योजना"])

    assert ids(retriever(conn).retrieve("बी योजना में कितना पैसा मिलता है?", [], None, 5))[0] == "scheme-b"


def test_below_min_score_returns_nothing(conn):
    add_scheme(conn, "scheme-a", 0.40)

    assert ids(retriever(conn, min_score=0.5).retrieve("recipe for butter chicken", [], None, 5)) == []
    # The per-request override (used by the eval) still shows it:
    assert ids(retriever(conn, min_score=0.5).retrieve("q", [], None, 5, min_score=0)) == ["scheme-a"]


def test_chunks_from_another_embedding_model_are_ignored(conn):
    add_scheme(conn, "scheme-a", 0.9, model="old-model")

    assert ids(retriever(conn).retrieve("q", [], None, 5, min_score=0)) == []


def test_query_uses_the_documented_prefix_and_the_previous_message(conn):
    add_scheme(conn, "scheme-a", 0.9)
    client = FakeClient()

    retriever(conn, client).retrieve("what documents?", [("user", "Tell me about Bee Yojana")], None, 5)

    assert client.texts == ["task: search result | query: Tell me about Bee Yojana\nwhat documents?"]


def test_question_that_names_a_scheme_starts_a_new_topic(conn):
    add_scheme(conn, "scheme-a", 0.9, aliases=("Bee Yojana",))
    add_scheme(conn, "scheme-c", 0.8, aliases=("Sea Yojana",))
    client = FakeClient()

    result = retriever(conn, client).retrieve("What is Sea Yojana?", [("user", "Tell me about Bee Yojana")], None, 5)

    assert client.texts == ["task: search result | query: What is Sea Yojana?"]
    assert result.used_history is False


def test_follow_up_and_first_question_report_whether_history_was_used(conn):
    add_scheme(conn, "scheme-a", 0.9, aliases=("Bee Yojana",))

    assert retriever(conn).retrieve("what documents?", [("user", "Tell me about Bee Yojana")], None, 5).used_history
    assert not retriever(conn).retrieve("Tell me about Bee Yojana", [], None, 5).used_history
