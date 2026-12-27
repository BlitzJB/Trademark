"""Keep the trips of a looser run only where both marks cover the same class of goods.

A US board lowered the bar in VITA / VISA LIGHTING and PINKCOW / RED BULL because the goods were identical: "less similarity is
required". So the alarms for a shared word, spelled or said alike, and the dictionary get a second, looser cut-off that counts
only between marks in the same class.

    python -m evals.same_goods LOOSE_RUN OUT --corpus DIR --week SUITE_DIR --classes evals/watch_brand_classes.json [--known FILE]

LOOSE_RUN is a folder written by evals.run_alarms or evals.filing_alarms with bigger budgets. Other alarms in it are ignored:
loosened too, they added 5 trips a client a week and caught nothing more. --known lists pairs whose goods the filing itself says
are the same, for records without classes ({pair_id: where it says so}). A pair with no class on a side and no such note is left out.
"""
import argparse
import csv
import json
from pathlib import Path

from .run_alarms import read

LOOSENED = {"meaning: dictionary", "main word: covered", "main word: inside, respelt", "sound: shared word", "sound: shared word, S for Z"}


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("loose", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    for name in ("--corpus", "--week", "--classes"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--known", type=Path)
    args = parser.parse_args()

    by_brand = {k.upper(): set(v) for k, v in json.loads(args.classes.read_text(encoding="utf-8")).items()}
    known = json.loads(args.known.read_text(encoding="utf-8")) if args.known else {}
    brand = {m["id"]: m["brand"].upper() for m in read(args.corpus / "background" / f"clients-{args.part}.jsonl")}
    classes = {str(m["id"]): set(map(int, m["classes"] or [])) for m in read(args.week / "marks.jsonl")}
    marks = {m["id"]: set(map(int, m["classes"] or [])) for m in read(args.corpus / args.part / "marks.jsonl")}
    same = {p["pair_id"] for p in read(args.corpus / args.part / "pairs.jsonl")
            if p["pair_id"] in known or marks[p["client_id"]] & marks[p["application_id"]]}

    args.out.mkdir(parents=True, exist_ok=True)
    keep = {"pairs.csv": lambda r: r["pair_id"] in same, "week.csv": lambda r: by_brand.get(brand[r["client_id"]], set()) & classes[r["application_id"]]}
    for name, wanted in keep.items():
        with open(args.out / name, "w", encoding="utf-8", newline="") as f:
            out = None
            for r in rows(args.loose / name):
                if r["alarm"] not in LOOSENED or not wanted(r):
                    continue
                out = out or csv.DictWriter(f, r.keys())
                if f.tell() == 0:
                    out.writeheader()
                out.writerow({**r, "alarm": "same goods, " + r["alarm"]})


if __name__ == "__main__":
    main()
