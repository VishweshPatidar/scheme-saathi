"""Request and response shapes for /retrieve (and /ask in Phase 4).

pydantic checks every incoming request against these classes, like Bean Validation (@Valid) on a Spring
controller: a bad request gets a 422 error listing each wrong field, before our code runs.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MAX_QUESTION_CHARS = 500
MAX_HISTORY_MESSAGES = 6  # 3 turns: one user message + one assistant reply each

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class StrictModel(BaseModel):
    # Unknown fields are an error, so a typo like "questoin" is caught instead of silently ignored.
    model_config = ConfigDict(extra="forbid")


class Profile(StrictModel):
    """Coarse bands only, every field optional. Only state_code affects search for now."""

    state_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    age_band: Short | None = None
    gender: Literal["female", "male", "transgender"] | None = None
    occupation: Short | None = None
    income_band: Short | None = None


class Turn(StrictModel):
    role: Literal["user", "assistant"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class AskRequest(StrictModel):
    request_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)]
    lang: Literal["hi", "en"] | None = None
    profile: Profile | None = None
    history: Annotated[list[Turn], Field(max_length=MAX_HISTORY_MESSAGES)] = []
    top_k: Annotated[int, Field(ge=1, le=10)] = 5


class RetrieveRequest(AskRequest):
    # Debug only: override RETRIEVAL_MIN_SCORE for this request. The eval sends 0 to see every score,
    # then works out the best threshold itself, so one eval run is enough to tune it.
    min_score: Annotated[float, Field(ge=0, le=2)] | None = None


class RetrievedChunk(StrictModel):
    chunk_id: int
    scheme_id: str
    section: str
    score: float  # similarity (1.0 = same meaning), plus the name boost if the question names the scheme
    content_hash: str


class EnrolmentNote(StrictModel):
    """Copied from the verified file: the backend shows a fixed notice when this is present."""

    status: Literal["closed", "uncertain"]
    evidence: str


class Source(StrictModel):
    ref: int  # 1 = best scheme; the answer cites [1], [2]...
    scheme_id: str
    scheme_name: str
    url: str  # always from the verified data, never written by a model
    last_verified: date
    enrolment: EnrolmentNote | None = None


class AskResponse(StrictModel):
    request_id: uuid.UUID
    status: Literal["answered", "no_match", "degraded"]
    lang: Literal["hi", "en"]
    answer: str | None  # None for no_match and degraded
    sources: list[Source]
    retrieved: list[RetrievedChunk]
    grounding_warnings: list[str]
    model: dict[str, str]  # {"llm": ..., "embedding": ..., "prompt_version": ...}
    usage: dict[str, int]
    timings_ms: dict[str, int]


class RetrieveResponse(StrictModel):
    request_id: uuid.UUID
    retrieved: list[RetrievedChunk]
    sources: list[Source]
    timings_ms: dict[str, int]
