"""Answer one question from the verified data: search, ask the model, check its answer.

    question  (from here on, one time limit for all steps: app/deadline.py)
      -> search (app/retrieval.py)          no match?  -> status "no_match", the model is NOT called
      -> ask the model with numbered texts  model fails? -> status "degraded": no answer, but sources
      -> checks (app/grounding.py)          fix links/citations, warn on unknown numbers or wrong language
      -> sources = the schemes the answer cites, with URL and date from the data

Java comparison: a @Service with one public method, ask(), that the controller calls.
"""

import logging
import time
from dataclasses import dataclass, field

from app.config import LlmSettings
from app.deadline import Deadline
from app.grounding import fix_citations, language_mismatch, strip_urls, unknown_numbers
from app.language import detect_lang
from app.models import AskRequest
from app.pacing import BudgetExceeded, MinuteBudget, estimate_tokens
from app.prompting import NOT_IN_DATA, PROMPT_VERSION, build_messages
from app.providers import ProviderError
from app.retrieval import Retriever, SchemeMatch

log = logging.getLogger(__name__)

LLM_MAX_WAIT_S = 5.0  # wait at most this long for the per-minute budget, then answer "degraded"


@dataclass
class AskResult:
    status: str  # "answered" | "no_match" | "degraded"
    lang: str
    answer: str | None
    sources: list[tuple[int, SchemeMatch]]  # (ref, scheme)
    matches: list[SchemeMatch]  # everything search returned, for "retrieved"
    warnings: list[str] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    timings_ms: dict[str, int] = field(default_factory=dict)
    model: dict[str, str] = field(default_factory=dict)


class Answerer:
    def __init__(self, retriever: Retriever, llm, settings: LlmSettings, budget: MinuteBudget,
                 embedding_model: str):
        self._retriever = retriever
        self._llm = llm  # anything with chat(...), e.g. app.providers.OpenAICompatClient
        self._settings = settings
        self._budget = budget
        self._model_info = {"llm": settings.model, "embedding": embedding_model, "prompt_version": PROMPT_VERSION}

    def ask(self, request: AskRequest) -> AskResult:
        """May raise ProviderError/BudgetExceeded from search: then nothing can be answered (the API sends 503)."""
        start = time.perf_counter()
        deadline = Deadline(self._settings.ask_deadline_s)
        lang = request.lang or detect_lang(request.question)
        history = [(t.role, t.text) for t in request.history]
        state = request.profile.state_code if request.profile else None

        found = self._retriever.retrieve(request.question, history, state, request.top_k, deadline=deadline)
        result = AskResult("no_match", lang, None, [], found.matches, timings_ms=dict(found.timings_ms),
                           model=dict(self._model_info))
        if not found.matches:
            return self._finish(result, start)  # nothing close enough: no model call, nothing to invent

        messages, context = build_messages(request.question, lang, found.matches, history, request.profile,
                                           follow_up=found.used_history)
        all_refs = list(enumerate(found.matches, start=1))
        generate_start = time.perf_counter()
        try:
            self._budget.acquire(1, sum(estimate_tokens(m["content"]) for m in messages) + self._settings.max_output_tokens,
                                 max_wait=min(LLM_MAX_WAIT_S, max(0.0, deadline.remaining())))
            reply = self._llm.chat(messages, self._settings.model, temperature=self._settings.temperature,
                                   max_tokens=self._settings.max_output_tokens,
                                   reasoning_effort=self._settings.reasoning_effort, deadline=deadline)
        except (ProviderError, BudgetExceeded) as e:
            log.warning("answer model unavailable", extra={"request_id": str(request.request_id),
                                                           "error": type(e).__name__, "detail": str(e)})
            result.status, result.sources = "degraded", all_refs  # the official links still help
            result.timings_ms["generate"] = round((time.perf_counter() - generate_start) * 1000)
            return self._finish(result, start)
        result.timings_ms["generate"] = round((time.perf_counter() - generate_start) * 1000)
        result.usage = {"prompt_tokens": reply.prompt_tokens, "completion_tokens": reply.completion_tokens}

        text = reply.text.strip()
        if not text or text.strip(" .") == NOT_IN_DATA:
            return self._finish(result, start)  # the model says the texts don't answer it: "no_match"

        result.status = "answered"
        result.answer, result.sources, result.warnings = check_answer(
            text, lang, found.matches, allowed_text=context + "\n" + request.question + "\n" +
            "\n".join(t for _, t in history))
        return self._finish(result, start)

    @staticmethod
    def _finish(result: AskResult, start: float) -> AskResult:
        result.timings_ms["total"] = round((time.perf_counter() - start) * 1000)
        return result


def check_answer(text: str, lang: str, matches: list[SchemeMatch],
                 allowed_text: str) -> tuple[str, list[tuple[int, SchemeMatch]], list[str]]:
    """Run every post-check. Returns (cleaned answer, cited sources, warnings)."""
    warnings: list[str] = []

    text, removed_urls = strip_urls(text)
    if removed_urls:
        warnings.append("url_removed")

    text, cited, bad_refs = fix_citations(text, len(matches))
    warnings.extend(f"citation_removed:{r}" for r in bad_refs)

    warnings.extend(f"number_not_in_context:{n}" for n in unknown_numbers(text, allowed_text))

    if language_mismatch(text, lang):
        warnings.append("lang_mismatch")

    if cited:
        sources = [(ref, matches[ref - 1]) for ref in sorted(cited)]
    else:
        # Decision B: every answer carries at least one official link; the best match is the safest guess.
        warnings.append("no_citation")
        sources = [(1, matches[0])]
    return text.strip(), sources, warnings
