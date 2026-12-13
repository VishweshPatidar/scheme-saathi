"""Unit tests for the search logic that needs no database: name matching, follow-ups, ranking.

Made-up schemes ("scheme-a"...) and made-up similarity numbers, not real data.
"""

from datetime import date

import pytest

from app.retrieval import ChunkHit, build_query_text, names_any_scheme, names_scheme, normalize, rank


@pytest.mark.parametrize("text, expected", [
    ("PM-Kisan?", "pm kisan"),
    ("  PM   Kisan  ", "pm kisan"),
    ("पीएम किसान में कितना पैसा मिलता है?", "पीएम किसान में कितना पैसा मिलता है"),
    ("योजना।", "योजना"),
])
def test_normalize(text, expected):
    assert normalize(text) == expected


@pytest.mark.parametrize("question, found", [
    ("What is PM-KISAN?", True),          # hyphen vs space doesn't matter
    ("pm kisan ka paisa kab aayega", True),  # Hinglish, lower case
    ("पीएम किसान की किस्त", True),          # Hindi alias
    ("Tell me about kisan schemes", False),  # only part of the name
    ("Send me a message", False),          # "ssa" must not match inside "message"
])
def test_names_scheme_matches_whole_words(question, found):
    names = ["PM-KISAN", "पीएम किसान", "SSA"]

    assert names_scheme(normalize(question), names) is found


def test_follow_up_uses_the_previous_user_message():
    history = [("user", "PM Kisan kya hai?"), ("assistant", "A scheme for farmers.")]

    assert build_query_text("इसके लिए कौन से डाक्यूमेंट्स चाहिए?", history) == \
        "PM Kisan kya hai?\nइसके लिए कौन से डाक्यूमेंट्स चाहिए?"


def test_without_history_the_query_is_the_question():
    assert build_query_text("What is APY?", []) == "What is APY?"


def hit(scheme_id: str, section: str, similarity: float, names=("Scheme",), chunk_id: int = 0) -> ChunkHit:
    return ChunkHit(chunk_id, scheme_id, section, "text", "sha256:x", similarity, scheme_id.upper(),
                    tuple(names), f"https://{scheme_id}.gov.in/", date(2026, 12, 1))


def ranked_ids(hits, query="question", top_k=5, min_score=0.0, boost=0.15, per_scheme=3):
    return [m.scheme_id for m in rank(hits, normalize(query), top_k, min_score, boost, per_scheme)]


def test_schemes_are_ranked_by_their_best_chunk():
    hits = [hit("scheme-a", "benefits", 0.60), hit("scheme-b", "overview", 0.70), hit("scheme-a", "faq_1", 0.75)]

    assert ranked_ids(hits) == ["scheme-a", "scheme-b"]  # a's best chunk (0.75) beats b's (0.70)


def test_naming_a_scheme_lifts_it_to_the_top():
    hits = [hit("scheme-a", "benefits", 0.70), hit("scheme-b", "benefits", 0.60, names=("Bee Yojana",))]

    assert ranked_ids(hits, query="tell me about bee yojana") == ["scheme-b", "scheme-a"]  # 0.60 + 0.15 = 0.75


def test_below_min_score_returns_nothing():
    hits = [hit("scheme-a", "benefits", 0.40), hit("scheme-b", "benefits", 0.30)]

    assert ranked_ids(hits, min_score=0.5) == []


def test_top_k_and_chunks_per_scheme_limits():
    hits = [hit(f"scheme-{i}", "benefits", 0.5 + i / 100) for i in range(8)]
    hits += [hit("scheme-7", f"faq_{n}", 0.5) for n in range(5)]

    matches = rank(hits, "q", top_k=3, min_score=0, alias_boost=0.15, chunks_per_scheme=2)

    assert [m.scheme_id for m in matches] == ["scheme-7", "scheme-6", "scheme-5"]
    assert len(matches[0].chunks) == 2
    assert matches[0].chunks[0][0].section == "benefits"  # best chunk first


def test_no_chunks_returns_nothing():
    assert ranked_ids([]) == []


@pytest.mark.parametrize(("question", "named"), [
    ("What is Ayushman Bharat?", True),
    ("उज्ज्वला योजना क्या है?", True),
    ("PM-Kisan ke documents?", True),
    ("इसके लिए कौन से डाक्यूमेंट्स चाहिए?", False),
    ("How do I apply?", False),
    ("पेंशन की कौन सी योजना है?", False),
])
def test_names_any_scheme_spots_a_new_topic(question, named):
    names = ["Ayushman Bharat", "उज्ज्वला योजना", "PM Kisan", "Atal Pension Yojana"]
    assert names_any_scheme(question, names) is named
