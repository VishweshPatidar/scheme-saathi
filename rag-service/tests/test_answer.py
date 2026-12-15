"""Tests for the answer flow with a fake search and a fake model. No database, no internet.

The fake model returns whatever reply a test needs, for example an answer with an invented link,
so we can check that our code catches it. All scheme data here is made up.
"""

from datetime import date

import httpx
import pytest

from app.answer import Answerer
from app.config import LlmSettings
from app.models import AskRequest
from app.pacing import MinuteBudget
from app.prompting import ENGLISH_REMINDER, build_messages, PROFILE_NOTE, PROMPT_VERSION
from app.providers import ChatReply, OpenAICompatClient, ProviderError
from app.retrieval import ChunkHit, RetrievalResult, SchemeMatch

ENROLMENT = {"status": "uncertain", "evidence": "Target already achieved.", "source_url": "https://b.gov.in/",
             "checked": "2026-12-01"}


def match(scheme_id: str, text: str, enrolment=None) -> SchemeMatch:
    hit = ChunkHit(1, scheme_id, "benefits", text, "sha256:x", 0.8, scheme_id.upper(), (scheme_id,),
                   f"https://{scheme_id}.gov.in/", date(2026, 12, 1), enrolment)
    return SchemeMatch(scheme_id, scheme_id.upper(), f"https://{scheme_id}.gov.in/", date(2026, 12, 1), 0.8,
                       [(hit, 0.8)], enrolment)


class FakeRetriever:
    def __init__(self, matches):
        self.matches = matches

    def retrieve(self, question, history, state_code, top_k, min_score=None, deadline=None):
        self.deadline = deadline
        return RetrievalResult(self.matches, {"embed": 100, "retrieve": 5})


class FakeLlm:
    def __init__(self, reply: str = "", error: Exception | None = None):
        self.reply, self.error, self.calls = reply, error, []

    def chat(self, messages, model, temperature=0.2, max_tokens=None, reasoning_effort=None, deadline=None):
        self.calls.append(messages)
        self.deadline = deadline
        if self.error:
            raise self.error
        return ChatReply(self.reply, prompt_tokens=500, completion_tokens=40)


MATCHES = [match("scheme-a", "Scheme A - Benefits\nRs 6,000 per year."),
           match("scheme-b", "Scheme B - Benefits\nRs 3,000 per month.", ENROLMENT)]


def ask(llm, matches=MATCHES, question="How much does Scheme A give?", **kw):
    answerer = Answerer(FakeRetriever(matches), llm, LlmSettings(api_key="unused"), MinuteBudget(100, 10**6),
                        "fake-embedding")
    return answerer.ask(AskRequest(question=question, **kw))


def test_good_answer_is_returned_with_cited_sources_only():
    result = ask(FakeLlm("Scheme A gives Rs 6000 per year [1]."), lang="en")

    assert result.status == "answered"
    assert result.answer == "Scheme A gives Rs 6000 per year [1]."
    assert [(ref, m.scheme_id) for ref, m in result.sources] == [(1, "scheme-a")]
    assert result.warnings == []
    assert result.usage == {"prompt_tokens": 500, "completion_tokens": 40}
    assert result.model == {"llm": "gemini-3.5-flash-lite", "embedding": "fake-embedding",
                            "prompt_version": PROMPT_VERSION}
    assert set(result.timings_ms) == {"embed", "retrieve", "generate", "total"}


def test_search_and_model_share_one_deadline():
    found, llm = FakeRetriever(MATCHES), FakeLlm("Scheme A gives Rs 6000 per year [1].")
    settings = LlmSettings(api_key="unused", ask_deadline_s=30)

    Answerer(found, llm, settings, MinuteBudget(100, 10**6), "e").ask(AskRequest(question="How much?", lang="en"))

    assert found.deadline is llm.deadline  # the same clock, not a fresh 30 seconds for each step
    assert 0 < llm.deadline.remaining() <= 30


def test_slow_search_leaves_links_instead_of_an_answer():
    """Search used up the time: the real client refuses to call the model, and the user gets official links."""
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "too late"}}]})

    llm = OpenAICompatClient("https://fake.example/v1", "k", 15, 1, transport=httpx.MockTransport(handler))
    settings = LlmSettings(api_key="unused", ask_deadline_s=0.5)

    result = Answerer(FakeRetriever(MATCHES), llm, settings, MinuteBudget(100, 10**6), "e").ask(
        AskRequest(question="How much?", lang="en"))

    assert sent == []
    assert result.status == "degraded" and result.answer is None
    assert [m.scheme_id for _, m in result.sources] == ["scheme-a", "scheme-b"]


def test_invented_link_is_removed():
    result = ask(FakeLlm("Apply at https://scheme-a-fake.gov.in now [1]."), lang="en")

    assert "http" not in result.answer
    assert "url_removed" in result.warnings


def test_citation_to_a_missing_text_is_dropped():
    result = ask(FakeLlm("Scheme A gives Rs 6000 [1] and more [7]."), lang="en")

    assert "[7]" not in result.answer
    assert "citation_removed:7" in result.warnings


def test_number_not_in_the_texts_gives_a_warning():
    result = ask(FakeLlm("Scheme A gives Rs 5000 [1]."), lang="en")

    assert result.status == "answered"  # decision A: warn, don't block
    assert "number_not_in_context:5000" in result.warnings


def test_model_failure_gives_degraded_with_all_sources():
    result = ask(FakeLlm(error=ProviderError("timeout")), lang="en")

    assert result.status == "degraded"
    assert result.answer is None
    assert [m.scheme_id for _, m in result.sources] == ["scheme-a", "scheme-b"]


