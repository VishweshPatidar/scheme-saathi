"""Tests for the chunker. All data is a made-up test scheme, not real scheme information."""

from ingest.chunker import MAX_CHUNK_CHARS, chunk_scheme
from ingest.scheme_model import Scheme


def make_scheme(**sections) -> Scheme:
    base = {"eligibility": "Test eligibility.", "benefits": "Test benefits.", "how_to_apply": "Test steps."}
    base.update(sections)
    return Scheme.model_validate({
        "id": "test-scheme",
        "name": {"en": "Test Scheme", "hi": "परीक्षण योजना"},
        "level": "central",
        "categories": ["testing"],
        "sections": base,
        "faq": [{"q": "Test question?", "a": "Test answer."}],
        "sources": [{"url": "https://example.gov.in/t", "title": "t", "accessed": "2026-12-01"}],
        "enrolment": {"status": "uncertain", "evidence": "Test evidence.",
                      "source_url": "https://example.gov.in/t", "checked": "2026-12-01"},
        "last_verified": "2026-12-01",
    })


def test_one_chunk_per_section_and_faq_with_name_heading():
    chunks = chunk_scheme(make_scheme())

    assert [c.section for c in chunks] == ["eligibility", "benefits", "how_to_apply", "faq_1"]
    assert chunks[1].content == "Test Scheme (परीक्षण योजना) - Benefits\nTest benefits."
    assert chunks[3].content == "Test Scheme (परीक्षण योजना) - FAQ\nQ: Test question?\nA: Test answer."
    assert all(c.scheme_id == "test-scheme" and c.lang == "en" for c in chunks)


def test_optional_sections_are_included_in_fixed_order():
    chunks = chunk_scheme(make_scheme(documents="Test docs.", overview="Test overview."))

    assert [c.section for c in chunks][:3] == ["overview", "eligibility", "benefits"]
    assert "documents" in [c.section for c in chunks]


def test_enrolment_is_not_a_chunk():
    assert not any("Test evidence." in c.content for c in chunk_scheme(make_scheme()))


def test_long_section_is_split_at_line_breaks():
    line = "x" * 300
    benefits = "\n".join([line] * 15)  # about 4500 characters

    chunks = [c for c in chunk_scheme(make_scheme(benefits=benefits)) if c.section.startswith("benefits")]

    assert [c.section for c in chunks] == ["benefits.1", "benefits.2", "benefits.3"]
    assert chunks[0].content.startswith("Test Scheme (परीक्षण योजना) - Benefits (part 1 of 3)\n")
    # No text is lost or changed: the parts together are exactly the original section.
    assert "\n".join(c.content.split("\n", 1)[1] for c in chunks) == benefits
    assert all(len(c.content.split("\n", 1)[1]) <= MAX_CHUNK_CHARS for c in chunks)


def test_single_very_long_line_stays_whole():
    benefits = "y" * (MAX_CHUNK_CHARS + 500)

    chunks = [c for c in chunk_scheme(make_scheme(benefits=benefits)) if c.section.startswith("benefits")]

    assert [c.section for c in chunks] == ["benefits"]


def test_same_scheme_gives_same_chunks():
    assert chunk_scheme(make_scheme()) == chunk_scheme(make_scheme())
