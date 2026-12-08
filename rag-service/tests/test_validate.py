"""Tests for the scheme validator.

All data here is a made-up test scheme. It is not real scheme information.
"""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from ingest.validate import main, validate_folder

TODAY = date(2026, 12, 4)
TEMPLATE = Path(__file__).resolve().parents[2] / "data" / "schemes" / "_template.json"


def fake_scheme(**overrides) -> dict:
    scheme = {
        "id": "test-scheme",
        "name": {"en": "Test Scheme", "hi": "परीक्षण योजना"},
        "aliases": ["test"],
        "level": "central",
        "state_code": None,
        "categories": ["testing"],
        "sections": {
            "eligibility": "Test eligibility text.",
            "benefits": "Test benefits text.",
            "how_to_apply": "Test steps.",
        },
        "sources": [{"url": "https://example.gov.in/test", "title": "Test page", "accessed": "2026-12-01"}],
        "last_verified": "2026-12-01",
    }
    scheme.update(overrides)
    return scheme


def write(folder: Path, data: dict, name: str | None = None) -> Path:
    path = folder / (name or f"{data['id']}.json")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def errors_for(folder: Path) -> list[str]:
    return validate_folder(folder, today=TODAY).errors


def test_valid_scheme_passes(tmp_path):
    write(tmp_path, fake_scheme())

    report = validate_folder(tmp_path, today=TODAY)

    assert report.ok, report.errors
    assert [s.id for s in report.schemes] == ["test-scheme"]
    assert report.warnings == []


def test_template_matches_the_rules(tmp_path):
    # Keeps _template.json in step with the model: if a rule changes, this fails.
    shutil.copy(TEMPLATE, tmp_path / "scheme-id-in-lowercase.json")

    assert errors_for(tmp_path) == []


def test_missing_sources_is_an_error(tmp_path):
    data = fake_scheme()
    del data["sources"]
    write(tmp_path, data)

    assert any("sources" in e for e in errors_for(tmp_path))


def test_http_url_is_an_error(tmp_path):
    write(tmp_path, fake_scheme(sources=[{"url": "http://example.gov.in/x", "title": "t", "accessed": "2026-12-01"}]))

    assert any("https" in e for e in errors_for(tmp_path))


@pytest.mark.parametrize("url", ["https://example.com/x", "https://fakegov.in/x", "https://gov.in.evil.com/x"])
def test_non_official_domain_is_an_error(tmp_path, url):
    write(tmp_path, fake_scheme(sources=[{"url": url, "title": "t", "accessed": "2026-12-01"}]))

    assert any("not an official domain" in e for e in errors_for(tmp_path))


def test_allow_non_gov_accepts_other_domain(tmp_path):
    source = {"url": "https://example.org/x", "title": "t", "accessed": "2026-12-01", "allow_non_gov": True}
    write(tmp_path, fake_scheme(sources=[source]))

    assert errors_for(tmp_path) == []


def test_blank_required_section_is_an_error(tmp_path):
    sections = {"eligibility": "   ", "benefits": "b", "how_to_apply": "h"}
    write(tmp_path, fake_scheme(sections=sections))

    assert any("sections.eligibility" in e for e in errors_for(tmp_path))


def test_bad_id_is_an_error(tmp_path):
    write(tmp_path, fake_scheme(id="Test_Scheme"), name="Test_Scheme.json")

    assert any(e.startswith("Test_Scheme.json: id") for e in errors_for(tmp_path))


def test_id_must_match_file_name(tmp_path):
    write(tmp_path, fake_scheme(), name="other-name.json")

    assert any("must match the file name" in e for e in errors_for(tmp_path))


def test_unknown_field_is_an_error(tmp_path):
    data = fake_scheme()
    data["sections"]["eligiblity"] = "typo"
    write(tmp_path, data)

    assert any("sections.eligiblity" in e for e in errors_for(tmp_path))


