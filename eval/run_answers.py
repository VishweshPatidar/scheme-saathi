"""Measure answer quality on the 60 golden questions: automatic checks now, your scores after.

Step 1, ask (repository root, rag-service running):
    rag-service\\.venv\\Scripts\\python eval\\run_answers.py
    rag-service\\.venv\\Scripts\\python eval\\run_answers.py --ids g001,g017      (re-ask only a few)
  Sends every golden question to POST /ask and writes eval/out/answers-YYYYMMDD.csv with the automatic checks
  and empty columns for your scores. Uses about 54 model calls (of 500 a day) and takes about 6-8 minutes.

Step 2, score: open the CSV in Excel, fill in correctness, groundedness and fluency (0-2, see eval/RUBRIC.md)
  for every answered row, save it as "CSV UTF-8".

Step 3, check the gate:
    rag-service\\.venv\\Scripts\\python eval\\run_answers.py --score eval\\out\\answers-20261210.csv
  Gate (docs: eval/RUBRIC.md): no answered row with correctness 0, average >= 1.6 on each score, and every
  off-topic question answered "no_match".

Exit codes: ask mode 0 = done, 2 = service unreachable. Score mode 0 = gate passed, 1 = not passed or incomplete.
"""

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
GATE_AVERAGE = 1.6
SCORE_COLUMNS = ("correctness", "groundedness", "fluency")

_URL = re.compile(r"https?://[^\s)\"'<>]+")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DIGIT_COMMA = re.compile(r"(?<=\d),(?=\d)")


# ---- automatic checks (pure functions, tested in eval/test_run_answers.py) ----

def normalize(text: str) -> str:
    """Lowercase, Devanagari digits to 0-9, and "6,000" -> "6000", so must_include matches either way."""
    return _DIGIT_COMMA.sub("", text.translate(_DEVANAGARI_DIGITS).lower())


def missing_terms(answer: str, terms: list[str]) -> list[str]:
    """must_include terms not found. Only a hint: a Hindi answer may say "आधार" where the golden item says
    "Aadhaar", which is right. Your correctness score decides."""
    text = normalize(answer)
    return [t for t in terms if normalize(t) not in text]


def found_terms(answer: str, terms: list[str]) -> list[str]:
    text = normalize(answer)
    return [t for t in terms if normalize(t) in text]


def devanagari_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum("ऀ" <= c <= "ॿ" for c in letters) / len(letters) if letters else 0.0


def language_ok(answer: str | None, reply_lang: str, expected_lang: str) -> bool:
    """The service chose the expected language, and the answer is written in it (same limits as rag-service)."""
    if reply_lang != expected_lang:
        return False
    if not answer:
        return True
    share = devanagari_share(answer)
    return share >= 0.5 if expected_lang == "hi" else share <= 0.3


def sources_ok(status: str, cited: list[str], expected: list[str]) -> bool:
    """Answered: at least one source, and every cited scheme is one the golden item expects.
    No match: no sources at all (nothing to link to)."""
    if status == "no_match":
        return not cited
    return bool(cited) and set(cited) <= set(expected)


def bad_urls(answer: str | None, source_urls: list[str], allowed: set[str]) -> list[str]:
    """Links that are not in any data/schemes/*.json file. Should always be empty: rag-service strips links from
    answers and takes source links from the data."""
    found = _URL.findall(answer or "") + list(source_urls)
    return [u for u in found if u.rstrip(".,;") not in allowed]


def allowed_urls(folder: Path) -> set[str]:
    urls: set[str] = set()
    for path in folder.glob("*.json"):
        if path.name.startswith("_"):
            continue  # drafts are not verified data
        data = json.loads(path.read_text(encoding="utf-8"))
        urls.update(s["url"] for s in data.get("sources", []))
        if data.get("enrolment", {}).get("source_url"):
            urls.add(data["enrolment"]["source_url"])
    return urls


@dataclass
class Checked:
    status_ok: bool
    lang_ok: bool
    sources_ok: bool
    bad_urls: list[str]
    missing: list[str]
    forbidden: list[str]

    @property
    def auto_ok(self) -> bool:
        """The hard automatic checks. must_include is left out on purpose (it is only a hint)."""
        return self.status_ok and self.lang_ok and self.sources_ok and not self.bad_urls and not self.forbidden


def check(item: dict, reply: dict, allowed: set[str]) -> Checked:
    answer = reply.get("answer") or ""
    cited = [s["scheme_id"] for s in reply.get("sources", [])]
    answered = reply["status"] == "answered"
    return Checked(
        status_ok=reply["status"] == item["expected_status"],
        lang_ok=language_ok(reply.get("answer"), reply.get("lang", ""), item["lang"]),
        sources_ok=sources_ok(reply["status"], cited, item["expected_scheme_ids"]),
        bad_urls=bad_urls(reply.get("answer"), [s["url"] for s in reply.get("sources", [])], allowed),
        missing=missing_terms(answer, item.get("must_include", [])) if answered else [],
        forbidden=found_terms(answer, item.get("must_not_include", [])) if answered else [],
    )


