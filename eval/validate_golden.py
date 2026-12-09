"""Check the golden question set before any evaluation uses it.

Usage (from the repository root, with the rag-service virtual environment):
    rag-service\\.venv\\Scripts\\python eval\\validate_golden.py
    rag-service\\.venv\\Scripts\\python eval\\validate_golden.py --golden eval\\golden.jsonl --schemes data\\schemes

Each line of golden.jsonl is one JSON object (format and example in README.md, "Golden question set").

Errors (exit code 1): bad JSON, wrong fields, duplicate ids, an expected scheme id with no
file in data/schemes, a must_include value that the expected schemes' verified data does not
contain, or a line whose fields contradict each other (for example type "no_answer" with an
expected scheme).
Warnings (exit code 0): the language and type mix differs from the targets in the plan. The set
is written a few questions at a time, so an incomplete mix is normal until it is finished.
Exit code 2: the golden file or schemes folder does not exist.
"""

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

REPO_ROOT = Path(__file__).resolve().parent.parent

# Target mix of the golden set. Only used for warnings.
TARGET_TOTAL = 60
TARGET_LANG = {"hi": 30, "en": 30}
TARGET_TYPE = {"lookup": 22, "discovery": 15, "eligibility": 12, "followup": 5, "no_answer": 6}

# The bot rejects questions longer than this (the input length limit), so a longer golden question
# could never be asked.
MAX_QUESTION_CHARS = 500
# "≤ 3 turns" in the /ask contract: a turn is one user message plus one assistant reply.
MAX_HISTORY_MESSAGES = 6

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(StrictModel):
    """Same coarse fields as the /ask profile. Band values are not fixed yet, so any text is allowed."""

    state_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    age_band: NonEmpty | None = None
    gender: Literal["female", "male", "transgender"] | None = None
    occupation: NonEmpty | None = None
    income_band: NonEmpty | None = None


class Turn(StrictModel):
    role: Literal["user", "assistant"]
    text: NonEmpty


class GoldenItem(StrictModel):
    id: Annotated[str, StringConstraints(pattern=r"^g\d{3}$")]
    lang: Literal["hi", "en"]
    type: Literal["lookup", "discovery", "eligibility", "followup", "no_answer"]
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)]
    profile: Profile | None = None
    history: Annotated[list[Turn], Field(max_length=MAX_HISTORY_MESSAGES)] = []
    expected_scheme_ids: list[NonEmpty]
    # "degraded" is a failure mode, not something a golden question should expect.
    expected_status: Literal["answered", "no_match"]
    must_include: list[NonEmpty] = []
    must_not_include: list[NonEmpty] = []
    notes: str = ""

    @model_validator(mode="after")
    def fields_agree(self) -> "GoldenItem":
        if self.type == "no_answer":
            if self.expected_status != "no_match":
                raise ValueError('type "no_answer" needs expected_status "no_match"')
            if self.expected_scheme_ids:
                raise ValueError('type "no_answer" must have an empty expected_scheme_ids')
            if self.must_include:
                raise ValueError('type "no_answer" must have an empty must_include')
        else:
            if self.expected_status != "answered":
                raise ValueError(f'type "{self.type}" needs expected_status "answered"')
            if not self.expected_scheme_ids:
                raise ValueError(f'type "{self.type}" needs at least one expected_scheme_ids entry')
        if self.type == "followup" and not self.history:
            raise ValueError('type "followup" needs a non-empty history')
        if self.type == "eligibility" and self.profile is None:
            raise ValueError('type "eligibility" needs a profile')
        if len(set(self.expected_scheme_ids)) != len(self.expected_scheme_ids):
            raise ValueError("expected_scheme_ids has duplicates")
        return self


