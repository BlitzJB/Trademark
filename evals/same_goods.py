"""Keep the trips of a looser run only where both marks cover the same class of goods.

A US board lowered the bar in VITA / VISA LIGHTING and PINKCOW / RED BULL because the goods were identical: "less similarity is
required". So the alarms for a shared word, spelled or said alike, the dictionary, one lookalike alarm and one trained model get a
second, looser cut-off that counts only between marks in the same class.

    python -m evals.same_goods LOOSE_RUN OUT --corpus DIR --week SUITE_DIR --classes FILE...

LOOSE_RUN is a folder written by evals.run_alarms or evals.filing_alarms with bigger budgets. Other alarms in it are ignored.
--classes takes files of {"id", "classes"} rows, which win over the class in the records and must not come from whoever tunes
the alarms. A client's mark with no class takes the classes of that client's other marks. If nobody recorded any, it counts as the
same class: a gap in our records must not hide a conflict. --clients names other client files, such as the corrected one.
"""
import argparse
import csv
from pathlib import Path

from .run_alarms import read

LOOSENED = {"meaning: dictionary", "main word: covered", "main word: inside, respelt", "sound: shared word", "sound: shared word, S for Z",
             "lookalike: small letters", "safety net: tuned embeddings", "weak signs together"}


def alike(ours, theirs):
    return not ours or not theirs or bool(ours & theirs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("loose", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    for name in ("--corpus", "--week"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--classes", type=Path, nargs="*", default=[])
    parser.add_argument("--clients", type=Path, nargs="*", help="client marks to judge the week for; the corpus's own if left out")
    args = parser.parse_args()

    given = {str(m["id"]): m["classes"] for path in args.classes for m in read(path)}
    classes = lambda m: set(map(int, given.get(str(m["id"])) or m["classes"] or []))
    marks, week = ({str(m["id"]): classes(m) for m in read(path)} for path in (args.corpus / args.part / "marks.jsonl", args.week / "marks.jsonl"))
    portfolio = [m for path in args.clients or [args.corpus / "background" / f"clients-{args.part}.jsonl"] for m in read(path)]
    by_brand = {}
    for m in portfolio:
        by_brand.setdefault(m["brand"], set()).update(classes(m))
    clients = {str(m["id"]): classes(m) or by_brand[m["brand"]] for m in portfolio}
    same = {p["pair_id"] for p in read(args.corpus / args.part / "pairs.jsonl") if alike(marks[p["client_id"]], marks[p["application_id"]])}

    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("pairs.csv", "week.csv"):
        with open(args.loose / name, encoding="utf-8", newline="") as source, open(args.out / name, "w", encoding="utf-8", newline="") as f:
            source = csv.DictReader(source)
            out = csv.DictWriter(f, source.fieldnames)
            out.writeheader()
            for r in source:
                if r["alarm"] not in LOOSENED:
                    continue
                r["alarm"] = "same goods, " + r["alarm"]
                if name == "week.csv":                                  # holds trips only
                    if alike(clients[r["client_id"]], week[r["application_id"]]):
                        out.writerow(r)
                else:                                                   # holds every pair judged
                    out.writerow({**r, "tripped": 0} if r["tripped"] == "1" and r["pair_id"] not in same else r)


if __name__ == "__main__":
    main()