# ---- step 3: the gate on your filled-in scores ----

@dataclass
class GateResult:
    scored: int = 0
    averages: dict[str, float] = field(default_factory=dict)
    missing_scores: list[str] = field(default_factory=list)  # ids of answered rows without all three scores
    bad_scores: list[str] = field(default_factory=list)      # ids with a value that is not 0, 1 or 2
    factual_errors: list[str] = field(default_factory=list)  # ids with correctness 0
    off_topic_wrong: list[str] = field(default_factory=list)  # expected no_match, got something else
    unanswered: list[str] = field(default_factory=list)      # expected an answer, got none (reported, not gated)

    @property
    def complete(self) -> bool:
        return not self.missing_scores and not self.bad_scores

    @property
    def passed(self) -> bool:
        return (self.complete and self.scored > 0 and not self.factual_errors and not self.off_topic_wrong
                and all(self.averages[c] >= GATE_AVERAGE for c in SCORE_COLUMNS))


def gate(rows: list[dict]) -> GateResult:
    result = GateResult()
    totals = {c: 0 for c in SCORE_COLUMNS}
    for row in rows:
        if row["expected_status"] == "no_match":
            if row["status"] != "no_match":
                result.off_topic_wrong.append(row["id"])
            continue
        if row["status"] != "answered":
            result.unanswered.append(row["id"])
            continue
        values = [row.get(c, "").strip() for c in SCORE_COLUMNS]
        if any(v == "" for v in values):
            result.missing_scores.append(row["id"])
            continue
        if any(v not in ("0", "1", "2") for v in values):
            result.bad_scores.append(row["id"])
            continue
        result.scored += 1
        for c, v in zip(SCORE_COLUMNS, values):
            totals[c] += int(v)
        if values[0] == "0":
            result.factual_errors.append(row["id"])
    result.averages = {c: (totals[c] / result.scored if result.scored else 0.0) for c in SCORE_COLUMNS}
    return result


