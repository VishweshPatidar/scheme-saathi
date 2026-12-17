"""Writes the website's data files in src/data: demo.json (recorded bot answers), schemes.json (the scheme list)
and how.json (the "How it works" example).

Answers are copied word for word from a reviewed eval run; names, links and dates come from data/schemes.
Run it again after scheme data or the recorded answers change (from the repository root):
    python website/tools/export_data.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANSWERS = ROOT / "eval" / "out" / "answers-20261212-v3.2.csv"
SCHEMES = ROOT / "data" / "schemes"
OUT = ROOT / "website" / "src" / "data"

# Shown in this order. The last one of each language is a question the bot has no verified data for.
QUESTIONS = ["g001", "g018", "g045", "g039", "g002", "g015", "g046", "g060"]
HOW_IT_WORKS = "g046"

# A scheme is listed once, under the first of its categories found here.
GROUPS = [
    ("Farming", {"agriculture"}),
    ("Pension", {"pension"}),
    ("Health and motherhood", {"health"}),
    ("Life and accident insurance", {"insurance"}),
    ("Home and cooking gas", {"housing", "energy"}),
    ("Work and business", {"business", "employment"}),
    ("Banking and savings", {"banking", "savings"}),
]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def source(ref: int, scheme_id: str, lang: str) -> dict:
    scheme = load(SCHEMES / f"{scheme_id}.json")
    if scheme.get("enrolment"):
        sys.exit(f"ERROR {scheme_id}: has an enrolment notice, which the website chat does not show yet")
    return {"ref": ref, "schemeId": scheme_id, "name": scheme["name"][lang],
            "url": scheme["sources"][0]["url"], "verified": scheme["last_verified"]}


def item(row: dict) -> dict:
    out = {"id": row["id"], "lang": row["lang"], "status": row["status"], "question": row["question"].strip()}
    if row["status"] == "no_match":
        return out
    scores = (row["correctness"], row["groundedness"], row["fluency"])
    if row["status"] != "answered" or scores != ("2", "2", "2"):
        sys.exit(f"ERROR {row['id']}: only answers reviewed as 2/2/2 may be shown, this is {row['status']} {scores}")
    schemes = row["cited_schemes"].split()
    if len(schemes) != 1:
        sys.exit(f"ERROR {row['id']}: expected one cited scheme, found {schemes}")
    return out | {"answer": row["answer"].strip(), "sources": [source(1, schemes[0], row["lang"])]}


def scheme_groups() -> list[dict]:
    groups = [{"title": title, "schemes": []} for title, _ in GROUPS]
    for path in sorted(SCHEMES.glob("*.json")):
        if path.name.startswith("_"):  # template and unverified drafts
            continue
        scheme = load(path)
        place = next((i for i, (_, cats) in enumerate(GROUPS) if cats & set(scheme["categories"])), None)
        if place is None:
            sys.exit(f"ERROR {path.name}: no group for categories {scheme['categories']}")
        groups[place]["schemes"].append({
            "id": scheme["id"], "name": scheme["name"], "url": scheme["sources"][0]["url"],
            "verified": scheme["last_verified"], "enrolmentNotice": bool(scheme.get("enrolment"))})
    return groups


def how_it_works(answer: dict) -> dict:
    """The question, the line of scheme data it is answered from (first line of "benefits"), and the answer."""
    scheme_id = answer["sources"][0]["schemeId"]
    line = load(SCHEMES / f"{scheme_id}.json")["sections"]["benefits"].split("\n")[0]
    return {"answerId": answer["id"], "dataLine": line}


def write(name: str, data) -> None:
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    with ANSWERS.open(encoding="utf-8-sig", newline="") as f:
        rows = {row["id"]: row for row in csv.DictReader(f)}
    items = [item(rows[i]) for i in QUESTIONS]
    groups = scheme_groups()
    write("demo.json", items)
    write("schemes.json", groups)
    write("how.json", how_it_works(next(i for i in items if i["id"] == HOW_IT_WORKS)))
    print(f"OK {len(items)} questions, {sum(len(g['schemes']) for g in groups)} schemes -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