def test_state_scheme_needs_state_code(tmp_path):
    write(tmp_path, fake_scheme(level="state"))

    assert any("state_code" in e for e in errors_for(tmp_path))


def test_central_scheme_must_not_have_state_code(tmp_path):
    write(tmp_path, fake_scheme(state_code="MP"))

    assert any("central schemes" in e for e in errors_for(tmp_path))


def test_old_last_verified_is_only_a_warning(tmp_path):
    write(tmp_path, fake_scheme(last_verified="2026-01-01"))

    report = validate_folder(tmp_path, today=TODAY)

    assert report.ok
    assert any("more than 180 days old" in w for w in report.warnings)


def test_future_last_verified_is_an_error(tmp_path):
    write(tmp_path, fake_scheme(last_verified="2027-01-01"))

    assert any("in the future" in e for e in errors_for(tmp_path))


def fake_enrolment(**overrides) -> dict:
    enrolment = {
        "status": "uncertain",
        "evidence": "Test sentence saying the target is reached.",
        "source_url": "https://example.gov.in/test",  # same url as in fake_scheme's sources
        "checked": "2026-12-01",
    }
    enrolment.update(overrides)
    return enrolment


@pytest.mark.parametrize("status", ["closed", "uncertain"])
def test_valid_enrolment_passes(tmp_path, status):
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(status=status)))

    report = validate_folder(tmp_path, today=TODAY)

    assert report.ok, report.errors
    assert report.schemes[0].enrolment.status == status
    assert report.warnings == []


def test_open_enrolment_status_is_an_error(tmp_path):
    # The data must never promise that applications are being accepted.
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(status="open")))

    assert any("enrolment.status" in e for e in errors_for(tmp_path))


def test_blank_enrolment_evidence_is_an_error(tmp_path):
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(evidence="  ")))

    assert any("enrolment.evidence" in e for e in errors_for(tmp_path))


def test_enrolment_source_must_be_listed_in_sources(tmp_path):
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(source_url="https://example.gov.in/other")))

    assert any("enrolment.source_url must be one of the urls in sources" in e for e in errors_for(tmp_path))


def test_old_enrolment_check_is_only_a_warning(tmp_path):
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(checked="2026-08-01")))

    report = validate_folder(tmp_path, today=TODAY)

    assert report.ok
    assert any("enrolment.checked 2026-08-01 is more than 90 days old" in w for w in report.warnings)


def test_future_enrolment_check_is_an_error(tmp_path):
    write(tmp_path, fake_scheme(enrolment=fake_enrolment(checked="2027-01-01")))

    assert any("enrolment.checked 2027-01-01 is in the future" in e for e in errors_for(tmp_path))


def test_invalid_json_names_the_file_and_line(tmp_path):
    (tmp_path / "broken.json").write_text('{"id": "broken",\n  oops}', encoding="utf-8")

    errors = errors_for(tmp_path)

    assert len(errors) == 1
    assert errors[0].startswith("broken.json: invalid JSON at line 2")


def test_files_starting_with_underscore_are_skipped(tmp_path):
    (tmp_path / "_notes.json").write_text("not json at all", encoding="utf-8")

    report = validate_folder(tmp_path, today=TODAY)

    assert report.ok
    assert report.schemes == []


def test_file_with_bom_is_accepted(tmp_path):
    path = tmp_path / "test-scheme.json"
    path.write_text(json.dumps(fake_scheme(), ensure_ascii=False), encoding="utf-8-sig")

    assert errors_for(tmp_path) == []


def test_command_exit_codes(tmp_path, capsys):
    write(tmp_path, fake_scheme(last_verified=date.today().isoformat()))
    assert main([str(tmp_path)]) == 0
    assert "OK 1 scheme(s)" in capsys.readouterr().out

    write(tmp_path, fake_scheme(id="second", level="state"))
    assert main([str(tmp_path)]) == 1
    assert "FAILED" in capsys.readouterr().out

    assert main([str(tmp_path / "missing")]) == 2
