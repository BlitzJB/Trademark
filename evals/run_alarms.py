"""Run every name alarm on a labelled part of the failure corpus and on a real journal week.

    python -m evals.run_alarms --models DIR --corpus DIR --week SUITE_DIR --out DIR [--part open]
        [--readings FILE.jsonl ...] [--budgets 2,0.2 4,1]
    python -m evals.run_alarms --models DIR --calibrate [--budgets 2,0.2 4,1]

Every name goes against every name. A mark can have several names: the typed one, each of several
joined by " + ", and whatever a logo reader read. The best of them counts. Smaller lines in an
application's logo (a tagline, or the brand beside its initials) go to the LINE_ALARMS only.

Cut-offs. Each alarm may give BUDGET false trips a week per client name, as measured on --models
DIR/journal-names.json, names from journal issues other than the test week. It trips when either
  - the score passes the one cut-off that keeps the calibration clients to that budget, or
  - the score is as high as this client's own closest earlier journal names (names in Latin letters only).
--budgets takes pairs: one figure for the three broad alarms (NETS), one for each narrow alarm.
--calibrate works out the shared cut-offs again and saves them; it never looks at the corpus.

Writes OUT/<budgets>/pairs.csv and week.csv in the format of the corpus's score.py. The score
column is the alarm's score divided by its cut-off, so 1 or more trips. OUT/coverage.csv says for
every mark and alarm whether it was judged, could not be judged (and why), or failed. A picture that
no reader has read, or that a reader failed on, is a failure: the run then ends with an error,
because a missed conflict would otherwise look like no conflict. --allow-failed turns that off.

DIR holds journal-names.json, calibration-clients.json, cutoffs.json, learned.pt, map.npy and
vectors/ (names.json and embeddinggemma-2.npy). Names without a vector are embedded and added,
with the model in --embedder.
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

from .alarms import SameIdea, SplitWords, TwoWordIdea, latin, name_alarms
from .matchers import compact, normalise
from .name_matchers import SavedVectors, Vectors, _embedded_names, drawn_names, embedding_key
from .suite import Mark

APPLICATIONS_A_WEEK = 5173
KEPT = 300                                  # closest earlier journal names kept per client
NETS = ("safety net: tuned embeddings", "safety net: trained on conflicts", "meaning")
# These hardly ever fire on English names, so a budget alone would let any faint score through.
FLOOR = {"meaning: Indian words": 0.5, "meaning: two-word ideas": 0.6, "Indian scripts: said aloud": 0.65}
LINE_ALARMS = ("spelling: letters", "spelling: runs", "lookalike: capitals")
COMMON = 5                                  # a word in this many journal names says nothing by itself
PROMPT = "task: sentence similarity | query: "


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def names_of(mark, readings, kind="names"):
    typed = [n.strip() for n in (mark["text"] or "").split(" + ")] if kind == "names" else []
    read_out = (reading_of(mark, readings) or {}).get(kind, [])
    return [n for n in dict.fromkeys(typed + read_out) if compact(n)]


def reading_of(mark, readings):
    # A client mark in the background file points at a corpus picture, and has an id of its own.
    return readings.get(str(mark["id"])) or readings.get(Path(mark["image"] or "").stem)


def load_readings(paths):
    """{mark id: {names, lines, status}}. Lines are the taglines and pack text, whole and single words joined up."""
    found = {}
    for path in paths:
        for row in read(path):
            entry = found.setdefault(str(row["id"]), {"names": [], "lines": [], "status": row["status"]})
            named = [(re.sub(r"<[^>]*>", " ", n), role) for n, role in zip(row["names"] or [], row["role"] or [])]
            lines = [n for n, role in named if role == "other"]
            entry["names"] += [n for n, role in named if role != "other"]
            entry["lines"] += lines + [" ".join(n for n in lines if len(n.split()) == 1)]
    return found


def telling(line, common):
    """A line worth comparing: short, and with a word that is not in everyday use."""
    words = normalise(line).split()
    return len(words) <= 6 and any(len(w) > 2 and w not in common and not w.isdigit() for w in words)


def all_alarms(models):
    import torch
    from .learned_matcher import BUCKETS, SIZE, Learned, Tuned
    from .name_matchers import Indic
    vectors = SavedVectors(models / "vectors", "embeddinggemma-2")
    learned = Learned("safety net: trained on conflicts")
    learned.model = torch.nn.ModuleDict({"runs": torch.nn.EmbeddingBag(BUCKETS, SIZE, mode="sum"),
                                         "weight": torch.nn.Embedding(BUCKETS, 1)})
    learned.model.load_state_dict(torch.load(models / "learned.pt"))
    tuned = Tuned("safety net: tuned embeddings", vectors)
    tuned.map = np.load(models / "map.npy")
    return [m for _, m in name_alarms()] + [
        Vectors("lookalike: drawn name", drawn_names), Indic("Indian scripts"), TwoWordIdea("meaning: two-word ideas"), Vectors("meaning", vectors),
        SplitWords("meaning: shared word", SameIdea("", vectors), "best"), learned, tuned]


def embed_missing(names, models, embedder):
    """Adds vectors for names, and for their single words, that have none."""
    folder = models / "vectors"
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
    np.save(folder / "embeddinggemma-2.npy", np.concatenate([old, new.astype(old.dtype)]))
    (folder / "names.json").write_text(json.dumps(known + wanted, ensure_ascii=False), encoding="utf-8")
    _embedded_names.cache_clear()


def in_latin(name):
    letters = [c for c in latin(name) if c.isalnum()]
    return len(letters) >= 2 and all(c.isascii() or "LATIN" in unicodedata.name(c, "") for c in letters)


def cannot_judge(alarm, name):
    """Why this alarm leaves a name alone, or None."""
    size = len(compact(name))
    if size < 1:
        return "no name"
    if alarm.startswith(("main word", "sound")) and size < 3 or alarm != "short code" and size < 2:
        return "too short: left to the short code alarm"
    if alarm.startswith("lookalike") and not in_latin(name):
        return "not in Latin letters"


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
    skip = np.array([bool(cannot_judge(alarm.name, n)) for n in names])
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
    return budgets[0] if alarm in NETS else budgets[1]


def shared_cut_off(tails, budget, past):
    """The score that keeps these clients, taken together, to the budget."""
    ranked = np.sort(tails.ravel())[::-1]
    return float(ranked[min(int(budget * past / APPLICATIONS_A_WEEK * len(tails)), len(ranked) - 1)])


def cut_offs(alarm, names, tails, budget, past, shared):
    """One cut-off a client name: the shared one, or the client's own closest past names if that is lower."""
    own = tails[:, min(int(np.ceil(budget * past / APPLICATIONS_A_WEEK)), KEPT - 1)].copy()
    # The journal types no name in Indian letters, so such a client has no close earlier names to go by.
    own[[not in_latin(n) for n in names]] = np.inf
    return np.maximum(np.minimum(shared[alarm][f"{budget:g}"], own), FLOOR.get(alarm, 1e-6))


