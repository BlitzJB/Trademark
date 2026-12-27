"""Run every name alarm on a labelled part of the failure corpus and on a real journal week.

    python -m evals.run_alarms --models DIR --corpus DIR --week SUITE_DIR --out DIR [--part open]
        [--readings FILE.jsonl ...] [--budgets 2,0.2 4,1] [--accept-failed FILE] [--more-clients FILE.jsonl ...]
    python -m evals.run_alarms --models DIR --calibrate [--budgets 2,0.2 4,1]

Every name goes against every name. A mark can have several names: the typed one, each of several
joined by " + ", whatever a logo reader read, and for a client the names listed under "also" in its
record: sub-brands, what its picture shows, and family stems written MC- or -PE. The best of them counts. Smaller lines in an
application's logo (a tagline, or the brand beside its initials) go to the LINE_ALARMS only.

Cut-offs. Each alarm may give BUDGET false trips a week per client name, as measured on --models
DIR/journal-names.json, names from journal issues other than the test week. It trips when either
  - the score passes the one cut-off that keeps the calibration clients to that budget, or
  - the score is as high as this client's own closest earlier journal names (names in Latin letters only).
--budgets takes pairs: one figure for the three broad alarms (NETS), one for each narrow alarm.
--calibrate works out the shared cut-offs again and saves them; it never looks at the corpus.

Writes OUT/<budgets>/pairs.csv and week.csv in the format of the corpus's score.py. The score
column is the alarm's score divided by its cut-off, so 1 or more trips. Each trip also names the two
names that set it off, where each came from (typed, listed, or the reader's role), and what they share.
A pair the alarm could not judge has "na" for tripped, and the reason. OUT/coverage.csv says for every mark and alarm whether it was judged, could not be judged (and why),
or failed.

A run fails, and leaves its results in files ending in .failed, when
  - a picture has no reading or a failed one, because a missed conflict would then look like no
    conflict. --accept-failed takes a file of mark ids, one a line, that may fail; or
  - an alarm does not catch the conflict planted for it (PLANTS in alarms.py), as with an empty word list.

--weak-signs BUDGET adds one more alarm, WEAK_SIGNS, which adds up what the others saw below their cut-offs, and writes it to
OUT/weak-<budget>. It says little by itself, so use it at a high budget and keep only the trips on the same goods (evals.same_goods in the pull request above this).

DIR holds journal-names.json, calibration-clients.json, cutoffs.json, evidence.json, learned.pt, map.npy and
vectors/ (names.json and embeddinggemma-2.npy). Names without a vector are embedded and added,
with the model in --embedder; --alarms can leave out the alarms that need vectors.
"""
import argparse
import csv
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

from .alarms import PLANTS, SameIdea, SplitWords, TwoWordIdea, is_stem, latin, name_alarms
from .matchers import compact, normalise
from .name_matchers import SavedVectors, Vectors, _embedded_names, drawn_names, embedding_key
from .suite import Mark

APPLICATIONS_A_WEEK = 5173
KEPT = 300                                  # closest earlier journal names kept per client
NETS = ("safety net: tuned embeddings", "safety net: trained on conflicts", "meaning")
# These hardly ever fire on English names, so a budget alone would let any faint score through.
FLOOR = {"meaning: Indian words": 0.5, "meaning: two-word ideas": 0.6, "Indian scripts: said aloud": 0.65, "family stem": 0.5,
         "main word: moved syllables": 0.5, "sound: digit read aloud": 0.5}
EMBEDDED = NETS + ("meaning: shared word",)    # alarms that need the saved vectors and trained weights
# Narrow alarms that get at least this budget: a little under it, real likenesses were just missed (AROKYA / AAROGYA).
AT_LEAST = {"Indian scripts": 0.5, "sound: shared word, Indian accent": 0.5, "sound: Indian accent": 0.5}
WEAK_SIGNS = "weak signs together"
RARITIES = 10 ** np.arange(-2.3, -7.01, -0.1)   # the shares of past pairs at which an alarm's evidence goes up a step
LINE_ALARMS = ("spelling: letters", "spelling: runs", "lookalike: capitals")
# A line made only of these is a tagline, a company ending or pack text. The list is the one in logo_reading/combine.py.
ON_ANY_PACK = set(
    "a all an and as at be beyond by every for from future in is it its life make new of on or our quality since taste "
    "the to trust we with you your est estd no net wt ml mg gm kg mfg mrp r tm "
    "co company corp corporation enterprise enterprises foundation group inc india indian industries industry "
    "international limited llp ltd private pvt services solution solutions store trading "
    "beauty care cosmetics fashion food foods gold hair health home house jewellers lubricant lubricants masala natural oil "
    "organic plus power premium product products professional pure purity serum skin smart tea water world".split())
