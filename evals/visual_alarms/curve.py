"""How recall and agent load move as the cut-offs tighten. Open part only.

    python -m evals.visual_alarms.curve [folder of other threads' results ...]
"""
import csv
import sys
from pathlib import Path

from .alarms import run
from .common import CORPUS, jsonl
from .scores import Data


def main(folders):
    data = Data("open")
    cases, case_of = {c["case_id"]: c for c in jsonl(CORPUS / "open/cases.jsonl")}, {p["pair_id"]: p["case_id"] for p in data.pairs}
    real = {c for c, v in cases.items() if v["kind"] == "conflict" and not v["constructed"]}
    seen = {c for c in real if cases[c]["has_pictures"] != "none"}
    harmless = {c for c, v in cases.items() if v["kind"] == "harmless"}
    other, other_week = set(), set()
    for path in (p for f in folders for p in Path(f).rglob("*.csv")):
        for row in csv.DictReader(open(path, encoding="utf-8-sig")):
            if row.get("pair_id") and row["tripped"].strip().lower() in ("1", "true", "yes", "1.0"):
                other.add(case_of[row["pair_id"]])
            elif row.get("client_id") and row.get("application_id") and "pair_id" not in row:
                other_week.add((data.brand[row["client_id"]], row["application_id"]))
    clients = len(set(data.brand.values()))
    print(f"real conflicts {len(real)}, with a picture {len(seen)}, harmless {len(harmless)}, clients {clients}")
    print("strictness | real | with a picture | harmless | trips per client a week | 100 clients | 1,000 clients | real with the other alarms | trips with them")
    for strictness in (0.05, 0.1, 0.25, 0.5, 1, 2):
        pairs, week, _ = run(data, strictness)
        got = {case_of[p] for (p, _), v in pairs.items() if v > 0}
        load = {(data.brand[c], a) for c, a, _ in week}
        each = len(load) / clients
        print(strictness, len(got & real), len(got & seen), len(got & harmless), f"{each:.1f}", round(100 * each), round(1000 * each),
              len((got | other) & real), f"{len(load | other_week) / clients:.1f}", sep=" | ")


if __name__ == "__main__":
    main(sys.argv[1:])