def calibrate(alarms, models, journal, budgets):
    usual = json.loads((models / "calibration-clients.json").read_text(encoding="utf-8"))
    right = [Mark(str(i), n) for i, n in enumerate(journal)]
    saved = models / "cutoffs.json"
    shared = json.loads(saved.read_text()) if saved.exists() else {}
    for alarm in alarms:
        tails = tails_of(alarm, usual, right, len(journal))
        for budget in {budget_for(alarm.name, b) for b in budgets}:
            shared.setdefault(alarm.name, {})[f"{budget:g}"] = shared_cut_off(tails, budget, len(journal))
        print(alarm.name, shared[alarm.name], flush=True)
    saved.write_text(json.dumps(shared, indent=1))


def failure(mark, readings):
    """What went wrong with a mark before any alarm saw it, or None."""
    if mark["image"] or not mark["text"]:
        found = reading_of(mark, readings)
        if found is None:
            return "picture not read"
        if found["status"] not in ("text", "no_text"):
            return f"reader status: {found['status']}"


def write_coverage(path, alarms, sides, readings):
    """Returns how many marks failed."""
    failed = set()
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["side", "mark_id", "alarm", "state", "why"])
        for side, marks in sides.items():
            for mark in marks:
                wrong, names = failure(mark, readings), names_of(mark, readings)
                if wrong:
                    failed.add((side, mark["id"]))
                for alarm in alarms:
                    reasons = [cannot_judge(alarm.name, n) for n in names] or ["no name"]
                    judged = None in reasons
                    # A typed name can be judged even when its picture was not read, but the mark still counts as failed.
                    out.writerow([side, mark["id"], alarm.name, "failed" if wrong else "judged" if judged else "cannot judge",
                                  wrong or ("" if judged else reasons[0])])
    return len(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", type=Path, required=True)
    for name in ("--corpus", "--week", "--out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--part", choices=("open", "heldout"), default="open")
    parser.add_argument("--readings", nargs="*", default=[])
    parser.add_argument("--budgets", nargs="+", default=["2,0.2"])
    parser.add_argument("--embedder", default="google/embeddinggemma-2")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--allow-failed", action="store_true")
    parser.add_argument("--alarms", default="", help="only alarms with this in their name")
    args = parser.parse_args()
    budgets = [tuple(map(float, b.split(","))) for b in args.budgets]
    journal = json.loads((args.models / "journal-names.json").read_text(encoding="utf-8"))

    def chosen():                               # only after embed_missing: they open the saved vectors
        return [a for a in all_alarms(args.models) if args.alarms in a.name]

    if args.calibrate:
        usual = json.loads((args.models / "calibration-clients.json").read_text(encoding="utf-8"))
        embed_missing(usual + journal, args.models, args.embedder)
        return calibrate(chosen(), args.models, journal, budgets)
    if not (args.corpus and args.week and args.out):
        parser.error("--corpus, --week and --out are needed, except with --calibrate")

    readings = load_readings(args.readings)
    common = {w for w, n in Counter(w for name in journal for w in set(normalise(name).split())).items() if n >= COMMON}
    marks = {m["id"]: m for m in read(args.corpus / args.part / "marks.jsonl")}
    week_marks = read(args.week / "marks.jsonl")
    portfolio_marks = read(args.corpus / "background" / f"clients-{args.part}.jsonl")
    all_pairs = read(args.corpus / args.part / "pairs.jsonl")

    def application(mark):
        """[(name, is it only a smaller line)]"""
        names = names_of(mark, readings)
        return [(n, False) for n in names] + [(n, True) for n in names_of(mark, readings, "lines") if n not in names and telling(n, common)]

    clients_of = {p["client_id"]: names_of(marks[p["client_id"]], readings) for p in all_pairs}
    right_of = {p["application_id"]: application(marks[p["application_id"]]) for p in all_pairs}
    pairs = [p for p in all_pairs if clients_of[p["client_id"]] and right_of[p["application_id"]]]
    week = [w for w in ((m["id"], application(m)) for m in week_marks) if w[1]]
    portfolio = [c for c in ((m["id"], names_of(m, readings)) for m in portfolio_marks) if c[1]]

    # One list of names a side. Pairs, portfolio and week keep the places of their names.
    in_pairs = list(dict.fromkeys(p["client_id"] for p in pairs)), list(dict.fromkeys(p["application_id"] for p in pairs))
    client_names, client_first = places([c[1] for c in portfolio] + [clients_of[i] for i in in_pairs[0]])
    right_flat, right_first = places([[(n, False)] for n in journal] + [w[1] for w in week] + [right_of[i] for i in in_pairs[1]])
    right_names, is_line = [n for n, _ in right_flat], np.array([line for _, line in right_flat])
    client_at = {i: client_first[len(portfolio) + n] for n, i in enumerate(in_pairs[0])}
    right_at = {i: right_first[len(journal) + len(week) + n] for n, i in enumerate(in_pairs[1])}
    cells = np.array([(client_at[p["client_id"]] + a, right_at[p["application_id"]] + b, n) for n, p in enumerate(pairs)
                      for a in range(len(clients_of[p["client_id"]])) for b in range(len(right_of[p["application_id"]]))])
    owner_c = np.repeat(np.arange(len(portfolio)), [len(c[1]) for c in portfolio])
    owner_w = np.repeat(np.arange(len(week)), [len(w[1]) for w in week])
    these = slice(len(journal), len(journal) + len(owner_w))
    print(f"{len(pairs)} pairs with a name on both sides; {len(client_names)} client names x {len(right_names)} names", flush=True)
    embed_missing(client_names + right_names, args.models, args.embedder)
    alarms = chosen()

    args.out.mkdir(parents=True, exist_ok=True)
    sides = {"client": portfolio_marks, "week": week_marks,
             "pairs": [marks[i] for i in dict.fromkeys(i for p in all_pairs for i in (p["client_id"], p["application_id"]))]}
    failed = write_coverage(args.out / "coverage.csv", alarms, sides, readings)
    shared = json.loads((args.models / "cutoffs.json").read_text())
    files, writers = [], {}
    for b in budgets:
        folder = args.out / f"{b[0]:g}-{b[1]:g}"
        folder.mkdir(parents=True, exist_ok=True)
        opened = [open(folder / f, "w", encoding="utf-8", newline="") for f in ("pairs.csv", "week.csv")]
        files += opened
        writers[b] = [csv.writer(f) for f in opened]
        writers[b][0].writerow(["pair_id", "alarm", "tripped", "score"])
        writers[b][1].writerow(["client_id", "application_id", "alarm", "score"])

    right = [Mark(str(i), n) for i, n in enumerate(right_names)]
    for alarm in alarms:
        on_pairs, on_week = np.zeros(len(cells), np.float32), np.zeros((len(owner_c), len(owner_w)), np.float32)

        def visit(start, block):
            if alarm.name not in LINE_ALARMS:
                block[:, is_line] = 0
            mine = (cells[:, 0] >= start) & (cells[:, 0] < start + len(block))
            on_pairs[mine] = block[cells[mine, 0] - start, cells[mine, 1]]
            high = min(start + len(block), len(owner_c))
            if start < high:
                on_week[start:high] = block[:high - start, these]

        tails = tails_of(alarm, client_names, right, len(journal), visit)
        for b in budgets:
            cut = cut_offs(alarm.name, client_names, tails, budget_for(alarm.name, b), len(journal), shared)
            strength = np.zeros(len(pairs), np.float32)
            np.maximum.at(strength, cells[:, 2], on_pairs / cut[cells[:, 0]])
            writers[b][0].writerows((p["pair_id"], alarm.name, int(s >= 1), f"{s:.3f}") for p, s in zip(pairs, strength))
            against = on_week / cut[:len(owner_c)][:, None]
            trips = {}
            for c, w in zip(*np.nonzero(against >= 1)):
                key = portfolio[owner_c[c]][0], week[owner_w[w]][0]
                trips[key] = max(trips.get(key, 0), against[c, w])
            writers[b][1].writerows((*key, alarm.name, f"{s:.3f}") for key, s in trips.items())
        print(alarm.name, flush=True)
    for f in files:
        f.close()
    if failed:
        print(f"{failed} marks have a picture that was not read: see {args.out / 'coverage.csv'}", file=sys.stderr)
        if not args.allow_failed:
            sys.exit(1)


if __name__ == "__main__":
    main()