COMMON = 5                                  # a word in this many journal names says nothing by itself
PROMPT = "task: sentence similarity | query: "


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def names_of(mark, readings, kind="names", client=False):
    return list(named(mark, readings, client)) if kind == "names" else [n for n in dict.fromkeys((reading_of(mark, readings) or {}).get(kind, [])) if compact(n)]


def named(mark, readings, client=False):
    """{name: where it came from}: typed, listed by the client, or the role the logo reader gave it.

    A second line in a client's own logo is left out: a tagline there would raise trips every week, and the client can list a name.
    """
    entry = reading_of(mark, readings) or {}
    found = [(n.strip(), "typed") for n in (mark["text"] or "").split(" + ")]
    found += [(n, entry.get("roles", {}).get(n, "read")) for n in entry.get("names", [])]
    if client:
        found = [(n, source) for n, source in found if source != "second"]
    # Only a listed name can be a family stem.
    found = [(n.strip("- ") if is_stem(n) else n, source) for n, source in found] + [(n, "listed") for n in mark.get("also") or []]
    sources = {}
    for name, source in found:
        if compact(name):
            sources.setdefault(name, source)
    return sources


def reading_of(mark, readings):
    # A client mark in the background file points at a corpus picture, and has an id of its own.
    return readings.get(str(mark["id"])) or readings.get(Path(mark["image"] or "").stem)


def load_readings(paths):
    """{mark id: {names, lines, status}}. Lines are the taglines and pack text, whole and single words joined up."""
    found = {}
    for path in paths:
        for row in read(path):
            entry = found.setdefault(str(row["id"]), {"names": [], "lines": [], "roles": {}, "status": row["status"]})
            named = [(re.sub(r"<[^>]*>", " ", n), role) for n, role in zip(row["names"] or [], row["role"] or [])]
            lines = [n for n, role in named if role == "other"]
            entry["names"] += [n for n, role in named if role != "other"]
            for n, role in named:
                entry["roles"].setdefault(n, role)
            entry["lines"] += lines + [" ".join(n for n in lines if len(n.split()) == 1)]
    return found


def telling(line, common):
    """A line worth comparing: short, and with a word that is not in everyday use."""
    words = normalise(line).split()
    if "www" in words or len(compact(line)) < 3:
        return False
    return len(words) <= 6 and any(len(w) > 2 and w not in common and not w.isdigit() for w in words) or any(
        len(w) > 1 and w.isalpha() and w not in ON_ANY_PACK for w in words)


def all_alarms(models):
    """Every alarm. Opens the saved vectors, so only after embed_missing."""
    import torch
    from .learned_matcher import BUCKETS, SIZE, Learned, Tuned
    vectors = SavedVectors(models / "vectors", "embeddinggemma-2")
    learned = Learned("safety net: trained on conflicts")
    learned.model = torch.nn.ModuleDict({"runs": torch.nn.EmbeddingBag(BUCKETS, SIZE, mode="sum"),
                                         "weight": torch.nn.Embedding(BUCKETS, 1)})
    learned.model.load_state_dict(torch.load(models / "learned.pt"))
    tuned = Tuned("safety net: tuned embeddings", vectors)
    tuned.map = np.load(models / "map.npy")
    return plain_alarms() + [Vectors("meaning", vectors), SplitWords("meaning: shared word", SameIdea("", vectors), "best"), learned, tuned]


def plain_alarms():
    """The alarms that need no saved vectors or trained weights."""
    from .name_matchers import Indic
    return [m for _, m in name_alarms()] + [Vectors("lookalike: drawn name", drawn_names), Indic("Indian scripts"), TwoWordIdea("meaning: two-word ideas")]


