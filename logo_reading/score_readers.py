"""Score raw reader outputs, alone or joined, on the checked logos and the open failure corpus.

    python -m logo_reading.score_readers CHECKED_CSV CORPUS readers/q8vl.jsonl readers/q8vl.jsonl+readers/q35_9b.jsonl

Files joined with + are scored as one reader that gives all their readings. "Exact" and
"close" are as in logo_reading.evaluate. Held-out rows are skipped, so they stay unseen.
A joined reader gives more readings and so has more chances to be right: check the
false trips with logo_reading.alarm before preferring it.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from logo_reading.evaluate import closeness

LISTED = ("brazil-refusals", "us-logo-decisions", "logo-disputes")


def rows(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def truth(checked: str, corpus: Path) -> dict[tuple[str, str, str], list[str]]:
    names = {}
    with open(checked, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            english = [n for n in r["name"].split(";") if n]
            indian = [n for n in r["indian_script_name"].split(";") if n]
            if english and r["group"] != "extra Indian-script":
                names["checked", r["application"], "checked: English, " + r["group"]] = english
            if indian:
                names["checked", r["application"], "checked: Indian script"] = indian
    keys = {k["id"]: k["name_in_picture"] for k in rows(corpus / "keys.jsonl")}
    sources = {c["case_id"]: c["source"] for c in rows(corpus / "cases.jsonl")}
    source = {p[side]: sources[p["case_id"]] for p in rows(corpus / "pairs.jsonl") for side in ("client_id", "application_id")}
    for m in rows(corpus / "marks.jsonl"):
        name = m["text"] or keys[m["id"]]
        if m["image"] and name and source.get(m["id"]) in LISTED:
            names["open", m["id"], "corpus: " + source[m["id"]]] = [name]
    return names


def texts(answer) -> list[str]:
    """Every line read, then all of them run together, for names spread over several lines."""
    if isinstance(answer, dict):
        lines = [answer["name"], answer["latin"], *answer["all_text"]]
    else:
        lines = [line for line in (answer or "").splitlines() if line.strip()]
    return lines[:20] + [" ".join(lines)]


def main(checked: str, corpus: str, *readers: str) -> None:
    names = truth(checked, Path(corpus) / "open")
    for reader in readers:
        said = defaultdict(list)
        for file in reader.split("+"):
            for r in rows(file):
                if r["set"] != "heldout":
                    said[r["set"], r["id"]] += texts(r["out"])
        groups = defaultdict(list)
        for (name, mark, group), accepted in names.items():
            groups[group].append(max(closeness(n, said[name, mark]) for n in accepted))
        print("+".join(Path(f).stem for f in reader.split("+")))
        for group, scores in sorted(groups.items()):
            exact, close = sum(s >= 1 for s in scores), sum(s >= 0.8 for s in scores)
            print(f"  {group:38} {len(scores):4} names, exact {exact / len(scores):.0%}, close {close / len(scores):.0%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
