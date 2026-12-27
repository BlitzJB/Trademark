"""Score the names that are passed on to the name alarms, on the checked logos.

    python -m logo_reading.combine names-checked.jsonl checked readers/...
    python -m logo_reading.score_names CHECKED_CSV names-checked.jsonl

Only main, indic and second names count, each on its own. That is stricter than
logo_reading.score_readers, which counts any line and lines run together.
"""

import csv
import json
import sys
from collections import defaultdict

from logo_reading.reader import key

PASSED = ("main", "indic", "second")


def measure(accepted: list[str], names: list[str]) -> tuple[bool, bool, bool]:
    """(a name contains the right one, a name equals it, the first name equals it)"""
    wanted, given = {key(n) for n in accepted}, [key(n) for n in names]
    return any(w in g for w in wanted for g in given), bool(wanted & set(given)), given[:1] != [] and given[0] in wanted


def main(checked: str, names: str) -> None:
    with open(names, encoding="utf-8") as f:
        passed = {r["id"]: [n for n, role in zip(r["names"], r["role"]) if role in PASSED] for r in map(json.loads, f)}
    groups = defaultdict(list)
    with open(checked, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            english = [n for n in row["name"].split(";") if n]
            indian = [n for n in row["indian_script_name"].split(";") if n]
            if english and row["group"] != "extra Indian-script":
                groups[row["group"]].append(measure(english, passed[row["application"]]))
            if indian:
                groups["Indian script"].append(measure(indian, passed[row["application"]]))
    for group, results in groups.items():
        shares = [sum(column) / len(results) for column in zip(*results)]
        print(f"{group:15} {len(results):4} names, contained {shares[0]:.0%}, equal {shares[1]:.0%}, first equal {shares[2]:.0%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
