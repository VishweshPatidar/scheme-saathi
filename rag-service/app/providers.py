"""Client for any OpenAI-compatible AI API (default: Google Gemini's compatibility endpoint).

Two calls:
  embed(texts)    -> one list of numbers (an "embedding") per text, used to search by meaning
  chat(messages)  -> the model's reply text (used from Phase 4)

Plain httpx, no vendor SDK, so switching provider means changing env vars, not code.
Java comparison: a small service class around Spring's RestClient, with a hand-written retry loop.

Retry rules:
  429 (too many requests) and 5xx (server trouble), timeouts and network errors -> wait, then try again
  any other 4xx (bad key, bad request)                                         -> stop at once, retrying won't help
  a Deadline was passed (a user is waiting) and a full try no longer fits      -> stop, don't start another try
"""

import logging
import math
import random
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from app.deadline import Deadline

log = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 50
BACKOFF_BASE_S = 1.0
BACKOFF_MAX_S = 20.0
# Never wait longer than this, even if the server's Retry-After asks for more.
RETRY_AFTER_MAX_S = 30.0
# With less time left than this, a call has no real chance: don't spend quota on it.
MIN_TRY_S = 1.0


@dataclass(frozen=True)
class ChatReply:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class ProviderError(Exception):
    """The provider call failed for good (after any retries). The message never contains the API key or URL."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _is_retryable(status: int) -> bool:
    return status == 429 or status >= 500


def _short_error(response: httpx.Response) -> str:
    """The provider's own error message, trimmed. Never the request URL (it can carry secrets)."""
    try:
        body = response.json()
        error = body[0] if isinstance(body, list) else body  # Gemini sometimes wraps the error in a list
        message = str(error.get("error", {}).get("message", "")) if isinstance(error, dict) else ""
    except ValueError:
        message = ""
    return message[:200] or response.reason_phrase


class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str, timeout_s: float, max_retries: int,
                 transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        # transport: tests pass httpx.MockTransport, a fake server that never touches the internet.
        # sleep: tests pass a fake that records waits instead of really waiting.
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            # The key goes in a header, never in the URL, so it can't leak into access logs.
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
            transport=transport,
        )
        self._timeout_s = timeout_s
        self._max_retries = max_retries
        self._sleep = sleep

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "OpenAICompatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _post(self, path: str, payload: dict, deadline: Deadline | None = None) -> dict:
        """POST with retries. Returns the parsed JSON body or raises ProviderError.

        deadline: the time left for the whole question. It shortens the timeout of a try, and stops retries that
        would not fit. None (the loader) means: no hurry, use every retry.
        """
        timeout = self._timeout_s
        if deadline is not None:
            # httpx counts this per step (connecting, then each wait for data), so a try can run slightly over;
            # the backend waits a few seconds longer than the deadline for that reason.
            timeout = min(timeout, deadline.remaining())
            if timeout < MIN_TRY_S:
                raise ProviderError(f"{path} not called: no time left for this question")
        attempts = 1 + self._max_retries
        for attempt in range(1, attempts + 1):
            wait = None
            try:
                response = self._http.post(path, json=payload, timeout=timeout)
            except httpx.TransportError as e:  # timeouts, refused connections, DNS failures
                problem, status = f"network error {type(e).__name__}", None
            else:
                if response.status_code < 400:
                    return response.json()
                status = response.status_code
                problem = f"HTTP {status}: {_short_error(response)}"
                if not _is_retryable(status):
                    raise ProviderError(f"{path} failed: {problem}", status)
                wait = _retry_after_seconds(response)

            log.warning("provider call failed", extra={"path": path, "attempt": attempt, "problem": problem})
            if attempt == attempts:
                raise ProviderError(f"{path} failed after {attempts} attempt(s): {problem}", status)
            if wait is None:
                # Exponential backoff with "full jitter": 0-1 s, then 0-2 s, 0-4 s ...
                # The randomness stops many clients from retrying at the same moment.
                wait = random.uniform(0, min(BACKOFF_MAX_S, BACKOFF_BASE_S * 2 ** (attempt - 1)))
            if deadline is not None and wait + self._timeout_s > deadline.remaining():
                raise ProviderError(f"{path} failed, no time left for another try: {problem}", status)
            self._sleep(wait)
        raise AssertionError("unreachable")

    def embed(self, texts: list[str], model: str, dim: int,
              deadline: Deadline | None = None) -> list[list[float]]:
        """One vector of exactly `dim` numbers per text, in the same order as `texts`."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start:start + EMBED_BATCH_SIZE]
            body = self._post("embeddings", {"model": model, "input": batch, "dimensions": dim}, deadline)
            items = sorted(body.get("data", []), key=lambda item: item.get("index", 0))
            if len(items) != len(batch):
                raise ProviderError(f"embeddings: sent {len(batch)} texts but got {len(items)} vectors back")
            vectors.extend(_fit_dimension(item["embedding"], dim) for item in items)
        return vectors

    def chat(self, messages: list[dict], model: str, temperature: float = 0.2,
             max_tokens: int | None = None, reasoning_effort: str | None = None,
             deadline: Deadline | None = None) -> ChatReply:
        """The model's reply text plus token usage (for query_log and quota tracking)."""
        payload: dict = {"model": model, "messages": messages, "temperature": temperature}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if reasoning_effort:
            # How much the model "thinks" before answering. Gemini 3/4 can't switch it off; unset = model default.
            payload["reasoning_effort"] = reasoning_effort
        body = self._post("chat/completions", payload, deadline)
        try:
            text = body["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError("chat/completions: reply has no message content") from None
        usage = body.get("usage") or {}
        return ChatReply(text, int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))


def _retry_after_seconds(response: httpx.Response) -> float | None:
    """Honour a numeric Retry-After header (seconds), capped. None if absent or not a number."""
    raw = response.headers.get("Retry-After", "")
    try:
        return min(max(float(raw), 0.0), RETRY_AFTER_MAX_S)
    except ValueError:
        return None


_warned_truncation = False


def _fit_dimension(vector: list[float], dim: int) -> list[float]:
    """Make sure the vector has exactly `dim` numbers, to fit the vector(dim) database column.

    If the provider ignored our "dimensions" request and sent a longer vector, keep the first `dim` numbers and
    rescale them to length 1. gemini-embedding-2 is trained so that its first numbers carry the most meaning
    (Google recommends 768 as a size), so this is the documented way to shorten it. A shorter vector is an error.
    """
    global _warned_truncation
    if len(vector) == dim:
        return vector
    if len(vector) < dim:
        raise ProviderError(f"embeddings: expected {dim} numbers per vector but got {len(vector)}")
    if not _warned_truncation:
        log.warning("provider ignored 'dimensions'; shortening vectors",
                    extra={"got": len(vector), "kept": dim})
        _warned_truncation = True
    head = vector[:dim]
    length = math.sqrt(sum(x * x for x in head))
    if length == 0:
        raise ProviderError("embeddings: got an all-zero vector")
    return [x / length for x in head]
