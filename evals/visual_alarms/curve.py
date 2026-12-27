"""How recall and agent load move as the cut-offs tighten. Open part only, on the first record of every case.

    python -m evals.visual_alarms.curve [folder of other threads' results ...]
"""
import csv
import sys
from pathlib import Path

from .alarms import run
from .scores import Data


def other_alarms(data, folders):
    """What the other threads' saved results caught and tripped: (cases, {(client brand, application)})."""
    case_of, cases, week = data.first_records(), set(), set()
    for path in (p for f in folders for p in Path(f).rglob("*.csv")):
        for row in csv.DictReader(open(path, encoding="utf-8-sig")):
            if row.get("pair_id") in case_of and row["tripped"].strip().lower() in ("1", "true", "yes", "1.0"):
                cases.add(case_of[row["pair_id"]])
            elif row.get("client_id") and row.get("application_id") and row["client_id"] in data.brand:
                week.add((data.brand[row["client_id"]], row["application_id"]))
    return cases, week


def main(folders):
    data = Data("open")
    cases, case_of, (other, other_week) = data.cases(), data.first_records(), other_alarms(data, folders)
    real = {c for c, v in cases.items() if v["kind"] == "conflict" and not v["constructed"]}
    seen = {c for c in real if cases[c]["has_pictures"] != "none"}
    harmless = {c for c, v in cases.items() if v["kind"] == "harmless"}
    logos = {data.brand[m.id] for m in data.watch if m.image and m.id in data.brand}
    words = set(data.brand.values()) - logos
    per = lambda load, group: f"{sum(b in group for b, _ in load) / len(group):.1f}"
    clients = len(set(data.brand.values()))
    print(f"real conflicts {len(real)}, with a picture {len(seen)}, harmless {len(harmless)}, clients {clients} ({len(logos)} with a logo)")
    print(f"with a picture and missed by the other alarms: {len(seen - other)}")
    print("strictness | real | with a picture | with a picture and missed by the others | harmless | trips per client a week | 100 clients | 1,000 clients | real with the other alarms | trips with them | clients with a logo | without")
    for strictness in (0.05, 0.1, 0.25, 0.5, 1, 2):
        pairs, week, _ = run(data, strictness)
        got = {case_of[p] for (p, _), v in pairs.items() if v > 0 and p in case_of}
        load = {(data.brand[c], a) for c, a, _ in week if c in data.brand}
        each = len(load) / clients
        print(strictness, len(got & real), len(got & seen), len(got & seen - other), len(got & harmless), f"{each:.1f}", round(100 * each), round(1000 * each),
              len((got | other) & real), f"{len(load | other_week) / clients:.1f}",
              per(load | other_week, logos), per(load | other_week, words), sep=" | ")


if __name__ == "__main__":
    main(sys.argv[1:])