def read_csv(path: Path) -> list[dict]:
    """Excel may save as UTF-8 (with a BOM) or as the old Windows encoding; the score columns survive both."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="cp1252", errors="replace")
    return list(csv.DictReader(text.splitlines()))


def score_main(path: Path) -> int:
    rows = read_csv(path)
    r = gate(rows)
    print(f"Scored {r.scored} answered rows from {path.name}")
    for c in SCORE_COLUMNS:
        mark = "ok" if r.averages[c] >= GATE_AVERAGE else f"below {GATE_AVERAGE}"
        print(f"  {c:<13} average {r.averages[c]:.2f}  ({mark})")
    if r.missing_scores:
        print(f"Not scored yet ({len(r.missing_scores)}): {', '.join(r.missing_scores)}")
    if r.bad_scores:
        print(f"Scores must be 0, 1 or 2: {', '.join(r.bad_scores)}")
    print(f"Factual errors (correctness 0): {', '.join(r.factual_errors) or 'none'}")
    print(f"Off-topic questions that did not get no_match: {', '.join(r.off_topic_wrong) or 'none'}")
    if r.unanswered:
        print(f"Note: expected an answer but got none ({len(r.unanswered)}): {', '.join(r.unanswered)}")
    if not r.complete:
        print("GATE NOT PASSED (scoring incomplete)")
        return 1
    print("GATE PASSED" if r.passed else "GATE NOT PASSED")
    return 0 if r.passed else 1


# ---- step 1: asking ----

def ask(client: httpx.Client, item: dict) -> dict:
    body = {"question": item["question"], "lang": item["lang"], "profile": item.get("profile"),
            "history": item.get("history", [])}
    for attempt in range(4):
        response = client.post("/ask", json=body)
        if response.status_code == 503 and attempt < 3:
            time.sleep(15)  # the embedding budget is busy; wait and try again
            continue
        response.raise_for_status()
        return response.json()
    raise AssertionError("unreachable")


def output_path(folder: Path, partial: bool) -> Path:
    """Never overwrite an earlier file: you may be halfway through scoring it."""
    base = f"answers-{date.today():%Y%m%d}" + ("-partial" if partial else "")
    path, n = folder / f"{base}.csv", 2
    while path.exists():
        path, n = folder / f"{base}-{n}.csv", n + 1
    return path


COLUMNS = ["id", "lang", "type", "question", "answer", "cited_schemes", "expected_schemes", "status",
           "expected_status", "auto_ok", "status_ok", "lang_ok", "sources_ok", "bad_urls", "must_include_missing",
           "must_not_include_found", "warnings", "total_ms", *SCORE_COLUMNS, "reviewer_notes"]


def ask_main(args) -> int:
    items = [json.loads(line) for line in Path(args.golden).read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",")}
        items = [i for i in items if i["id"] in wanted]
    allowed = allowed_urls(ROOT / "data" / "schemes")
    out_rows: list[dict] = []
    try:
        with httpx.Client(base_url=args.url, timeout=90) as client:
            for n, item in enumerate(items, start=1):
                started = time.monotonic()
                print(f"\rasking {n}/{len(items)} {item['id']}", end="", flush=True)
                reply = ask(client, item)
                c = check(item, reply, allowed)
                out_rows.append({
                    "id": item["id"], "lang": item["lang"], "type": item["type"], "question": item["question"],
                    "answer": reply.get("answer") or "",
                    "cited_schemes": " ".join(s["scheme_id"] for s in reply.get("sources", [])),
                    "expected_schemes": " ".join(item["expected_scheme_ids"]),
                    "status": reply["status"], "expected_status": item["expected_status"],
                    "auto_ok": yn(c.auto_ok), "status_ok": yn(c.status_ok), "lang_ok": yn(c.lang_ok),
                    "sources_ok": yn(c.sources_ok), "bad_urls": " ".join(c.bad_urls),
                    "must_include_missing": " | ".join(c.missing), "must_not_include_found": " | ".join(c.forbidden),
                    "warnings": " ".join(reply.get("grounding_warnings", [])),
                    "total_ms": reply.get("timings_ms", {}).get("total", ""),
                    **{col: "" for col in SCORE_COLUMNS}, "reviewer_notes": "",
                })
                # rag-service allows 12 model calls a minute; going faster would turn answers "degraded".
                if n < len(items):
                    time.sleep(max(0.0, args.delay - (time.monotonic() - started)))
    except httpx.HTTPError as e:
        print(f"\nERROR could not use the service at {args.url}: {type(e).__name__}: {e}")
        return 2
    print()

    folder = ROOT / "eval" / "out"
    folder.mkdir(exist_ok=True)
    path = output_path(folder, partial=bool(args.ids))
    # utf-8-sig adds a BOM, the marker Excel needs to show Hindi correctly.
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(out_rows)
    summarize(out_rows)
    print(f"\nSaved {path.relative_to(ROOT)}. Next: score it (eval/RUBRIC.md), then run with --score {path.name}")
    return 0


def yn(value: bool) -> str:
    return "y" if value else "n"


def summarize(rows: list[dict]) -> None:
    print("\n== Automatic checks ==")
    for lang in ("hi", "en"):
        part = [r for r in rows if r["lang"] == lang]
        if part:
            count = {k: sum(r[k] == "y" for r in part) for k in ("auto_ok", "status_ok", "lang_ok", "sources_ok")}
            print(f"{lang}: {len(part)} questions | all ok {count['auto_ok']} | status {count['status_ok']} | "
                  f"language {count['lang_ok']} | sources {count['sources_ok']} | "
                  f"must_include hints {sum(bool(r['must_include_missing']) for r in part)}")
    statuses: dict[str, int] = {}
    for r in rows:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    print("statuses: " + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    times = sorted(int(r["total_ms"]) for r in rows if str(r["total_ms"]).isdigit())
    if times:
        print(f"time per answer: median {times[len(times) // 2] / 1000:.1f} s, slowest {times[-1] / 1000:.1f} s")
    print("\n== Rows to look at closely ==")
    for r in rows:
        notes = []
        if r["status_ok"] == "n":
            notes.append(f"status {r['status']} (expected {r['expected_status']})")
        if r["lang_ok"] == "n":
            notes.append("language wrong")
        if r["sources_ok"] == "n":
            notes.append(f"sources {r['cited_schemes'] or '-'} (expected {r['expected_schemes'] or 'none'})")
        if r["bad_urls"]:
            notes.append(f"links not in data: {r['bad_urls']}")
        if r["must_not_include_found"]:
            notes.append(f"contains forbidden: {r['must_not_include_found']}")
        if r["must_include_missing"]:
            notes.append(f"missing (hint): {r['must_include_missing']}")
        if r["warnings"]:
            notes.append(f"warnings: {r['warnings']}")
        if notes:
            print(f"{r['id']} {r['lang']} {r['type']:<11} " + "; ".join(notes))


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Golden-set answer eval: ask, then score.")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--golden", default=str(ROOT / "eval" / "golden.jsonl"))
    parser.add_argument("--ids", help="comma-separated golden ids to ask, e.g. g001,g017")
    parser.add_argument("--delay", type=float, default=6.0, help="seconds between questions (rate limit)")
    parser.add_argument("--score", type=Path, help="a filled-in answers CSV: check the gate instead of asking")
    args = parser.parse_args(argv)
    return score_main(args.score) if args.score else ask_main(args)


if __name__ == "__main__":
    sys.exit(main())
