"""Settings for rag-service, read once from environment variables at startup.

Like a Spring @ConfigurationProperties record: one immutable object, built at startup. A missing required
variable stops the service immediately with a clear message, instead of failing later on the first request.
New settings (LLM, embeddings, retrieval) are added in the slices that first use them.
"""

import os
from dataclasses import dataclass
from typing import Mapping

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(Exception):
    """Raised when the environment is missing a required setting or has an invalid one."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    log_level: str = "INFO"
    db_pool_max: int = 4

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        # Tests pass a plain dict; the real service reads os.environ.
        env = os.environ if env is None else env
        problems = []

        database_url = env.get("DATABASE_URL", "").strip()
        if not database_url:
            problems.append("DATABASE_URL is required, e.g. postgresql://saathi:<password>@localhost:5432/saathi")

        log_level = env.get("LOG_LEVEL", "INFO").strip().upper()
        if log_level not in LOG_LEVELS:
            problems.append(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)} (got '{log_level}')")

        raw_pool = env.get("DB_POOL_MAX", "4").strip()
        db_pool_max = 0
        try:
            db_pool_max = int(raw_pool)
        except ValueError:
            pass
        if not 1 <= db_pool_max <= 20:
            problems.append(f"DB_POOL_MAX must be a whole number from 1 to 20 (got '{raw_pool}')")

        if problems:
            # Report every problem at once, so you fix them in one go.
            raise ConfigError("; ".join(problems))
        return cls(database_url=database_url, log_level=log_level, db_pool_max=db_pool_max)

    def __repr__(self) -> str:
        # Never print the database password, even by accident in a log or traceback.
        return f"Settings(database_url='<hidden>', log_level='{self.log_level}', db_pool_max={self.db_pool_max})"


GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# gemini-embedding-2 has no task_type setting; Google's docs say to put the task in the text instead.
# A document is embedded as "title: ... | text: ...". Another provider may need a different template.
DEFAULT_DOC_TEMPLATE = "title: {title} | text: {text}"
# A question is embedded as "task: search result | query: ..." (also from Google's embeddings docs).
DEFAULT_QUERY_TEMPLATE = "task: search result | query: {text}"


def _number(env: Mapping[str, str], key: str, default: str, kind: type, low: float, high: float,
            problems: list[str]):
    """Read one numeric setting, or add a readable problem and return None."""
    raw = env.get(key, default).strip()
    try:
        value = kind(raw)
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        problems.append(f"{key} must be a number from {low} to {high} (got '{raw}')")
        return None
    return value


@dataclass(frozen=True)
class EmbeddingSettings:
    """How to reach the embedding model. All values come from EMBEDDING_* environment variables."""

    api_key: str
    base_url: str = GEMINI_OPENAI_BASE_URL
    model: str = "gemini-embedding-2"
    dim: int = 768  # must match the vector(768) column in V1__init.sql
    timeout_s: float = 15.0
    max_retries: int = 2
    doc_template: str = DEFAULT_DOC_TEMPLATE
    query_template: str = DEFAULT_QUERY_TEMPLATE
    # Pacing budget per minute. Defaults are 80% of Gemini's free tier for gemini-embedding-2 (seen in AI Studio
    # on 2026-12-09: 100 requests and 30,000 tokens per minute, where every text counts as one request).
    max_texts_per_min: int = 80
    max_tokens_per_min: int = 24000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, require_key: bool = True) -> "EmbeddingSettings":
        # require_key=False is for --dry-run, which never calls the provider.
        env = os.environ if env is None else env
        problems: list[str] = []

        api_key = env.get("EMBEDDING_API_KEY", "").strip()
        if require_key and not api_key:
            problems.append("EMBEDDING_API_KEY is required (put it in .env, never in code)")
        base_url = env.get("EMBEDDING_BASE_URL", GEMINI_OPENAI_BASE_URL).strip()
        if not base_url.startswith("https://"):
            problems.append("EMBEDDING_BASE_URL must start with https://")
        model = env.get("EMBEDDING_MODEL", cls.model).strip()
        if not model:
            problems.append("EMBEDDING_MODEL must not be empty")
        doc_template = env.get("EMBEDDING_DOC_TEMPLATE", DEFAULT_DOC_TEMPLATE)
        if "{text}" not in doc_template:
            problems.append("EMBEDDING_DOC_TEMPLATE must contain {text}")
        query_template = env.get("EMBEDDING_QUERY_TEMPLATE", DEFAULT_QUERY_TEMPLATE)
        if "{text}" not in query_template:
            problems.append("EMBEDDING_QUERY_TEMPLATE must contain {text}")

        dim = _number(env, "EMBEDDING_DIM", "768", int, 1, 4096, problems)
        timeout_s = _number(env, "EMBEDDING_TIMEOUT_S", "15", float, 1, 120, problems)
        max_retries = _number(env, "EMBEDDING_MAX_RETRIES", "2", int, 0, 5, problems)
        max_texts = _number(env, "EMBEDDING_MAX_TEXTS_PER_MIN", "80", int, 1, 100000, problems)
        max_tokens = _number(env, "EMBEDDING_MAX_TOKENS_PER_MIN", "24000", int, 100, 100000000, problems)

        if problems:
            raise ConfigError("; ".join(problems))
        return cls(api_key=api_key, base_url=base_url, model=model, dim=dim, timeout_s=timeout_s,
                   max_retries=max_retries, doc_template=doc_template, query_template=query_template,
                   max_texts_per_min=max_texts,
                   max_tokens_per_min=max_tokens)

    def __repr__(self) -> str:
        # Never print the API key.
        return (f"EmbeddingSettings(api_key='<hidden>', base_url='{self.base_url}', model='{self.model}', "
                f"dim={self.dim}, timeout_s={self.timeout_s}, max_retries={self.max_retries})")


@dataclass(frozen=True)
class RetrievalSettings:
    """Search tuning, from RETRIEVAL_* environment variables. min_score is tuned with eval/hit_rate.py."""

    min_score: float = 0.69  # tuned 2026-12-09: off-topic questions scored <= 0.663, right answers >= 0.726
    alias_boost: float = 0.15
    chunks_per_scheme: int = 3

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "RetrievalSettings":
        env = os.environ if env is None else env
        problems: list[str] = []
        min_score = _number(env, "RETRIEVAL_MIN_SCORE", str(cls.min_score), float, 0, 2, problems)
        alias_boost = _number(env, "RETRIEVAL_ALIAS_BOOST", str(cls.alias_boost), float, 0, 1, problems)
        chunks = _number(env, "RETRIEVAL_CHUNKS_PER_SCHEME", str(cls.chunks_per_scheme), int, 1, 10, problems)
        if problems:
            raise ConfigError("; ".join(problems))
        return cls(min_score=min_score, alias_boost=alias_boost, chunks_per_scheme=chunks)


@dataclass(frozen=True)
class LlmSettings:
    """The chat model that writes answers. All values come from LLM_* environment variables."""

    api_key: str
    base_url: str = GEMINI_OPENAI_BASE_URL
    # Free tier seen 2026-12-09: 15 requests/min, 500/day (Gemini 4 Hydrogen and 3.x Flash only allow 20/day).
    model: str = "gemini-3.5-flash-lite"
    # A user is waiting: one retry only. Half the eval answers took about 2 s and 95% under 8 s.
    timeout_s: float = 15.0
    max_retries: int = 1
    temperature: float = 0.0  # 0 = least random: the same question gets (nearly) the same answer each time
    max_output_tokens: int = 700
    reasoning_effort: str | None = None  # "minimal", "low"... unset = the model's default
    max_requests_per_min: int = 12  # 80% of 15
    max_tokens_per_min: int = 200000  # 80% of 250K
    # Seconds for one whole /ask: search, waits, retries and answer. Keep it a few seconds below the backend's
    # RAG_TIMEOUT_MS, so the backend never gives up first.
    ask_deadline_s: float = 30.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "LlmSettings":
        env = os.environ if env is None else env
        problems: list[str] = []
        # One Google key works for both models, so LLM_API_KEY falls back to EMBEDDING_API_KEY.
        api_key = env.get("LLM_API_KEY", "").strip() or env.get("EMBEDDING_API_KEY", "").strip()
        if not api_key:
            problems.append("LLM_API_KEY (or EMBEDDING_API_KEY) is required")
        base_url = env.get("LLM_BASE_URL", GEMINI_OPENAI_BASE_URL).strip()
        if not base_url.startswith("https://"):
            problems.append("LLM_BASE_URL must start with https://")
        model = env.get("LLM_MODEL", cls.model).strip()
        if not model:
            problems.append("LLM_MODEL must not be empty")
        effort = env.get("LLM_REASONING_EFFORT", "").strip().lower() or None
        if effort not in (None, "minimal", "low", "medium", "high"):
            problems.append("LLM_REASONING_EFFORT must be minimal, low, medium or high (or unset)")
        timeout_s = _number(env, "LLM_TIMEOUT_S", "15", float, 1, 120, problems)
        max_retries = _number(env, "LLM_MAX_RETRIES", "1", int, 0, 5, problems)
        temperature = _number(env, "LLM_TEMPERATURE", "0", float, 0, 2, problems)
        max_output = _number(env, "LLM_MAX_OUTPUT_TOKENS", "700", int, 50, 8000, problems)
        rpm = _number(env, "LLM_MAX_REQUESTS_PER_MIN", "12", int, 1, 100000, problems)
        tpm = _number(env, "LLM_MAX_TOKENS_PER_MIN", "200000", int, 1000, 100000000, problems)
        ask_deadline = _number(env, "ASK_DEADLINE_S", "30", float, 5, 120, problems)
        if problems:
            raise ConfigError("; ".join(problems))
        return cls(api_key=api_key, base_url=base_url, model=model, timeout_s=timeout_s, max_retries=max_retries,
                   temperature=temperature, max_output_tokens=max_output, reasoning_effort=effort,
                   max_requests_per_min=rpm, max_tokens_per_min=tpm, ask_deadline_s=ask_deadline)

    def __repr__(self) -> str:
        return (f"LlmSettings(api_key='<hidden>', base_url='{self.base_url}', model='{self.model}', "
                f"timeout_s={self.timeout_s}, max_retries={self.max_retries}, ask_deadline_s={self.ask_deadline_s}, "
                f"reasoning_effort={self.reasoning_effort!r})")
