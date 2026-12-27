"""Alarms that compare names read from logos. Strict: each trips only on a very close name.

    python -m logo_reading.alarm CORPUS NAMES_FOLDER WEEK_MARKS OUT_FOLDER [--part open]

    logoread-same    a brand name on one side equals one on the other, ignoring spaces,
                     case and punctuation; or equals a whole other line on the logo
    logoread-near    both names have 5 letters or more and at least 85% of them agree
    logoread-glance  the names are equal only after swapping letters that pass for
                     each other, as in WQVV and WOW

Every picture must have been read. A picture with no reading, a failed one, or one marked
as having text but no names stops the run, unless its id is given to --allow-unread. Pairs with such
a picture that do not trip are written as na, with the reason.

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


def check_read(pictures: list[str], read: dict[str, dict], allowed: set[str]) -> set[str]:
    """The allowed pictures that were not read. Stops at any other, since its pairs would look judged."""
    unread = []
    for mark in pictures:
        reading = read.get(mark)
        if reading is None or reading["status"] == "failed" or (reading["status"] == "text") != bool(reading["names"]):
            unread.append(mark)
    refused = sorted(set(unread) - allowed)
    if refused:
        raise SystemExit(f"{len(refused)} pictures have no usable reading, for example {', '.join(refused[:5])}. Nothing was written.")
    return set(unread)


def name_sets(mark: dict, reading: dict | None, client: bool = False) -> tuple[set[str], set[str]]:
    """(brand names, other lines) as bare letters. The typed name counts as a brand name.
    A second name is a guess, so on a client's own logo it is only another line."""
    brand, other = {key(mark["text"] or "")}, set()
    for text, role in zip((reading or {}).get("names", []), (reading or {}).get("role", [])):
        (other if role == "other" or client and role == "second" else brand).add(key(text))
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
    parser.add_argument("--allow-unread", nargs="+", default=[], metavar="ID", help="pictures known to be unread")
    a = parser.parse_args()

    marks = {m["id"]: m for m in rows(a.corpus / a.part / "marks.jsonl")}
    read = {r["id"]: r for r in rows(a.names / f"names-{a.part}.jsonl")}
    week_read = {r["id"]: r for r in rows(a.names / "names-week.jsonl")}
    week_marks = rows(a.week)
    folders = [a.corpus / d / f"clients-{a.part}.jsonl" for d in ("background", "background-copy")]
    clients = rows(next(p for p in folders if p.exists()))
    corrected = a.corpus / "background" / "clients-corrected.jsonl"
    if a.part == "open" and corrected.exists():
        clients += rows(corrected)
    allowed = set(a.allow_unread)
    unread = check_read([i for i, m in marks.items() if m["image"]], read, allowed)
    check_read([Path(c["image"]).stem for c in clients if c["image"]], read, allowed)
    check_read([m["id"] for m in week_marks if m["image"]], week_read, allowed)
    a.out.mkdir(parents=True, exist_ok=True)

    as_client = {i: name_sets(m, read.get(i), client=True) for i, m in marks.items()}
    as_application = {i: name_sets(m, read.get(i)) for i, m in marks.items()}
    with open(a.out / f"{a.part}-pairs.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["pair_id", "alarm", "tripped", "score", "reason"])
        for pair in rows(a.corpus / a.part / "pairs.jsonl"):
            c, d = pair["client_id"], pair["application_id"]
            if marks[c]["image"] or marks[d]["image"]:
                result = judge(as_client[c], as_application[d])
                missing = ", ".join(sorted({c, d} & unread))
                for n in ALARMS:
                    if n in result or not missing:
                        out.writerow([pair["pair_id"], n, int(n in result), round(result.get(n, 0), 3), ""])
                    else:
                        out.writerow([pair["pair_id"], n, "na", "", f"picture not read: {missing}"])

    week = [(m, name_sets(m, week_read.get(m["id"]))) for m in week_marks]
    with open(a.out / f"{a.part}-week.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["client_id", "application_id", "alarm", "score"])
        for client in clients:
            # a background picture is a corpus picture, so its reading is already there
            mine = name_sets(client, read.get(Path(client["image"]).stem) if client["image"] else None, client=True)
            for mark, theirs in week:
                if client["image"] or mark["image"]:
                    for alarm, score in judge(mine, theirs).items():
                        out.writerow([client["id"], mark["id"], alarm, round(score, 3)])


if __name__ == "__main__":
    main()