def embed_missing(names, models, embedder):
    """Adds vectors for names, and for their single words, that have none. One run at a time."""
    import fcntl
    with open(models / "vectors" / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _embed_missing(names, models / "vectors", embedder)


def _embed_missing(names, folder, embedder):
    SavedVectors(folder, "embeddinggemma-2")              # refuses a folder whose two files disagree
    known = json.loads((folder / "names.json").read_text(encoding="utf-8"))
    parted = SplitWords("", None, "best")
    parted.fit(names)
    wanted = set(names) | {w for n in names for w in normalise(n).split() + parted.parted(n).split()}
    wanted = sorted({embedding_key(n) for n in wanted} - set(known) - {""})
    if not wanted:
        return
    print(f"embedding {len(wanted)} new names", flush=True)
    import torch
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(str(embedder), device="cpu", model_kwargs={"dtype": torch.bfloat16})
    new = model.encode([PROMPT + n for n in wanted], batch_size=128, convert_to_tensor=True, normalize_embeddings=True).float().numpy()
    old = np.load(folder / "embeddinggemma-2.npy")
    # Both are written in full first. A stop between the two renames leaves unequal counts, which SavedVectors refuses.
    np.save(folder / "vectors.part.npy", np.concatenate([old, new.astype(old.dtype)]))
    (folder / "names.part").write_text(json.dumps(known + wanted, ensure_ascii=False), encoding="utf-8")
    os.replace(folder / "vectors.part.npy", folder / "embeddinggemma-2.npy")
    os.replace(folder / "names.part", folder / "names.json")
    _embedded_names.cache_clear()


def in_latin(name):
    letters = [c for c in latin(name) if c.isalnum()]
    return len(letters) >= 2 and all(c.isascii() or "LATIN" in unicodedata.name(c, "") for c in letters)


def cannot_judge(alarm, name, client=False):
    """Why this alarm leaves a name alone, or None."""
    size = len(compact(name))
    if client and is_stem(name) != (alarm == "family stem"):
        return "a family stem" if is_stem(name) else "no family stem listed"
    if size < 1:
        return "no name"
    if alarm.startswith(("main word", "sound")) and size < 3 or alarm != "short code" and size < 2:
        return "too short: left to the short code alarm"
    if alarm.startswith("lookalike") and not in_latin(name):
        return "not in Latin letters"


def why_unjudged(alarm, clients, applications):
    """Why an alarm cannot judge a pair with these client names and [(application name, is it a smaller line)], or None."""
    names = [n for n, line in applications if alarm in LINE_ALARMS or not line] or [""]
    for side, reasons in (("client", [cannot_judge(alarm, n, client=True) for n in clients]), ("application", [cannot_judge(alarm, n) for n in names])):
        if None not in reasons:
            return f"{side}: {reasons[0]}"


def places(names, start=0):
    """[(mark index, name)] flattened, with the first place of each mark."""
    flat, first = [], []
    for own in names:
        first.append(start + len(flat))
        flat += own
    return flat, first


def tails_of(alarm, names, right, past, visit=None):
    """Scores names against right in blocks. Keeps each name's closest of the first `past` places, and shows visit every block."""
    clients = [Mark(str(i), n) for i, n in enumerate(names)]
    alarm.prepare(right)
    skip = np.array([bool(cannot_judge(alarm.name, n, client=True)) for n in names])
    skip_right = np.array([bool(cannot_judge(alarm.name, m.text)) for m in right])
    tails = []
    for start in range(0, len(clients), 300):
        block = np.nan_to_num(alarm.scores(clients[start:start + 300], right), nan=0)
        block[skip[start:start + 300]] = 0
        block[:, skip_right] = 0
        if visit:
            visit(start, block)
        tails.append(-np.sort(-np.partition(block[:, :past], -KEPT, axis=1)[:, -KEPT:], axis=1))
    alarm.right = None
    return np.concatenate(tails)


def budget_for(alarm, budgets):
    return budgets[0] if alarm in NETS else max(budgets[1], AT_LEAST.get(alarm, 0))


def shared_cut_off(tails, budget, past):
    """The score that keeps these clients, taken together, to the budget."""
    ranked = np.sort(tails.ravel())[::-1]
    return float(ranked[min(int(budget * past / APPLICATIONS_A_WEEK * len(tails)), len(ranked) - 1)])


def cut_offs(alarm, names, tails, budget, past, shared):
    """One cut-off a client name: the shared one, or the client's own closest past names if that is lower."""
    own = tails[:, min(int(np.ceil(budget * past / APPLICATIONS_A_WEEK)), KEPT - 1)].copy()
    # The journal types no name in Indian letters, so such a client has no close earlier names to go by.
    own[[not in_latin(n) for n in names]] = np.inf
    if f"{budget:g}" not in shared.get(alarm, {}):
        raise SystemExit(f"cutoffs.json has no cut-off for '{alarm}' at a budget of {budget:g}: run --calibrate with it first")
    return np.maximum(np.minimum(shared[alarm][f"{budget:g}"], own), FLOOR.get(alarm, 1e-6))


class WeakSigns:
    """Adds up how unusual each kind of alarm finds a pair. The strongest alarm of a kind speaks for it, and all kinds count alike.

    An alarm's evidence is how many of its steps (evidence.json) the score passes. Each step is a score that a tenth of a power
    of ten fewer pairs of client and past journal name reach, so 10 steps more means a likeness ten times as rare.
    """

    # No past journal name is typed in Indian letters, so nothing says how rare a likeness in sound to one is.
    NO_BASIS = ("family stem", "Indian scripts: said aloud")

    def __init__(self, steps):
        self.steps, self.seen = steps, {}

    def add(self, alarm, *scores):
        if alarm not in self.NO_BASIS:
            steps = np.array(self.steps[alarm])
            found = [np.where(s > 0, np.searchsorted(steps, s, side="right"), 0).astype(np.uint8) for s in scores]
            kind = alarm.split(":")[0]
            self.seen[kind] = [np.maximum(a, b) for a, b in zip(self.seen[kind], found)] if kind in self.seen else found

    def total(self, which):
        return sum(kind[which].astype(np.float32) for kind in self.seen.values())

    def why(self, which, place):
        counted = sorted(((int(found[which][place]), kind) for kind, found in self.seen.items()), reverse=True)
        return ", ".join(f"{kind} {n}" for n, kind in counted if n)


def steps_of(tails, past):
    ranked = np.sort(tails.ravel())[::-1]
    places = (RARITIES * past * len(tails)).astype(int)
    return [float(ranked[p]) for p in places if p < len(ranked)]


def calibrate(alarms, models, journal, budgets, weak=()):
    usual = json.loads((models / "calibration-clients.json").read_text(encoding="utf-8"))
    right = [Mark(str(i), n) for i, n in enumerate(journal)]
    saved = models / "cutoffs.json"
    shared = json.loads(saved.read_text()) if saved.exists() else {}
    signs = WeakSigns({})
    for alarm in alarms:
        scores = np.zeros((len(usual), len(journal)) if weak else (0, 0), np.float32)

        def visit(start, block):
            if weak:
                scores[start:start + len(block)] = block

        tails = tails_of(alarm, usual, right, len(journal), visit)
        if weak:
            signs.steps[alarm.name] = steps_of(tails, len(journal))
            signs.add(alarm.name, scores)
        for budget in {budget_for(alarm.name, b) for b in budgets}:
            shared.setdefault(alarm.name, {})[f"{budget:g}"] = shared_cut_off(tails, budget, len(journal))
        print(alarm.name, shared[alarm.name], flush=True)
    if weak:
        total = signs.total(0)
        shared[WEAK_SIGNS] = {f"{b:g}": max(1.0, shared_cut_off(np.partition(total, -20 * KEPT, axis=1)[:, -20 * KEPT:], b, len(journal))) for b in weak}
        (models / "evidence.json").write_text(json.dumps(signs.steps))
    saved.write_text(json.dumps(shared, indent=1))


def failure(mark, readings):
    """What went wrong with a mark before any alarm saw it, or None."""
    if mark["image"] or not mark["text"]:
        found = reading_of(mark, readings)
        if found is None:
            return "picture not read"
        if found["status"] not in ("text", "no_text"):
            return f"reader status: {found['status']}"
        if found["status"] == "text" and not any(map(compact, found["names"] + found["lines"])):
            return "reader saw text but gave no name"


def write_coverage(path, alarms, sides, readings, clients=()):
    """Returns the ids of the marks that failed. clients: ids of the client marks among the pairs."""
    failed = set()
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["side", "mark_id", "alarm", "state", "why"])
        for side, marks in sides.items():
            for mark in marks:
                mine = side == "client" or mark["id"] in clients
                wrong, names = failure(mark, readings), names_of(mark, readings, client=mine)
                if wrong:
                    failed.add(str(mark["id"]))
                for alarm in alarms:
                    reasons = [cannot_judge(alarm.name, n, mine) for n in names] or ["no name"]
                    judged = None in reasons
                    # A typed name can be judged even when its picture was not read, but the mark still counts as failed.
                    out.writerow([side, mark["id"], alarm.name, "failed" if wrong else "judged" if judged else "cannot judge",
                                  wrong or ("" if judged else reasons[0])])
    return failed