@dataclass
class Report:
    items: list[GoldenItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_scheme_texts(schemes_dir: Path) -> dict[str, str]:
    """Map each verified scheme id (the file stem) to its lowercased file text.

    Files starting with '_' (drafts, the template) are not verified data, so they are skipped.
    The full text is enough for must_include checks; ingest.validate checks the structure.
    """
    texts = {}
    for path in sorted(schemes_dir.glob("*.json")):
        if path.name.startswith("_"):
            continue
        raw = path.read_text(encoding="utf-8-sig")
        try:
            # Decode then re-dump so "₹" escapes and real "₹" characters compare the same.
            raw = json.dumps(json.loads(raw), ensure_ascii=False)
        except json.JSONDecodeError:
            pass  # ingest.validate reports broken scheme files; plain text is still searchable.
        texts[path.stem] = raw.lower()
    return texts


def validate_golden(golden_path: Path, scheme_texts: dict[str, str]) -> Report:
    report = Report()
    seen_ids: dict[str, int] = {}
    try:
        lines = golden_path.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeDecodeError:
        report.errors.append(f"{golden_path.name}: not UTF-8 text; save the file as UTF-8")
        return report

    for lineno, line in enumerate(lines, start=1):
        if not line.strip():
            continue  # blank lines are allowed, to group questions
        where = f"line {lineno}"
        try:
            data = json.loads(line)
        except json.JSONDecodeError as e:
            report.errors.append(f"{where}: invalid JSON at column {e.colno}: {e.msg}")
            continue
        if isinstance(data, dict) and isinstance(data.get("id"), str):
            where = f"line {lineno} ({data['id']})"
        try:
            item = GoldenItem.model_validate(data)
        except ValidationError as e:
            for err in e.errors():
                location = ".".join(str(part) for part in err["loc"]) or "(whole line)"
                report.errors.append(f"{where}: {location}: {err['msg']}")
            continue

        if item.id in seen_ids:
            report.errors.append(f"{where}: id {item.id} is also used on line {seen_ids[item.id]}")
            continue
        seen_ids[item.id] = lineno

        unknown = [s for s in item.expected_scheme_ids if s not in scheme_texts]
        for scheme_id in unknown:
            report.errors.append(f"{where}: expected scheme '{scheme_id}' has no verified file in data/schemes")
        if not unknown:
            # A must_include value must come from verified data, never from memory.
            haystack = " ".join(scheme_texts[s] for s in item.expected_scheme_ids)
            for value in item.must_include:
                if value.lower() not in haystack:
                    report.errors.append(
                        f"{where}: must_include '{value}' does not appear in the data of {item.expected_scheme_ids}"
                    )
        report.items.append(item)

    if not seen_ids and not report.errors:
        report.errors.append(f"{golden_path.name}: no questions found")
    report.warnings.extend(mix_warnings(report.items))
    return report


def mix_warnings(items: list[GoldenItem]) -> list[str]:
    warnings = []
    if len(items) != TARGET_TOTAL:
        warnings.append(f"{len(items)} question(s); the target is {TARGET_TOTAL}")
    for label, target, counts in (
        ("lang", TARGET_LANG, Counter(i.lang for i in items)),
        ("type", TARGET_TYPE, Counter(i.type for i in items)),
    ):
        for key, want in target.items():
            if counts[key] != want:
                warnings.append(f"{label} {key}: {counts[key]} of {want}")
    return warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate eval/golden.jsonl against the verified scheme data.")
    parser.add_argument("--golden", type=Path, default=REPO_ROOT / "eval" / "golden.jsonl")
    parser.add_argument("--schemes", type=Path, default=REPO_ROOT / "data" / "schemes")
    args = parser.parse_args(argv)

    if not args.golden.is_file():
        print(f"ERROR golden file not found: {args.golden}", file=sys.stderr)
        return 2
    if not args.schemes.is_dir():
        print(f"ERROR schemes folder not found: {args.schemes}", file=sys.stderr)
        return 2

    report = validate_golden(args.golden, load_scheme_texts(args.schemes))
    for message in report.errors:
        print(f"ERROR {message}")
    for message in report.warnings:
        print(f"WARN  {message}")
    if report.ok:
        langs = Counter(i.lang for i in report.items)
        print(f"OK {len(report.items)} question(s) (hi {langs['hi']}, en {langs['en']})")
        return 0
    print(f"FAILED {len(report.errors)} error(s)")
    return 1


if __name__ == "__main__":
    # Hindi text in messages must print on Windows consoles that default to a legacy code page.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
