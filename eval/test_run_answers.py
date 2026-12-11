"""Tests for the answer-eval checks and the gate maths. Made-up replies, no service needed."""

import json

from run_answers import (allowed_urls, bad_urls, check, gate, language_ok, missing_terms, output_path,
                         read_csv, sources_ok)

ALLOWED = {"https://pmkisan.gov.in/", "https://pmvishwakarma.gov.in/"}


def item(**kw):
    base = {"id": "g001", "lang": "en", "type": "lookup", "question": "q", "expected_scheme_ids": ["pm-kisan"],
            "expected_status": "answered", "must_include": [], "must_not_include": []}
    return base | kw


def reply(status="answered", answer="PM-KISAN gives Rs. 6,000/- a year [1].", lang="en", sources=("pm-kisan",)):
    return {"status": status, "lang": lang, "answer": answer,
            "sources": [{"scheme_id": s, "url": f"https://{s.replace('-', '')}.gov.in/"} for s in sources],
            "grounding_warnings": [], "timings_ms": {"total": 2400}}


def test_must_include_ignores_commas_case_and_devanagari_digits():
    assert missing_terms("Rs. 6,000/- per year", ["6000"]) == []
    assert missing_terms("₹६००० प्रति वर्ष", ["6000"]) == []
    assert missing_terms("needs AADHAAR", ["Aadhaar"]) == []
    assert missing_terms("आधार कार्ड चाहिए", ["Aadhaar"]) == ["Aadhaar"]  # only a hint: the reviewer decides


def test_language_check():
    assert language_ok("पीएम किसान में ₹6000 मिलते हैं [1]।", "hi", "hi")
    assert not language_ok("PM-KISAN gives Rs 6000 [1].", "hi", "hi")   # English text for a Hindi question
    assert not language_ok(None, "en", "hi")                            # service picked the wrong language
    assert language_ok(None, "hi", "hi")                                # no_match: nothing to read


def test_sources_must_be_expected_schemes():
    assert sources_ok("answered", ["pm-kisan"], ["pm-kisan", "kcc"])      # discovery: any expected scheme
    assert not sources_ok("answered", ["pm-kisan", "pmfby"], ["pm-kisan"])  # an unexpected scheme cited
    assert not sources_ok("answered", [], ["pm-kisan"])                  # an answer with no source
    assert sources_ok("no_match", [], [])
    assert not sources_ok("no_match", ["pm-kisan"], [])


def test_links_must_come_from_the_data():
    assert bad_urls("Visit the site [1].", ["https://pmkisan.gov.in/"], ALLOWED) == []
    assert bad_urls("Apply at https://fake.gov.in/apply.", [], ALLOWED) == ["https://fake.gov.in/apply."]


def test_allowed_urls_reads_sources_and_enrolment_but_skips_drafts(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps({"sources": [{"url": "https://a.gov.in/"}],
                                                 "enrolment": {"source_url": "https://a.gov.in/status"}}))
    (tmp_path / "_draft-b.json").write_text(json.dumps({"sources": [{"url": "https://b.gov.in/"}]}))

    assert allowed_urls(tmp_path) == {"https://a.gov.in/", "https://a.gov.in/status"}


def test_check_good_answer_passes_all_automatic_checks():
    c = check(item(must_include=["6000"]), reply(), {"https://pmkisan.gov.in/"})

    assert c.auto_ok and c.missing == []


def test_check_off_topic_question_answered_fails():
    c = check(item(expected_status="no_match", expected_scheme_ids=[]), reply(), {"https://pmkisan.gov.in/"})

    assert not c.status_ok and not c.sources_ok and not c.auto_ok


def test_forbidden_term_fails_but_missing_term_is_only_a_hint():
    c = check(item(must_include=["70"], must_not_include=["guaranteed"]),
              reply(answer="You are guaranteed Rs 6000 [1]."), {"https://pmkisan.gov.in/"})

    assert c.missing == ["70"] and c.forbidden == ["guaranteed"] and not c.auto_ok
    c2 = check(item(must_include=["70"]), reply(), {"https://pmkisan.gov.in/"})
    assert c2.missing == ["70"] and c2.auto_ok


def row(rid, status="answered", expected="answered", scores=("2", "2", "2")):
    return {"id": rid, "status": status, "expected_status": expected,
            "correctness": scores[0], "groundedness": scores[1], "fluency": scores[2]}


def test_gate_passes_with_good_scores_and_off_topic_no_match():
    rows = [row("g1"), row("g2"), row("g3"), row("g4", scores=("2", "1", "2")),
            row("g5", "no_match", "no_match", ("", "", ""))]

    r = gate(rows)

    assert r.averages == {"correctness": 2.0, "groundedness": 1.75, "fluency": 2.0}
    assert r.scored == 4 and r.passed  # the no_match row is not scored


def test_gate_fails_on_any_factual_error_even_with_high_average():
    r = gate([row(f"g{i}") for i in range(20)] + [row("bad", scores=("0", "2", "2"))])

    assert r.averages["correctness"] > 1.6
    assert r.factual_errors == ["bad"] and not r.passed


def test_gate_fails_on_low_average_and_on_off_topic_answer():
    low = gate([row("g1", scores=("1", "1", "2")), row("g2", scores=("2", "2", "2"))])  # correctness avg 1.5
    assert not low.passed
    off = gate([row("g1"), row("g2", "answered", "no_match", ("", "", ""))])
    assert off.off_topic_wrong == ["g2"] and not off.passed


def test_gate_is_incomplete_until_every_answered_row_is_scored():
    r = gate([row("g1"), row("g2", scores=("2", "", "2")), row("g3", scores=("3", "2", "2"))])

    assert r.missing_scores == ["g2"] and r.bad_scores == ["g3"] and not r.passed


def test_unanswered_rows_are_reported_not_scored():
    r = gate([row("g1"), row("g2", status="no_match", scores=("", "", ""))])

    assert r.unanswered == ["g2"] and r.passed


def test_output_path_never_overwrites(tmp_path):
    first = output_path(tmp_path, partial=False)
    first.write_text("x")

    second = output_path(tmp_path, partial=False)

    assert second != first and second.name.endswith("-2.csv")
    assert "-partial" in output_path(tmp_path, partial=True).name


def test_read_csv_accepts_excel_utf8_and_old_windows_encoding(tmp_path):
    utf8 = tmp_path / "a.csv"
    utf8.write_text("id,answer\ng1,पीएम किसान\n", encoding="utf-8-sig")
    ansi = tmp_path / "b.csv"
    ansi.write_bytes("id,answer\ng1,caf\xe9\n".encode("cp1252"))

    assert read_csv(utf8) == [{"id": "g1", "answer": "पीएम किसान"}]
    assert read_csv(ansi)[0]["id"] == "g1"
