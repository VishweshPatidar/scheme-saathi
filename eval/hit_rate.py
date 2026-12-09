"""Measure how well search finds the right scheme, using the 60 golden questions.

Usage (repository root, rag-service running, e.g. `docker compose up -d rag-service`):
    rag-service\\.venv\\Scripts\\python eval\\hit_rate.py
    rag-service\\.venv\\Scripts\\python eval\\hit_rate.py --min-score 0.6 --k 5 --url http://localhost:8000

What the numbers mean (for questions that have a right answer):
    hit@1   the right scheme came first
    hit@5   the right scheme was somewhere in the top 5          <- the gate: >= 0.90 in Hindi AND in English
    MRR     average of 1/rank: first place = 1, second = 0.5, third = 0.33, not found = 0
And for the off-topic questions (passport, weather...):
    no-match  how many correctly got nothing back                  <- the gate: >= 5 of 6

It asks every question once with the minimum score switched off, so it sees every score. Then it works out,
locally, what each threshold would give. So one run (60 embedding requests) tunes RETRIEVAL_MIN_SCORE.
Exit code: 0 if the gate passes at --min-score, 1 if not, 2 if the service can't be reached.
"""

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
GATE_HIT = 0.90
GATE_NO_MATCH = 5
THRESHOLDS = [round(0.40 + 0.025 * i, 3) for i in range(17)]  # 0.40, 0.425 ... 0.80


@dataclass
class Row:
    """One golden question and what search returned for it, best scheme first."""

    id: str
    lang: str
    type: str
    question: str
    expected: list[str]
    ranked: list[tuple[str, float]]  # (scheme_id, best chunk score)

    @property
    def answerable(self) -> bool:
        return bool(self.expected)


# ---- scoring: pure functions, tested in eval/test_hit_rate.py ----

def kept(row: Row, threshold: float) -> list[tuple[str, float]]:
    """What the user would get at this threshold: everything, or nothing if the best score is too low."""
    return row.ranked if row.ranked and row.ranked[0][1] >= threshold else []


def rank_of_expected(row: Row, threshold: float, k: int) -> int | None:
    """1-based position of the first expected scheme in the top k, or None if it isn't there."""
    for position, (scheme_id, _) in enumerate(kept(row, threshold)[:k], start=1):
        if scheme_id in row.expected:
            return position
    return None


@dataclass
class Scores:
    questions: int
    hit1: float
    hitk: float
    mrr: float
    no_match_ok: int
    no_match_total: int


def score(rows: list[Row], threshold: float, k: int) -> Scores:
    answerable = [r for r in rows if r.answerable]
    ranks = [rank_of_expected(r, threshold, k) for r in answerable]
    n = len(answerable) or 1
    off_topic = [r for r in rows if not r.answerable]
    return Scores(
        questions=len(answerable),
        hit1=sum(1 for p in ranks if p == 1) / n,
        hitk=sum(1 for p in ranks if p is not None) / n,
        mrr=sum(1 / p for p in ranks if p is not None) / n,
        no_match_ok=sum(1 for r in off_topic if not kept(r, threshold)),
        no_match_total=len(off_topic),
    )


def gate_passes(rows: list[Row], threshold: float, k: int) -> bool:
    by_lang = [score([r for r in rows if r.lang == lang], threshold, k) for lang in ("hi", "en")]
    overall = score(rows, threshold, k)
    return all(s.hitk >= GATE_HIT for s in by_lang) and overall.no_match_ok >= min(GATE_NO_MATCH,
                                                                                    overall.no_match_total)


def best_threshold(rows: list[Row], k: int) -> float | None:
    """The highest threshold that still keeps hit@k >= 0.90 in both languages (more no-matches, same hits)."""
    good = [t for t in THRESHOLDS
            if all(score([r for r in rows if r.lang == lang], t, k).hitk >= GATE_HIT for lang in ("hi", "en"))]
    return max(good) if good else None


# ---- talking to the service ----

def ask(client: httpx.Client, item: dict, k: int) -> list[tuple[str, float]]:
    body = {"question": item["question"], "profile": item.get("profile"), "history": item.get("history", []),
            "top_k": k, "min_score": 0}
    for attempt in range(4):
        response = client.post("/retrieve", json=body)
        if response.status_code == 503 and attempt < 3:
            time.sleep(15)  # the service's per-minute budget is busy; wait and try again
            continue
        response.raise_for_status()
        break
    data = response.json()
    best: dict[str, float] = {}
    for chunk in data["retrieved"]:
        best[chunk["scheme_id"]] = max(best.get(chunk["scheme_id"], float("-inf")), chunk["score"])
    # sources are already in rank order (ref 1 = best)
    return [(s["scheme_id"], best[s["scheme_id"]]) for s in data["sources"]]


