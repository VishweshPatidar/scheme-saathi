"""Tests for eval/validate_golden.py.

Run from the repository root:
    rag-service\\.venv\\Scripts\\python -m pytest eval
"""

import json

import pytest

import validate_golden as vg

SCHEME = {"id": "test-scheme", "sections": {"benefits": "Rs. 6000 per year, ₹2 lakh cover"}}


def item(**overrides) -> dict:
    """A valid lookup question; tests change one field at a time."""
    base = {
        "id": "g001",
        "lang": "en",
        "type": "lookup",
        "question": "How much does the test scheme pay?",
        "profile": None,
        "history": [],
        "expected_scheme_ids": ["test-scheme"],
        "expected_status": "answered",
        "must_include": ["6000"],
        "must_not_include": [],
        "notes": "",
    }
    base.update(overrides)
    return base


@pytest.fixture
def schemes(tmp_path):
    folder = tmp_path / "schemes"
    folder.mkdir()
    # ensure_ascii=True writes ₹ as ₹, like some editors do; the check must still find it.
    (folder / "test-scheme.json").write_text(json.dumps(SCHEME, ensure_ascii=True), encoding="utf-8")
    (folder / "_draft-unverified.json").write_text(json.dumps({"id": "unverified"}), encoding="utf-8")
    return folder


def run(tmp_path, schemes, *lines) -> vg.Report:
    golden = tmp_path / "golden.jsonl"
    golden.write_text(
        "\n".join(line if isinstance(line, str) else json.dumps(line, ensure_ascii=False) for line in lines),
        encoding="utf-8",
    )
    return vg.validate_golden(golden, vg.load_scheme_texts(schemes))


def test_valid_question_passes(tmp_path, schemes):
    report = run(tmp_path, schemes, item())
    assert report.ok, report.errors
    assert len(report.items) == 1


def test_unknown_scheme_id_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, item(expected_scheme_ids=["no-such-scheme"]))
    assert any("no-such-scheme" in e and "no verified file" in e for e in report.errors)


def test_draft_files_do_not_count_as_verified(tmp_path, schemes):
    report = run(tmp_path, schemes, item(expected_scheme_ids=["_draft-unverified"], must_include=[]))
    assert not report.ok


def test_must_include_missing_from_data_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, item(must_include=["7000"]))
    assert any("must_include '7000'" in e for e in report.errors)


def test_must_include_ignores_case_and_unicode_escapes(tmp_path, schemes):
    report = run(tmp_path, schemes, item(must_include=["RS. 6000", "₹2 lakh"]))
    assert report.ok, report.errors


def test_duplicate_id_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, item(), item())
    assert any("also used on line 1" in e for e in report.errors)


def test_no_answer_must_not_expect_schemes(tmp_path, schemes):
    bad = item(type="no_answer", expected_status="no_match", must_include=[])
    report = run(tmp_path, schemes, bad)
    assert any("empty expected_scheme_ids" in e for e in report.errors)


def test_valid_no_answer_passes(tmp_path, schemes):
    good = item(type="no_answer", expected_status="no_match", expected_scheme_ids=[], must_include=[])
    report = run(tmp_path, schemes, good)
    assert report.ok, report.errors


def test_answered_type_needs_answered_status(tmp_path, schemes):
    report = run(tmp_path, schemes, item(expected_status="no_match"))
    assert any('needs expected_status "answered"' in e for e in report.errors)


def test_followup_needs_history(tmp_path, schemes):
    report = run(tmp_path, schemes, item(type="followup"))
    assert any("non-empty history" in e for e in report.errors)


def test_followup_with_history_passes(tmp_path, schemes):
    history = [{"role": "user", "text": "What is the test scheme?"}, {"role": "assistant", "text": "It is…"}]
    report = run(tmp_path, schemes, item(type="followup", history=history))
    assert report.ok, report.errors


def test_eligibility_needs_profile(tmp_path, schemes):
    report = run(tmp_path, schemes, item(type="eligibility"))
    assert any("needs a profile" in e for e in report.errors)


def test_profile_rejects_bad_state_code(tmp_path, schemes):
    report = run(tmp_path, schemes, item(type="eligibility", profile={"state_code": "Madhya Pradesh"}))
    assert any("profile.state_code" in e for e in report.errors)


def test_unknown_field_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, item(answer="should not be here"))
    assert any("answer" in e for e in report.errors)


def test_question_over_limit_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, item(question="x" * (vg.MAX_QUESTION_CHARS + 1)))
    assert any("question" in e for e in report.errors)


def test_invalid_json_names_the_line(tmp_path, schemes):
    report = run(tmp_path, schemes, item(), '{"id": "g002", oops}')
    assert any(e.startswith("line 2:") and "invalid JSON" in e for e in report.errors)


def test_blank_lines_are_skipped(tmp_path, schemes):
    report = run(tmp_path, schemes, item(), "", "   ", item(id="g002"))
    assert report.ok, report.errors
    assert len(report.items) == 2


def test_empty_file_is_an_error(tmp_path, schemes):
    report = run(tmp_path, schemes, "")
    assert any("no questions found" in e for e in report.errors)


def test_incomplete_mix_only_warns(tmp_path, schemes):
    report = run(tmp_path, schemes, item())
    assert report.ok
    assert "1 question(s); the target is 60" in report.warnings
    assert "lang hi: 0 of 30" in report.warnings


def test_main_exit_codes(tmp_path, schemes, capsys):
    golden = tmp_path / "golden.jsonl"
    golden.write_text(json.dumps(item()), encoding="utf-8")
    assert vg.main(["--golden", str(golden), "--schemes", str(schemes)]) == 0
    assert "OK 1 question(s) (hi 0, en 1)" in capsys.readouterr().out

    golden.write_text(json.dumps(item(must_include=["7000"])), encoding="utf-8")
    assert vg.main(["--golden", str(golden), "--schemes", str(schemes)]) == 1

    assert vg.main(["--golden", str(tmp_path / "missing.jsonl"), "--schemes", str(schemes)]) == 2


def test_repository_golden_set_is_valid():
    """The committed golden set must always pass against the committed scheme data."""
    report = vg.validate_golden(vg.REPO_ROOT / "eval" / "golden.jsonl", vg.load_scheme_texts(vg.REPO_ROOT / "data" / "schemes"))
    assert report.ok, report.errors
