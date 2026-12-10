"""Tests for the answer checks and language detection. Made-up sentences, not real scheme data."""

import pytest

from app.grounding import fix_citations, language_mismatch, strip_urls, unknown_numbers
from app.language import detect_lang, devanagari_share


@pytest.mark.parametrize("text", [
    "Apply at https://fake-scheme.gov.in/apply today.",
    "Apply at www.example.com today.",
    "Apply at pmkisan.gov.in/register today.",
])
def test_links_are_removed(text):
    cleaned, count = strip_urls(text)

    assert count == 1
    assert cleaned == "Apply at today."


def test_text_without_links_is_unchanged():
    assert strip_urls("You get Rs 6000 [1].") == ("You get Rs 6000 [1].", 0)


def test_citations_to_missing_texts_are_dropped():
    text, kept, removed = fix_citations("Amount is 6000 [1]. Age limit 40 [7]. Both [2, 9].", max_ref=5)

    assert text == "Amount is 6000 [1]. Age limit 40 . Both [2]."
    assert kept == [1, 2]
    assert removed == [7, 9]


def test_numbers_must_come_from_the_given_texts():
    context = "Benefit: Rs 6,000 per year in three instalments. Age 18 to 40."

    assert unknown_numbers("You get ₹6000 per year [1].", context) == []        # 6,000 == 6000
    assert unknown_numbers("You get ₹2,000 per instalment [1].", context) == ["2000"]  # calculated
    assert unknown_numbers("Ages १८ to ४० [1].", context) == []                  # Devanagari digits
    assert unknown_numbers("Step 1. Visit the office [1].", context) == []       # single digits skipped


def test_number_from_the_question_is_allowed():
    # "I am 72" is in the question, so "72" in the answer is not invented.
    assert unknown_numbers("At 72 you are above the limit of 70 [1].", "Age limit 70.\nI am 72") == []


@pytest.mark.parametrize("answer, lang, mismatch", [
    ("पीएम किसान में ₹6000 मिलते हैं [1]।", "hi", False),
    ("You get Rs 6000 per year [1].", "hi", True),
    ("You get Rs 6000 per year [1].", "en", False),
    ("आपको ₹6000 मिलते हैं।", "en", True),
])
def test_language_mismatch(answer, lang, mismatch):
    assert language_mismatch(answer, lang) is mismatch


def test_detect_lang():
    assert detect_lang("पीएम किसान में कितना पैसा मिलता है?") == "hi"
    assert detect_lang("How much does PM-KISAN pay?") == "en"
    assert devanagari_share("123 ?") == 0.0  # no letters at all
