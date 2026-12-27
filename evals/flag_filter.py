"""Drop flags that nothing but a chance likeness supports. Runs once, after every alarm and evals.same_goods.

    python -m evals.flag_filter RESULTS OUT --corpus DIR --week SUITE_DIR --classes FILE... [--clients FILE...] [--part open]
        [--readings FILE...] [--no-registry]

RESULTS holds one folder an alarm thread, each with pairs.csv and week.csv. OUT gets the same folders, where a dropped trip has
tripped = 0 in pairs.csv and no row in week.csv, and dropped.tsv, which gives the rule behind every flag that is gone. No alarm and
no cut-off changes. A flag is one client and one application, with all the trips between any of their marks and names.

items.tsv lists what is left of the week for whoever checks it, one line for one client and one mark. The same mark filed several times
(same typed name, or same names read in the logo) is one line with all its application numbers, so nothing is hidden. Lines with
the most kinds of alarm come first, as most true flags are there.

Six rules. They come from reading 4,292 trips one by one (eval/triage/precision-per-alarm in the project files), and each was
kept only because it lost no real conflict, on the open corpus or on fresh ones (see evals/PRECISION.md).

  common word     A trip that rests on words anybody may use (INDIA, PHARMA, SPECIAL) is ignored, if the client's name has another word.
                  Not when that word opens the client's name (ROYAL ENFIELD) and the goods are in the same class.
  one weak sign   "weak signs together" is ignored when it holds a single kind of sign, for then nothing came together.
  unrelated goods Goods neither in the same class nor in classes the UK or US office lists as related need two kinds of alarm.
                  A copied picture, the same name read in both logos and the same short code pass alone. So does an unknown class.
                  A client whose record says "well_known": true skips this rule, for such a mark can sue over any goods.
                  Clients on the Registry's list are marked by themselves (see evals.well_known). "well_known": false overrules it.
  faint likeness  On goods not in the same class, a likeness in letter shapes alone (KYRON / KYBUN) needs a second kind of alarm. So do
                  three letters or fewer found inside a longer word (Liv.52 / Delivering). Well-known clients are no exception.
  small print     A likeness only with a slogan or trade words in a second line of the application's logo needs two kinds of alarm.
                  A shorter second line may be a second brand, and counts in full.
  pack text       So does a likeness with four or more words read off the client's own logo or pack.
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .run_alarms import read
from .well_known import listed, marks as registry

SAME_GOODS = "same goods, "                 # the same alarm at a looser cut-off, so not a second kind
WEAK = "weak signs together"
# Two alarms that read one model, one respelling or one translation see the same thing.
SAME_KIND = {"safety net: tuned embeddings": "meaning", "sound: shared word, Indian accent": "sound: Indian accent",
             "logo: same thing, same goods": "logo: picture idea in words", "meaning: gloss": "meaning: dictionary"}
ENOUGH_ALONE = {"logo: same picture", "logo: shared piece of a picture", "logoread-same"}
LETTER_SHAPES = {"lookalike: small letters", "lookalike: capitals", "lookalike: drawn name"}
INSIDE_A_WORD = {"main word: other way round": "client_name", "main word: rare run": "shared"}   # the alarm, and where it names the piece
FEW_LETTERS = 3
SAME_CODE = 1000                            # "short code" scores far above this when both marks are the same code
READ_FROM_LOGO = {"main", "indic", "second", "other"}
PACK_TEXT = SLOGAN = 4                      # words
IN_SLOGANS = set("a are by for from in is it its of on our the to we with you your".split())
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
    # \W alone would cut Indian words at every vowel sign.
    return re.findall(r"(?:[^\W_]|[\u0900-\u0d7f\u200c\u200d])+", (text or "").lower())


def plain(alarm):
    return alarm.removeprefix(SAME_GOODS)


def kinds(trips):
    return {SAME_KIND.get(plain(t["alarm"]), plain(t["alarm"])) for t in trips} - {WEAK}


def on_common_word(trip, same_class):
    shared = trip.get("shared") or ""
    if not shared or plain(trip["alarm"]) == WEAK:
        return False
    # The dictionary writes "meaning: OUR WORD = THEIR WORD; ...", the others "our word / their word".
    parts = [p.split(":", 1)[-1] if "=" in p else p for p in shared.split(";")]
    found = [w for p in parts for w in words(p)]
    name = words(trip.get("client_name"))
    if not found or not COMMON.issuperset(found) or same_class and name[:1] and name[0] in found:
        return False
    return any(len(w) > 1 and w not in COMMON for w in name)


def on_slogan(trip):
    line = words(trip.get("application_name"))
    return trip.get("application_from") == "second" and (
        len(line) >= SLOGAN or not IN_SLOGANS.isdisjoint(line) or COMMON.issuperset(line))


def one_weak_sign(trip):
    return plain(trip["alarm"]) == WEAK and "," not in (trip.get("shared") or "")


def faint(trip):
    alarm = plain(trip["alarm"])
    piece = INSIDE_A_WORD.get(alarm)
    return alarm in LETTER_SHAPES or bool(piece) and len("".join(words(trip.get(piece)))) <= FEW_LETTERS


def stands_alone(trip):
    alarm = plain(trip["alarm"])
    return alarm in ENOUGH_ALONE or alarm == "short code" and float(trip["score"] or 0) > SAME_CODE


def same_mark(mark, readings):
    """A key that two filings of one mark share. A picture nobody could read is a mark of its own."""
    names = [mark["text"]] if mark.get("text") else (readings.get(str(mark["id"])) or {}).get("names") or []
    return frozenset("".join(words(n)) for n in names) - {""} or str(mark["id"])


def judge(trips, ours, theirs, well_known=False):
    """(trips that count, "") or ([], the rule that drops the flag). ours, theirs: sets of goods classes."""
    same_class = not ours or not theirs or bool(ours & theirs)
    left = [t for t in trips if not on_common_word(t, same_class)]
    if not left:
        return [], "common word"
    left = [t for t in left if not one_weak_sign(t)]
    if not left:
        return [], "one weak sign"
    if any(map(stands_alone, left)) or len(kinds(left)) > 1:
        return left, ""
    if not well_known and not may_compete(ours, theirs):
        return [], "unrelated goods"
    if not same_class and all(faint(t) for t in left if plain(t["alarm"]) != WEAK) and kinds(left):
        return [], "faint likeness"
    if all(map(on_slogan, left)):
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
    parser.add_argument("--readings", type=Path, nargs="*", default=[], help="names read in the logos, to join filings of one mark")
    parser.add_argument("--no-registry", action="store_true", help="leave out the Registry's list of well-known marks")
    args = parser.parse_args()
    if args.out.resolve() == args.results.resolve():
        parser.error("OUT must be another folder: the alarms' own results are kept")

    given = {str(m["id"]): m["classes"] for path in args.classes for m in read(path)}
    classes = lambda m: set(map(int, given.get(str(m["id"])) or m["classes"] or []))
    marks, week = ({str(m["id"]): classes(m) for m in read(path)} for path in (args.corpus / args.part / "marks.jsonl", args.week / "marks.jsonl"))
    brand, by_brand, said = {}, defaultdict(set), {}
    for path in args.clients or [args.corpus / "background" / f"clients-{args.part}.jsonl"]:
        for m in read(path):
            brand[str(m["id"])] = m["brand"]
            by_brand[m["brand"]] |= classes(m)
            if "well_known" in m:
                said[m["brand"]] = said.get(m["brand"], False) or m["well_known"]
    well_known = {b for b, yes in said.items() if yes}
    if not args.no_registry:
        known = registry()
        well_known |= {b for b in by_brand if b not in said and listed(b, known)}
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
        left, rule = judge(found, *goods[key]) if key[0] == "pair" else judge(found, by_brand[key[0]], week[key[1]], key[0] in well_known)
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
    readings = {str(m["id"]): m for path in args.readings for m in read(path)}
    mark_of = {str(m["id"]): same_mark(m, readings) for m in read(args.week / "marks.jsonl")}
    items, gone = defaultdict(list), {tuple(d[:2]) for d in dropped}
    for key in trips:
        if key[0] != "pair" and key not in gone:
            items[key[0], mark_of[key[1]]].append(key)
    lines = [(client, " ".join(app for _, app in keys), len(kinds(t for k in keys for t in trips[k] if id(t) in kept)))
             for (client, _), keys in items.items()]
    with open(args.out / "items.tsv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, delimiter="\t")
        out.writerow(["client", "applications", "kinds of alarm"])
        out.writerows(sorted(lines, key=lambda line: (line[0], -line[2])))
    in_week = [d for d in dropped if d[0] != "pair"]
    flags = sum(key[0] != "pair" for key in trips)
    print(f"week: {flags} flags, {flags - len(in_week)} left in {len(items)} items; corpus pairs dropped: {len(dropped) - len(in_week)}")
    print(dict(Counter(d[2] for d in in_week)))
    print(f"{len(well_known)} of {len(by_brand)} clients well known")


if __name__ == "__main__":
    main()