def main(build=None, plants=PLANTS, floors=None):
    """build(models) gives another list of alarms that need no vectors, with a planted conflict and perhaps a floor for each."""
    FLOOR.update(floors or {})
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", type=Path, required=True)
    for name in ("--corpus", "--week", "--out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--part", choices=("open", "heldout"), default="open")
    parser.add_argument("--readings", nargs="*", default=[])
    parser.add_argument("--more-clients", nargs="*", default=[], help="further client marks to run against the week")
    parser.add_argument("--budgets", nargs="+", default=["2,0.2"])
    parser.add_argument("--embedder", default="google/embeddinggemma-2")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--accept-failed", type=Path, help="file of mark ids, one a line, whose picture may be unread")
    parser.add_argument("--weak-signs", type=float, nargs="+", default=[], help="budget of that alarm; with --calibrate, every budget to set")
    parser.add_argument("--alarms", default="", help="only alarms with one of these, parted by commas, in their name")
    args = parser.parse_args()
    budgets = [tuple(map(float, b.split(","))) for b in args.budgets]
    journal = json.loads((args.models / "journal-names.json").read_text(encoding="utf-8"))

    def wanted(name):
        return any(part.strip() in name for part in args.alarms.split(","))

    vectors_needed = not build and any(map(wanted, EMBEDDED))

    def chosen(names):
        if vectors_needed:
            embed_missing(names, args.models, args.embedder)
        found = build(args.models) if build else all_alarms(args.models) if vectors_needed else plain_alarms()
        return [a for a in found if wanted(a.name)]

    if args.weak_signs and (args.alarms or build):
        parser.error("--weak-signs needs every alarm of this module")
    if args.calibrate:
        usual = json.loads((args.models / "calibration-clients.json").read_text(encoding="utf-8"))
        return calibrate(chosen(usual + journal), args.models, journal, budgets, args.weak_signs)
    if not (args.corpus and args.week and args.out):
        parser.error("--corpus, --week and --out are needed, except with --calibrate")

    readings = load_readings(args.readings)
    common = {w for w, n in Counter(w for name in journal for w in set(normalise(name).split())).items() if n >= COMMON}
    marks = {m["id"]: m for m in read(args.corpus / args.part / "marks.jsonl")}
    week_marks = read(args.week / "marks.jsonl")
    portfolio_marks = read(args.corpus / "background" / f"clients-{args.part}.jsonl") + [m for f in args.more_clients for m in read(f)]
    all_pairs = read(args.corpus / args.part / "pairs.jsonl")

    def application(mark):
        """[(name, is it only a smaller line)]"""
        names = names_of(mark, readings)
        return [(n, False) for n in names] + [(n, True) for n in names_of(mark, readings, "lines") if n not in names and telling(n, common)]

    # One known conflict for every alarm, after all the other names, so that nothing else moves.
    plants = {name: p for name, p in plants.items() if wanted(name) and (name != WEAK_SIGNS or args.weak_signs)}
    planted = list(plants.values())
    clients_of = {p["client_id"]: names_of(marks[p["client_id"]], readings, client=True) for p in all_pairs}
    right_of = {p["application_id"]: application(marks[p["application_id"]]) for p in all_pairs}
    pairs = [p for p in all_pairs if clients_of[p["client_id"]] and right_of[p["application_id"]]]
    week = [w for w in ((m["id"], application(m)) for m in week_marks) if w[1]]
    portfolio = [c for c in ((m["id"], names_of(m, readings, client=True)) for m in portfolio_marks) if c[1]]

    # One list of names a side. Pairs, portfolio and week keep the places of their names.
    in_pairs = list(dict.fromkeys(p["client_id"] for p in pairs)), list(dict.fromkeys(p["application_id"] for p in pairs))
    client_names, client_first = places([c[1] for c in portfolio] + [clients_of[i] for i in in_pairs[0]] + [[c for c, _ in planted]])
    right_flat, right_first = places([[(n, False)] for n in journal] + [w[1] for w in week] + [right_of[i] for i in in_pairs[1]] + [[(a, False) for _, a in planted]])
    right_names, is_line = [n for n, _ in right_flat], np.array([line for _, line in right_flat])
    client_at = {i: client_first[len(portfolio) + n] for n, i in enumerate(in_pairs[0])}
    right_at = {i: right_first[len(journal) + len(week) + n] for n, i in enumerate(in_pairs[1])}
    cells = np.array([(client_at[p["client_id"]] + a, right_at[p["application_id"]] + b, n) for n, p in enumerate(pairs)
                      for a in range(len(clients_of[p["client_id"]])) for b in range(len(right_of[p["application_id"]]))])
    owner_c = np.repeat(np.arange(len(portfolio)), [len(c[1]) for c in portfolio])
    owner_w = np.repeat(np.arange(len(week)), [len(w[1]) for w in week])
    these = slice(len(journal), len(journal) + len(owner_w))
    print(f"{len(pairs)} pairs with a name on both sides; {len(client_names)} client names x {len(right_names)} names", flush=True)
    alarms = chosen(client_names + right_names)
    without = [a.name for a in alarms if a.name not in plants]
    if without:
        parser.error(f"no planted conflict for {without}")
    place = {name: (client_first[-1] + n, right_first[-1] + n) for n, name in enumerate(plants)}
    unjudged = [p for p in all_pairs if not (clients_of[p["client_id"]] and right_of[p["application_id"]])]
    source_c = [s for m in portfolio_marks for s in named(m, readings, True).values()] + [
        s for i in in_pairs[0] for s in named(marks[i], readings, True).values()]
    source_w = [named(m, readings).get(n, "other") for m in week_marks for n, _ in application(m)]
    source_p = {right_at[i] + k: named(marks[i], readings).get(n, "other") for i in in_pairs[1] for k, (n, _) in enumerate(right_of[i])}

    args.out.mkdir(parents=True, exist_ok=True)
    sides = {"client": portfolio_marks, "week": week_marks,
             "pairs": [marks[i] for i in dict.fromkeys(i for p in all_pairs for i in (p["client_id"], p["application_id"]))]}
    failed = write_coverage(args.out / "coverage.csv", alarms, sides, readings, {p["client_id"] for p in all_pairs})
    accepted = set(args.accept_failed.read_text(encoding="utf-8").split()) if args.accept_failed else set()
    problems = [f"picture not read, or read without result: {i}" for i in sorted(failed - accepted)]
    shared = json.loads((args.models / "cutoffs.json").read_text())
    files, writers, reasons = [], {}, ["client_name", "client_from", "application_name", "application_from", "shared"]
    for b in budgets + [WEAK_SIGNS] * bool(args.weak_signs):
        folder = args.out / (f"weak-{args.weak_signs[0]:g}" if b == WEAK_SIGNS else f"{b[0]:g}-{b[1]:g}")
        folder.mkdir(parents=True, exist_ok=True)
        for f in ("pairs.csv", "week.csv"):
            (folder / f).unlink(missing_ok=True)            # an earlier run's results must not pass for this one's
        opened = [open(folder / f, "w", encoding="utf-8", newline="") for f in ("pairs.csv.failed", "week.csv.failed")]
        files += opened
        writers[b] = [csv.writer(f) for f in opened]
        writers[b][0].writerow(["pair_id", "alarm", "tripped", "score", "reason", *reasons])
        writers[b][1].writerow(["client_id", "application_id", "alarm", "score", *reasons])

    right = [Mark(str(i), n) for i, n in enumerate(right_names)]
    reasons_none = [""] * len(reasons)

    def write(alarm, b, cut, on_pairs, on_week, planted_score, shared_part):
        """One alarm's rows at one budget. shared_part(client name's place, right name's place) says what a trip rests on."""
        if planted_score < cut[place[alarm][0]]:
            problems.append(f"alarm '{alarm}' missed, at {b}, the conflict planted for it: {' / '.join(plants[alarm])}")

        def reason(c, r):
            r = int(r)
            source = source_w[r - len(journal)] if r < len(journal) + len(owner_w) else source_p[r]
            return client_names[c], source_c[c], right_names[r], source, shared_part(c, r)

        strength, best = np.zeros(len(pairs), np.float32), {}
        for (c, r, n), s in zip(cells, on_pairs / cut[cells[:, 0]]):
            if s > strength[n]:
                strength[n], best[n] = s, (c, r)
        for n, (p, s) in enumerate(zip(pairs, strength)):
            why_not = why_unjudged(alarm, clients_of[p["client_id"]], right_of[p["application_id"]])
            row = ["na", "", why_not, *reasons_none] if why_not else [int(s >= 1), f"{s:.3f}", "", *(reason(*best[n]) if s >= 1 else reasons_none)]
            writers[b][0].writerow([p["pair_id"], alarm, *row])
        writers[b][0].writerows([p["pair_id"], alarm, "na", "", "no name on the " + ("application" if clients_of[p["client_id"]] else "client") + " side",
                                 *reasons_none] for p in unjudged)
        against = on_week / cut[:len(owner_c)][:, None]
        trips = {}
        for c, w in zip(*np.nonzero(against >= 1)):
            key = portfolio[owner_c[c]][0], week[owner_w[w]][0]
            trips[key] = max(trips.get(key, (0,)), (against[c, w], c, len(journal) + w))
        writers[b][1].writerows((*key, alarm, f"{s:.3f}", *reason(c, r)) for key, (s, c, r) in trips.items())
        print(alarm, flush=True)

    signs = WeakSigns(json.loads((args.models / "evidence.json").read_text())) if args.weak_signs else None
    for alarm in alarms:
        on_pairs, on_week = np.zeros(len(cells), np.float32), np.zeros((len(owner_c), len(owner_w)), np.float32)
        on_plants = np.zeros(len(plants), np.float32)

        def visit(start, block):
            for n, (c, r) in enumerate(place.values()):
                if start <= c < start + len(block):
                    on_plants[n] = block[c - start, r]
            if alarm.name not in LINE_ALARMS:
                block[:, is_line] = 0
            mine = (cells[:, 0] >= start) & (cells[:, 0] < start + len(block))
            on_pairs[mine] = block[cells[mine, 0] - start, cells[mine, 1]]
            high = min(start + len(block), len(owner_c))
            if start < high:
                on_week[start:high] = block[:high - start, these]

        tails = tails_of(alarm, client_names, right, len(journal), visit)
        if signs:
            signs.add(alarm.name, on_pairs * ~is_line[cells[:, 1]], on_week * ~is_line[these], on_plants)
        for b in budgets:
            cut = cut_offs(alarm.name, client_names, tails, budget_for(alarm.name, b), len(journal), shared)
            write(alarm.name, b, cut, on_pairs, on_week, on_plants[list(place).index(alarm.name)],
                  lambda c, r: alarm.why(client_names[c], right_names[r]))
    if signs:
        cell_at = {(int(c), int(r)): n for n, (c, r, _) in enumerate(cells)}
        cut = np.full(len(client_names), shared[WEAK_SIGNS][f"{args.weak_signs[0]:g}"])
        write(WEAK_SIGNS, WEAK_SIGNS, cut, signs.total(0), signs.total(1), signs.total(2)[-1],
              lambda c, r: signs.why(0, cell_at[int(c), r]) if (int(c), r) in cell_at else signs.why(1, (c, r - len(journal))))
    for f in files:
        f.close()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        sys.exit(f"{len(problems)} problems: the results are not to be used")
    for f in files:
        os.replace(f.name, f.name.removesuffix(".failed"))


if __name__ == "__main__":
    main()
