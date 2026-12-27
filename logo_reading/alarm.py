"""Alarms that compare names read from logos. Strict: each trips only on a very close name.

    python -m logo_reading.alarm CORPUS NAMES_FOLDER WEEK_MARKS OUT_FOLDER [--part open]

    logoread-same    a brand name on one side equals one on the other, ignoring spaces,
                     case and punctuation; or equals a whole other line on the logo
    logoread-near    both names have 5 letters or more and at least 85% of them agree
    logoread-glance  the names are equal only after swapping letters that pass for
                     each other, as in WQVV and WOW

Only pairs with a picture on at least one side are judged; typed pairs belong to the name alarms.
"""

import argparse
import csv
import json
from pathlib import Path

from rapidfuzz.distance import Levenshtein

from logo_reading.reader import at_a_glance, key

NEAR = 0.85
ALARMS = ("logoread-same", "logoread-near", "logoread-glance")


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def name_sets(mark: dict, reading: dict | None) -> tuple[set[str], set[str]]:
    """(brand names, other lines) as bare letters. The typed name counts as a brand name."""
    brand, other = {key(mark["text"] or "")}, set()
    for text, role in zip((reading or {}).get("names", []), (reading or {}).get("role", [])):
        (other if role == "other" else brand).add(key(text))
    return {k for k in brand if len(k) >= 2}, {k for k in other if len(k) >= 4}


def judge(client: tuple[set, set], application: tuple[set, set]) -> dict[str, float]:
    """Score per alarm, 1.0 for an exact match; an alarm that does not trip is left out."""
    (a, a_other), (b, b_other) = client, application
    tripped = {}
    if a & b or a & b_other or b & a_other:
        tripped["logoread-same"] = 1.0
    best = max((Levenshtein.normalized_similarity(x, y) for x in a if len(x) >= 5 for y in b if len(y) >= 5), default=0)
    if NEAR <= best < 1:
        tripped["logoread-near"] = best
    folded = ({at_a_glance(x) or x for x in a}, {at_a_glance(x) or x for x in b})
    if not a & b and any(len(x) >= 3 for x in folded[0] & folded[1]):
        tripped["logoread-glance"] = 1.0
    return tripped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("corpus", "names", "week", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--part", default="open", choices=("open", "heldout"))
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    marks = {m["id"]: m for m in rows(a.corpus / a.part / "marks.jsonl")}
    read = {r["id"]: r for r in rows(a.names / f"names-{a.part}.jsonl")}
    sets = {i: name_sets(m, read.get(i)) for i, m in marks.items()}
    with open(a.out / f"{a.part}-pairs.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["pair_id", "alarm", "tripped", "score"])
        for pair in rows(a.corpus / a.part / "pairs.jsonl"):
            c, d = pair["client_id"], pair["application_id"]
            if marks[c]["image"] or marks[d]["image"]:
                result = judge(sets[c], sets[d])
                out.writerows([pair["pair_id"], n, int(n in result), round(result.get(n, 0), 3)] for n in ALARMS)

    week_read = {r["id"]: r for r in rows(a.names / "names-week.jsonl")}
    week = [(m, name_sets(m, week_read.get(m["id"]))) for m in rows(a.week)]
    clients = next(p for p in (a.corpus / d / f"clients-{a.part}.jsonl" for d in ("background", "background-copy")) if p.exists())
    with open(a.out / f"{a.part}-week.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["client_id", "application_id", "alarm", "score"])
        for client in rows(clients):
            # a background picture is a corpus picture, so its reading is already there
            mine = name_sets(client, read.get(Path(client["image"]).stem) if client["image"] else None)
            for mark, theirs in week:
                if client["image"] or mark["image"]:
                    for alarm, score in judge(mine, theirs).items():
                        out.writerow([client["id"], mark["id"], alarm, round(score, 3)])


if __name__ == "__main__":
    main()
