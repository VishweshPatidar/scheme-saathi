"""Check every scheme file in a folder before anything is loaded.

Usage (from the rag-service folder):
    python -m ingest.validate ..\\data\\schemes

Exit code 0 means every file is valid (warnings allowed); 1 means at least one error;
2 means the folder does not exist.
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from pydantic import ValidationError

from ingest.scheme_model import DEFAULT_DOMAIN_ALLOWLIST, Scheme

STALE_AFTER = timedelta(days=180)
# Enrolment can open or close at any time, so it gets a shorter re-check window.
ENROLMENT_STALE_AFTER = timedelta(days=90)


@dataclass
class Report:
    schemes: list[Scheme] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def scheme_files(folder: Path) -> list[Path]:
    """All *.json files, except those starting with '_' (such as _template.json)."""
    return sorted(p for p in folder.glob("*.json") if not p.name.startswith("_"))


def validate_file(path: Path, today: date, domain_allowlist: tuple[str, ...], report: Report) -> None:
    name = path.name
    try:
        # utf-8-sig also accepts files saved with a BOM, which some Windows editors add.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        report.errors.append(f"{name}: invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}")
        return
    except UnicodeDecodeError:
        report.errors.append(f"{name}: not UTF-8 text; save the file as UTF-8")
        return

    try:
        scheme = Scheme.model_validate(data, context={"domain_allowlist": domain_allowlist})
    except ValidationError as e:
        for err in e.errors():
            location = ".".join(str(part) for part in err["loc"]) or "(whole file)"
            # Only the message, never the input value, keeps the output short and readable.
            report.errors.append(f"{name}: {location}: {err['msg']}")
        return

    if scheme.id != path.stem:
        report.errors.append(f"{name}: id '{scheme.id}' must match the file name '{path.stem}'")
        return
    if scheme.last_verified > today:
        report.errors.append(f"{name}: last_verified {scheme.last_verified} is in the future")
        return
    if today - scheme.last_verified > STALE_AFTER:
        report.warnings.append(
            f"{name}: last_verified {scheme.last_verified} is more than "
            f"{STALE_AFTER.days} days old; re-check the official source"
        )
    if scheme.enrolment is not None:
        checked = scheme.enrolment.checked
        if checked > today:
            report.errors.append(f"{name}: enrolment.checked {checked} is in the future")
            return
        if today - checked > ENROLMENT_STALE_AFTER:
            report.warnings.append(
                f"{name}: enrolment.checked {checked} is more than "
                f"{ENROLMENT_STALE_AFTER.days} days old; re-check whether enrolment is open"
            )
    report.schemes.append(scheme)


def validate_folder(folder: Path, today: date | None = None,
                    domain_allowlist: tuple[str, ...] = DEFAULT_DOMAIN_ALLOWLIST) -> Report:
    report = Report()
    today = today or date.today()
    for path in scheme_files(folder):
        validate_file(path, today, domain_allowlist, report)
    return report


def allowlist_from_env() -> tuple[str, ...]:
    raw = os.environ.get("SOURCE_DOMAIN_ALLOWLIST", "")
    domains = tuple(d.strip().lower() for d in raw.split(",") if d.strip())
    return domains or DEFAULT_DOMAIN_ALLOWLIST


def main(argv: list[str] | None = None) -> int:
    # Print UTF-8 even when output is redirected to a file on Windows.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Validate scheme JSON files.")
    parser.add_argument("folder", nargs="?", default="../data/schemes", help="folder with <id>.json files")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"ERROR folder not found: {folder}")
        return 2

    report = validate_folder(folder, domain_allowlist=allowlist_from_env())
    for message in report.errors:
        print(f"ERROR {message}")
    for message in report.warnings:
        print(f"WARN  {message}")

    if not report.ok:
        print(f"FAILED {len(report.errors)} error(s)")
        return 1
    if not report.schemes:
        print("OK but no scheme files found (files starting with '_' are skipped)")
        return 0
    print(f"OK {len(report.schemes)} scheme(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
