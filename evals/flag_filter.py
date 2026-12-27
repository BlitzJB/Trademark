"""Drop flags that nothing but a chance likeness supports. Runs once, after every alarm and evals.same_goods.

    python -m evals.flag_filter RESULTS OUT --corpus DIR --week SUITE_DIR --classes FILE... [--clients FILE...] [--part open]

RESULTS holds one folder an alarm thread, each with pairs.csv and week.csv. OUT gets the same folders, where a dropped trip has
tripped = 0 in pairs.csv and no row in week.csv, and dropped.tsv, which gives the rule behind every flag that is gone. No alarm and
no cut-off changes. A flag is one client and one application, with all the trips between any of their marks and names.

Five rules. They come from reading 4,292 trips one by one (eval/triage/precision-per-alarm in the project files), and each was
kept only because it lost no real conflict, on the open corpus or on fresh ones (see evals/PRECISION.md).

  common word     A trip that rests on words anybody may use (INDIA, PHARMA, SPECIAL) is ignored, if the client's name has another word.
  one weak sign   "weak signs together" is ignored when it holds a single kind of sign, for then nothing came together.
  unrelated goods Goods neither in the same class nor in classes the UK or US office lists as related need two kinds of alarm.
                  A copied picture, the same name read in both logos and the same short code pass alone. So does an unknown class.
  small print     A likeness with a second line of the application's logo only, not its main name, needs two kinds of alarm.
  pack text       So does a likeness with four or more words read off the client's own logo or pack.
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .run_alarms import read

SAME_GOODS = "same goods, "                 # the same alarm at a looser cut-off, so not a second kind
WEAK = "weak signs together"
# Two alarms that read one model or one respelling see the same thing.
SAME_KIND = {"safety net: tuned embeddings": "meaning", "sound: shared word, Indian accent": "sound: Indian accent"}
ENOUGH_ALONE = {"logo: same picture", "logo: shared piece of a picture", "logo: picture idea in words", "logoread-same"}
SAME_CODE = 1000                            # "short code" scores far above this when both marks are the same code
READ_FROM_LOGO = {"main", "indic", "second", "other"}
PACK_TEXT = 4                               # words
# Words that single nobody out: countries, company forms, trades, goods, praise and titles. Words with a picture or an idea of
# their own (STAR, TIGER, SUN) are left out on purpose, because marks built on them do conflict.
COMMON = set("""
academy agencies agency and aqua asia asian association atta authentic auto bakery bazaar bazar beauty best bharat bharathi
bharatiya biotech biryani brand brand's brands builders by cafe care chaap chai chap chhap chocolate chutney classes classic
clinic cloth clothing co coaching coffee collection college company construction corp corporation cosmetics council dairy
delivery deluxe denim desi digital dr education educational electric electricals electronics energy engineering enterprise
enterprises express extra fabrics fashion fashions fitness flour food foods footwear for foundation fresh from garments global
gold golden good group gym health healthcare hindustan hospital hospitals hotel hotels house inc india indian indians industries
industry institute international jal jeans jewellers jewellery kitchen laboratories laboratory labs lifescience lifesciences
limited llp ltd marka market mart masaala masala masale med medical medicine medicines meds milk motors mr mrs namak namkeen
national new news no of oil online original paani pharma pharmaceutical pharmaceuticals pharmaceutics pharmacy pickle pizza plus
power premium private pure pvt quality resort resorts restaurant rice royal salt samachar saree sarees sari school service
services shampoo shoes shop shree shri shrii snacks soap society software solution solutions special speshal spice spices sports
sree sri store stores supar super swadeshi sweets system systems tea tech technologies technology textile textiles the trade
traders trading trust university water wear with world इंडिया छाप ब्रांड भारत भारतीय श्री सुपर स्पेशल
""".split())


def related_classes(path=Path(__file__).parent / "alarm_data" / "related_classes.json"):
    lists = json.loads(path.read_text(encoding="utf-8"))
    one_way = {(int(a), b) for office in ("uk", "us") for a, others in lists[office].items() for b in others}
    return one_way | {(b, a) for a, b in one_way}


RELATED = related_classes()


def may_compete(ours, theirs):
    """Same or related classes, or a class nobody recorded: a gap in our records must not hide a conflict."""
    return not ours or not theirs or bool(ours & theirs) or any((a, b) in RELATED for a in ours for b in theirs)


def words(text):
    return re.findall(r"[^\W_]+", (text or "").lower())


def plain(alarm):
    return alarm.removeprefix(SAME_GOODS)


def kinds(trips):
    return {SAME_KIND.get(plain(t["alarm"]), plain(t["alarm"])) for t in trips} - {WEAK}


def on_common_word(trip):
    shared = trip.get("shared") or ""
    if not shared or plain(trip["alarm"]) == WEAK:
        return False
    # The dictionary writes "meaning: OUR WORD = THEIR WORD; ...", the others "our word / their word".
    parts = [p.split(":", 1)[-1] if "=" in p else p for p in shared.split(";")]
    found = [w for p in parts for w in words(p)]
    return bool(found) and COMMON.issuperset(found) and any(len(w) > 1 and w not in COMMON for w in words(trip.get("client_name")))


def one_weak_sign(trip):
    return plain(trip["alarm"]) == WEAK and "," not in (trip.get("shared") or "")


def stands_alone(trip):
    alarm = plain(trip["alarm"])
    return alarm in ENOUGH_ALONE or alarm == "short code" and float(trip["score"] or 0) > SAME_CODE


def judge(trips, ours, theirs):
    """(trips that count, "") or ([], the rule that drops the flag). ours, theirs: sets of goods classes."""
    left = [t for t in trips if not on_common_word(t)]
    if not left:
        return [], "common word"
    left = [t for t in left if not one_weak_sign(t)]
    if not left:
        return [], "one weak sign"
    if any(map(stands_alone, left)) or len(kinds(left)) > 1:
        return left, ""
    if not may_compete(ours, theirs):
        return [], "unrelated goods"
    if all(t.get("application_from") == "second" for t in left):
        return [], "small print"
    if all(t.get("client_from") in READ_FROM_LOGO and len(words(t["client_name"])) >= PACK_TEXT for t in left):
        return [], "pack text"
    return left, ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    for name in ("--corpus", "--week"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--classes", type=Path, nargs="*", default=[], help='files of {"id", "classes"}, which win over the marks\' own')
    parser.add_argument("--clients", type=Path, nargs="*", help="client marks judged in the week; the corpus's own if left out")
    args = parser.parse_args()
    if args.out.resolve() == args.results.resolve():
        parser.error("OUT must be another folder: the alarms' own results are kept")

    given = {str(m["id"]): m["classes"] for path in args.classes for m in read(path)}
    classes = lambda m: set(map(int, given.get(str(m["id"])) or m["classes"] or []))
    marks, week = ({str(m["id"]): classes(m) for m in read(path)} for path in (args.corpus / args.part / "marks.jsonl", args.week / "marks.jsonl"))
    brand, by_brand = {}, defaultdict(set)
    for path in args.clients or [args.corpus / "background" / f"clients-{args.part}.jsonl"]:
        for m in read(path):
            brand[str(m["id"])] = m["brand"]
            by_brand[m["brand"]] |= classes(m)
    goods = {("pair", p["pair_id"]): (marks[p["client_id"]], marks[p["application_id"]]) for p in read(args.corpus / args.part / "pairs.jsonl")}

    def flag(row):
        return ("pair", row["pair_id"]) if "pair_id" in row else (brand[row["client_id"]], row["application_id"])

    files, trips = {}, defaultdict(list)
    for path in sorted(args.results.glob("*/*.csv")):
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            files[path] = reader.fieldnames, list(reader)
        for row in files[path][1]:
            if row.get("tripped", "1") == "1":
                trips[flag(row)].append(row)
    if not files:
        parser.error(f"no results in {args.results}")

    kept, dropped = set(), []
    for key, found in trips.items():
        left, rule = judge(found, *(goods[key] if key[0] == "pair" else (by_brand[key[0]], week[key[1]])))
        kept.update(map(id, left))
        if rule:
            dropped.append((*key, rule, "; ".join(sorted({t["alarm"] for t in found}))))
    for path, (columns, rows) in files.items():
        target = args.out / path.relative_to(args.results)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as f:
            out = csv.DictWriter(f, columns)
            out.writeheader()
            for row in rows:
                if row.get("tripped", "1") != "1" or id(row) in kept:
                    out.writerow(row)
                elif "tripped" in row:
                    out.writerow({**row, "tripped": 0})
    with open(args.out / "dropped.tsv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, delimiter="\t")
        out.writerow(["client", "application", "rule", "alarms"])          # "pair" and the pair's id for a corpus pair
        out.writerows(dropped)
    in_week = [d for d in dropped if d[0] != "pair"]
    flags = sum(key[0] != "pair" for key in trips)
    print(f"week: {flags} flags, {flags - len(in_week)} left; corpus pairs dropped: {len(dropped) - len(in_week)}")
    print(dict(Counter(d[2] for d in in_week)))


if __name__ == "__main__":
    main()