def fmt(s: Scores) -> str:
    return f"n={s.questions:<3} hit@1={s.hit1:.2f}  hit@k={s.hitk:.2f}  MRR={s.mrr:.2f}"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Retrieval hit-rate on the golden set.")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--golden", default=str(ROOT / "eval" / "golden.jsonl"))
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--min-score", type=float, default=0.69, help="the RETRIEVAL_MIN_SCORE to judge")
    args = parser.parse_args(argv)

    items = [json.loads(line) for line in Path(args.golden).read_text(encoding="utf-8").splitlines() if line.strip()]
    rows: list[Row] = []
    try:
        with httpx.Client(base_url=args.url, timeout=60) as client:
            for n, item in enumerate(items, start=1):
                print(f"\rasking {n}/{len(items)}", end="", flush=True)
                rows.append(Row(item["id"], item["lang"], item["type"], item["question"],
                                item["expected_scheme_ids"], ask(client, item, args.k)))
    except httpx.HTTPError as e:
        print(f"\nERROR could not use the service at {args.url}: {type(e).__name__}: {e}")
        return 2
    print()

    t, k = args.min_score, args.k
    print(f"\n== Results at min_score={t}, k={k} ==")
    print(f"all         {fmt(score(rows, t, k))}")
    for lang in ("hi", "en"):
        print(f"{lang}          {fmt(score([r for r in rows if r.lang == lang], t, k))}")
    for qtype in ("lookup", "discovery", "eligibility", "followup"):
        print(f"{qtype:<12}{fmt(score([r for r in rows if r.type == qtype], t, k))}")
    overall = score(rows, t, k)
    print(f"no-match {overall.no_match_ok} of {overall.no_match_total} off-topic questions got nothing back")

    print("\n== Threshold table (what each RETRIEVAL_MIN_SCORE would give) ==")
    print("min_score  hit@k hi  hit@k en  no-match")
    for threshold in THRESHOLDS:
        hi = score([r for r in rows if r.lang == "hi"], threshold, k)
        en = score([r for r in rows if r.lang == "en"], threshold, k)
        mark = "  <- passes gate" if gate_passes(rows, threshold, k) else ""
        print(f"{threshold:<9}  {hi.hitk:<8.2f}  {en.hitk:<8.2f}  "
              f"{score(rows, threshold, k).no_match_ok}/{overall.no_match_total}{mark}")
    suggestion = best_threshold(rows, k)
    print(f"Highest threshold keeping hit@{k} >= {GATE_HIT} in both languages: {suggestion}")

    print("\n== Misses and off-topic scores (at min_score=%s) ==" % t)
    for r in rows:
        top = ", ".join(f"{sid} {sc:.3f}" for sid, sc in r.ranked[:3])
        if r.answerable and rank_of_expected(r, t, k) is None:
            print(f"MISS {r.id} {r.lang} {r.type:<11} expected {r.expected} | got {top} | {r.question[:70]}")
        elif not r.answerable:
            status = "ok (nothing)" if not kept(r, t) else "WRONG (returned schemes)"
            print(f"OFF  {r.id} {r.lang} {status:<24} best {top.split(',')[0] if top else '-'} | {r.question[:60]}")

    out = ROOT / "eval" / "out"
    out.mkdir(exist_ok=True)
    path = out / f"hit_rate_{date.today().isoformat()}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "lang", "type", "expected", "rank", "top1", "top1_score", "top2", "top3", "question"])
        for r in rows:
            writer.writerow([r.id, r.lang, r.type, " ".join(r.expected), rank_of_expected(r, t, k) or "",
                             r.ranked[0][0] if r.ranked else "", f"{r.ranked[0][1]:.4f}" if r.ranked else "",
                             r.ranked[1][0] if len(r.ranked) > 1 else "", r.ranked[2][0] if len(r.ranked) > 2 else "",
                             r.question])
    print(f"\nSaved {path.relative_to(ROOT)}")

    passed = gate_passes(rows, t, k)
    print("GATE PASSED" if passed else "GATE NOT PASSED")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
