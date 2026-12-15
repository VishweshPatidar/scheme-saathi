"""Find the schemes that best match a question ("retrieval").

Steps for one question, e.g. "Which scheme gives farmers 6000 rupees every year?":
  1. Query text: the question, plus the user's previous message for follow-ups ("what documents does *it* need?").
  2. Embed it: one call to the provider gives 768 numbers that capture its meaning.
  3. Postgres (pgvector) scores every stored chunk: 1.0 = same meaning, lower = less related.
     Only schemes valid for the user's state are searched (central schemes always are).
  4. Name boost: if the question names a scheme (an alias such as "PMJJBY" or "Jan Dhan"), +0.15 to its chunks.
  5. Group by scheme, best scheme first, keep the top_k schemes with up to 3 chunks each.
  6. If even the best scheme scores below min_score, return nothing ("no match"): better no answer than a wrong one.

Deliberately NOT filtered: age, gender, occupation. "I'm 72, can I get PMSBY?" must still find PMSBY so the
answer can explain the age limit; hiding it would make the bot say nothing useful.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from app.config import EmbeddingSettings, RetrievalSettings
from app.deadline import Deadline
from app.pacing import MinuteBudget, estimate_tokens
from app.providers import OpenAICompatClient

log = logging.getLogger(__name__)

# A user's question waits at most this long for the per-minute budget, then gets "try again" instead of hanging.
QUERY_MAX_WAIT_S = 5.0

# Characters that separate words, so "PM-Kisan", "pm kisan" and "PM Kisan?" all become "pm kisan".
# Includes the Hindi full stop (danda) "।".
_SEPARATORS = re.compile(r"[\s\-_.,/()?!:;'\"’‘“”।|+&]+")


def normalize(text: str) -> str:
    return _SEPARATORS.sub(" ", text.lower()).strip()


def names_scheme(normalized_query: str, names: list[str]) -> bool:
    """True if any name appears as whole words. " pm kisan " matches, but "ssa" does not match inside "message"."""
    padded = f" {normalized_query} "
    return any(n and f" {n} " in padded for n in (normalize(x) for x in names))


def build_query_text(question: str, history: list[tuple[str, str]]) -> str:
    """The question, preceded by the user's last earlier message, so a follow-up keeps its topic.

    history holds (role, text) pairs, oldest first. Example: ("user", "PM Kisan kya hai?") followed by the
    question "इसके लिए कौन से डाक्यूमेंट्स चाहिए?" gives "PM Kisan kya hai?\n<question>", which mentions the scheme.
    Assistant replies are left out: they are model-written and could pull search towards the wrong scheme.
    """
    previous = [text for role, text in history if role == "user"]
    return f"{previous[-1]}\n{question}" if previous else question


@dataclass(frozen=True)
class ChunkHit:
    """One stored chunk with its similarity to the question, plus the scheme facts needed for sources."""

    chunk_id: int
    scheme_id: str
    section: str
    content: str
    content_hash: str
    similarity: float
    scheme_name: str
    names: tuple[str, ...]  # name_en, name_hi and aliases, for the name boost
    url: str
    last_verified: date
    enrolment: dict | None = None  # the scheme's enrolment block from the verified file, if any
    about: str | None = None  # first line of the scheme's verified overview: what kind of scheme it is
    min_age: int | None = None  # age limits for joining, from the verified file's target block
    max_age: int | None = None


@dataclass
class SchemeMatch:
    scheme_id: str
    scheme_name: str
    url: str
    last_verified: date
    score: float  # the scheme's best chunk score
    chunks: list[tuple[ChunkHit, float]] = field(default_factory=list)  # (chunk, score), best first
    enrolment: dict | None = None
    about: str | None = None
    min_age: int | None = None
    max_age: int | None = None


def rank(hits: list[ChunkHit], normalized_query: str, top_k: int, min_score: float,
         alias_boost: float, chunks_per_scheme: int) -> list[SchemeMatch]:
    """Pure logic, no database: boost named schemes, group by scheme, sort, cut. Easy to unit test."""
    by_scheme: dict[str, SchemeMatch] = {}
    boosted: dict[str, float] = {}
    for hit in hits:
        if hit.scheme_id not in boosted:
            boosted[hit.scheme_id] = alias_boost if names_scheme(normalized_query, list(hit.names)) else 0.0
        score = hit.similarity + boosted[hit.scheme_id]
        match = by_scheme.setdefault(hit.scheme_id, SchemeMatch(
            hit.scheme_id, hit.scheme_name, hit.url, hit.last_verified, score=float("-inf"),
            enrolment=hit.enrolment, about=hit.about, min_age=hit.min_age, max_age=hit.max_age))
        match.chunks.append((hit, score))
        match.score = max(match.score, score)

    ranked = sorted(by_scheme.values(), key=lambda m: m.score, reverse=True)[:top_k]
    if not ranked or ranked[0].score < min_score:
        return []  # "no match": not even the best scheme is close enough
    for match in ranked:
        match.chunks = sorted(match.chunks, key=lambda c: c[1], reverse=True)[:chunks_per_scheme]
    return ranked


def names_any_scheme(question: str, names: list[str]) -> bool:
    """True if the question names one of our schemes, e.g. "What is Ayushman Bharat?"."""
    return names_scheme(normalize(question), names)


@dataclass
class RetrievalResult:
    matches: list[SchemeMatch]
    timings_ms: dict[str, int]
    # False when there was history but the question named a scheme, so the earlier question was left out:
    # after "PM Kisan kya hai?", "What is Ayushman Bharat?" is a new topic, not a follow-up.
    used_history: bool = True


class Retriever(Protocol):
    """What the web app needs. Tests pass a fake with the same method."""

    def retrieve(self, question: str, history: list[tuple[str, str]], state_code: str | None,
                 top_k: int, min_score: float | None = None,
                 deadline: Deadline | None = None) -> RetrievalResult: ...


_SEARCH_SQL = """
    SELECT c.id, c.scheme_id, c.section, c.content, c.content_hash,
           1 - (c.embedding <=> %(q)s::vector) AS similarity,
           s.name_en, s.name_hi, s.aliases, s.source_urls[1], s.last_verified, s.raw -> 'enrolment',
           split_part(s.raw #>> '{sections,overview}', chr(10), 1),
           (s.target ->> 'min_age')::int, (s.target ->> 'max_age')::int
    FROM scheme_chunk c
    JOIN scheme s ON s.id = c.scheme_id
    WHERE c.embedding_model = %(model)s
      AND (s.level = 'central' OR s.state_code = %(state)s)
    ORDER BY c.embedding <=> %(q)s::vector
"""
# Every name a user might type: for deciding whether a question starts a new topic.
_NAMES_SQL = "SELECT name_en, name_hi, aliases FROM scheme"

# "<=>" is pgvector's cosine distance (0 = same direction), so 1 - distance is the similarity.
# No LIMIT: with ~300 chunks scoring all of them takes a few milliseconds. Above ~5k chunks, add an HNSW index
# and a LIMIT (then a named scheme outside the limit could be missed by the boost; revisit then).
# embedding_model must match: vectors from two different models can't be compared.


class PgRetriever:
    def __init__(self, db, client: OpenAICompatClient, embedding: EmbeddingSettings,
                 settings: RetrievalSettings, budget: MinuteBudget):
        self._db = db  # anything with a connection() context manager, e.g. app.db.Database
        self._client = client
        self._embedding = embedding
        self._settings = settings
        self._budget = budget

    def _embed_query(self, text: str, deadline: Deadline | None) -> list[float]:
        prompt = self._embedding.query_template.replace("{text}", text)
        self._budget.acquire(1, estimate_tokens(prompt), max_wait=QUERY_MAX_WAIT_S)
        return self._client.embed([prompt], self._embedding.model, self._embedding.dim, deadline=deadline)[0]

    def retrieve(self, question: str, history: list[tuple[str, str]], state_code: str | None,
                 top_k: int, min_score: float | None = None,
                 deadline: Deadline | None = None) -> RetrievalResult:
        start = time.perf_counter()
        new_topic = bool(history) and names_any_scheme(question, self._scheme_names())
        query = question if new_topic else build_query_text(question, history)
        vector = self._embed_query(query, deadline)
        embedded = time.perf_counter()

        literal = "[" + ",".join(repr(float(x)) for x in vector) + "]"
        with self._db.connection() as conn:
            rows = conn.execute(_SEARCH_SQL, {"q": literal, "model": self._embedding.model,
                                              "state": state_code}).fetchall()
        if not rows:
            log.warning("no chunks to search; run the loader with this EMBEDDING_MODEL",
                        extra={"model": self._embedding.model})
        hits = [ChunkHit(r[0], r[1], r[2], r[3], r[4], float(r[5]), r[6],
                         tuple(n for n in (r[6], r[7], *r[8]) if n), r[9], r[10], r[11], r[12] or None, r[13], r[14])
                for r in rows]
        matches = rank(hits, normalize(query), top_k,
                       self._settings.min_score if min_score is None else min_score,
                       self._settings.alias_boost, self._settings.chunks_per_scheme)
        done = time.perf_counter()
        return RetrievalResult(matches, {"embed": round((embedded - start) * 1000),
                                         "retrieve": round((done - embedded) * 1000)},
                               used_history=bool(history) and not new_topic)

    def _scheme_names(self) -> list[str]:
        # Read on every follow-up: a few dozen short strings, and a reload of the data is seen at once.
        with self._db.connection() as conn:
            rows = conn.execute(_NAMES_SQL).fetchall()
        return [n for name_en, name_hi, aliases in rows for n in (name_en, name_hi, *(aliases or [])) if n]