def test_no_search_match_means_no_model_call():
    llm = FakeLlm("should never be used")

    result = ask(llm, matches=[], question="Recipe for butter chicken?")

    assert result.status == "no_match"
    assert llm.calls == []
    assert result.sources == []


def test_model_saying_not_in_data_gives_no_match():
    result = ask(FakeLlm("NOT_IN_DATA"), lang="en")

    assert result.status == "no_match" and result.answer is None


def test_answer_without_citation_falls_back_to_the_best_scheme():
    result = ask(FakeLlm("Scheme A gives a yearly benefit."), lang="en")

    assert "no_citation" in result.warnings
    assert [m.scheme_id for _, m in result.sources] == ["scheme-a"]  # decision B


def test_english_answer_to_a_hindi_question_is_flagged():
    result = ask(FakeLlm("Scheme A gives Rs 6000 per year [1]."), question="स्कीम ए में कितना पैसा मिलता है?")

    assert result.lang == "hi"  # detected from the question
    assert "lang_mismatch" in result.warnings


def test_prompt_has_numbered_texts_enrolment_note_language_rule_and_history():
    llm = FakeLlm("ok [1]")

    ask(llm, lang="hi", history=[{"role": "user", "text": "Tell me about Scheme A"},
                                 {"role": "assistant", "text": "It is a test scheme."}])

    messages = llm.calls[0]
    assert messages[0]["role"] == "system" and "Devanagari" in messages[0]["content"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    question_message = messages[-1]["content"]
    assert "[1] SCHEME-A\nScheme A - Benefits\nRs 6,000 per year." in question_message
    assert '[2] SCHEME-B\nOfficial note: new applications may not be accepted. ' \
           'The official site says: "Target already achieved."' in question_message
    # The last earlier user question sits next to the follow-up, so "it" points at the right scheme.
    assert "Earlier question: Tell me about Scheme A\nFollow-up question: " in question_message
    # We never add the source URLs to the prompt (links inside verified text are removed from the answer).
    assert "https://scheme-a.gov.in/" not in question_message


def test_first_question_has_no_follow_up_line():
    llm = FakeLlm("ok [1]")

    ask(llm)

    question_message = llm.calls[0][-1]["content"]
    assert "\nQuestion: " in question_message
    assert "Earlier question" not in question_message


def test_hindi_question_with_english_saved_ends_with_a_language_reminder():
    llm = FakeLlm("ok [1]")

    ask(llm, question="योजना A में कितना पैसा मिलता है?", lang="en")

    assert llm.calls[0][-1]["content"].endswith(ENGLISH_REMINDER)


@pytest.mark.parametrize(("question", "lang"), [
    ("योजना A में कितना पैसा मिलता है?", "hi"),
    ("How much does Scheme A give?", "hi"),
    ("How much does Scheme A give?", "en"),
    ("Scheme A me kitna paisa milta hai?", "en"),
])
def test_no_language_reminder_in_any_other_case(question, lang):
    """These prompts must stay exactly as they were when the answer gate was passed."""
    llm = FakeLlm("ok [1]")

    ask(llm, question=question, lang=lang)

    assert llm.calls[0][-1]["content"].endswith(f"Question: {question}")


def test_profile_adds_the_age_check_only_to_schemes_whose_limits_exclude_the_user():
    llm = FakeLlm("ok [1]")
    young, open_to_all = match("scheme-a", "Scheme A - Benefits"), match("scheme-b", "Scheme B - Benefits")
    young.min_age, young.max_age = 18, 40

    ask(llm, matches=[young, open_to_all], profile={"age_band": "41-50", "occupation": "farmer"})

    message = llm.calls[0][-1]["content"]
    assert ("[1] SCHEME-A\nAge check: the age rule is 18 to 40 years. "
            "The user's age group (41-50) is outside it.") in message
    assert message.count("Age check:") == 1
    assert "age_band=41-50, occupation=farmer" in message
    assert message.endswith(PROFILE_NOTE)


@pytest.mark.parametrize("profile", [None, {}])
def test_without_a_profile_there_is_no_note_and_no_age_check(profile):
    llm = FakeLlm("ok [1]")
    young = match("scheme-a", "Scheme A - Benefits")
    young.min_age, young.max_age = 18, 40

    ask(llm, matches=[young], profile=profile)

    message = llm.calls[0][-1]["content"]
    assert "Age check" not in message
    assert "How to use the user profile" not in message
    assert "may be incomplete): not given\n\nQuestion: " in message


def test_new_topic_is_sent_as_a_plain_question_but_keeps_the_earlier_turns():
    history = [("user", "Tell me about Scheme B"), ("assistant", "Scheme B is a test scheme.")]

    messages, _ = build_messages("What is Scheme A?", "en", MATCHES, history, None, follow_up=False)

    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[-1]["content"].endswith("Question: What is Scheme A?")
    assert "Earlier question" not in messages[-1]["content"]


def test_about_line_says_what_kind_of_scheme_it_is():
    """Search picked only the eligibility piece, so the model needs the overview line to know the scheme's type."""
    llm = FakeLlm("ok [1]")
    scheme = match("scheme-a", "Scheme A - Eligibility\nAge 18 to 70.")
    scheme.about = "Scheme A is an accident insurance scheme."

    ask(llm, matches=[scheme])

    assert ("[1] SCHEME-A\nAbout: Scheme A is an accident insurance scheme.\n"
            "Scheme A - Eligibility") in llm.calls[0][-1]["content"]


def test_about_line_is_not_repeated_when_the_overview_was_found():
    llm = FakeLlm("ok [1]")
    scheme = match("scheme-a", "Scheme A - Overview\nScheme A is an accident insurance scheme.")
    scheme.about = "Scheme A is an accident insurance scheme."

    ask(llm, matches=[scheme])

    assert llm.calls[0][-1]["content"].count("accident insurance scheme") == 1
