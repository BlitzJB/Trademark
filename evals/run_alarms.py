"""Run every name alarm on a labelled part of the failure corpus and on a real journal week.

    python -m evals.run_alarms --models DIR --corpus DIR --week SUITE_DIR --out DIR [--part open]
        [--readings FILE.jsonl ...] [--budgets 2,0.2 4,1] [--calibrate]

Every name goes against every name. A mark can have several names: the typed one, each of several
joined by " + ", and whatever a logo reader read. The best of them counts.

Cut-offs. Each alarm may give BUDGET false trips a week per client name, as measured on --models
DIR/journal-names.json, names from journal issues other than the test week. It trips when either
  - the score passes the one cut-off that keeps the calibration clients to that budget, or
  - the score is as high as this client's own closest earlier journal names (names in Latin letters only).
--budgets takes pairs: one figure for the three broad alarms (NETS), one for each narrow alarm.
--calibrate works out the shared cut-offs again and saves them; it never looks at the corpus.

Writes OUT/<budgets>/pairs.csv and week.csv in the format of the corpus's score.py. The score
column is the alarm's score divided by its cut-off, so 1 or more trips.

DIR holds journal-names.json, calibration-clients.json, cutoffs.json, learned.pt, map.npy and
vectors/ (names.json and embeddinggemma-2.npy). Names without a vector are embedded and added,
with the model in --embedder.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .alarms import SameIdea, SplitWords, latin, name_alarms
from .matchers import compact, normalise
from .name_matchers import SavedVectors, Vectors, _embedded_names, drawn_names, embedding_key
from .suite import Mark

APPLICATIONS_A_WEEK = 5173
KEPT = 300                                  # closest earlier journal names kept per client
NETS = ("safety net: tuned embeddings", "safety net: trained on conflicts", "meaning")
# These hardly ever fire on English names, so a budget alone would let any faint score through.
FLOOR = {"meaning: Indian words": 0.5, "Indian scripts: said aloud": 0.65}
PROMPT = "task: sentence similarity | query: "


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def names_of(mark, readings):
    typed = [n.strip() for n in (mark["text"] or "").split(" + ")]
    # A client mark in the background file points at a corpus picture, and has an id of its own.
    read_out = readings.get(str(mark["id"])) or readings.get(Path(mark["image"] or "").stem, [])
    return [n for n in dict.fromkeys(typed + read_out) if compact(n)]


def load_readings(paths, roles=("main", "indic")):
    """{mark id: names}, from lines with id, names and role. "other" is taglines and pack text."""
    found = {}
    for path in paths:
        for row in read(path):
            names = [n for n, role in zip(row["names"] or [], row["role"] or []) if role in roles]
            found.setdefault(str(row["id"]), []).extend(names)
    return found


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
        Vectors("lookalike: drawn name", drawn_names), Indic("Indian scripts"), Vectors("meaning", vectors),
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
    return sum(c.isascii() and c.isalnum() for c in latin(name)) >= 2


def can_judge(alarm, name):
    """Single letters are left to the exact rules, pairs of letters are inside too many names, and only Latin can be drawn."""
    if alarm.startswith(("main word", "sound")):
        return len(compact(name)) > 2
    if alarm.startswith("lookalike"):
        return in_latin(name) and len(compact(name)) > 1
    return alarm == "short code" or len(compact(name)) > 1


def places(names, start=0):
    """[(mark index, name)] flattened, with the first place of each mark."""
    flat, first = [], []
    for own in names:
        first.append(start + len(flat))
        flat += own
    return flat, first


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--models", "--corpus", "--week", "--out"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--part", choices=("open", "heldout"), default="open")
    parser.add_argument("--readings", nargs="*", default=[])
    parser.add_argument("--roles", nargs="+", default=["main", "indic"], help="kinds of logo reading to use")
    parser.add_argument("--budgets", nargs="+", default=["2,0.2"])
    parser.add_argument("--embedder", default="google/embeddinggemma-2")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--alarms", default="", help="only alarms with this in their name")
    args = parser.parse_args()

    readings = load_readings(args.readings, args.roles)
    marks = {m["id"]: names_of(m, readings) for m in read(args.corpus / args.part / "marks.jsonl")}
    pairs = [p for p in read(args.corpus / args.part / "pairs.jsonl") if marks[p["client_id"]] and marks[p["application_id"]]]
    journal = json.loads((args.models / "journal-names.json").read_text(encoding="utf-8"))
    usual = json.loads((args.models / "calibration-clients.json").read_text(encoding="utf-8")) if args.calibrate else []
    week = [(m["id"], names_of(m, readings)) for m in read(args.week / "marks.jsonl")]
    week = [w for w in week if w[1]]
    portfolio = [(m["id"], names_of(m, readings)) for m in read(args.corpus / "background" / f"clients-{args.part}.jsonl")]
    portfolio = [c for c in portfolio if c[1]]

    # One list of names a side. Pairs, portfolio and week keep the places of their names.
    in_pairs = list(dict.fromkeys(p["client_id"] for p in pairs)), list(dict.fromkeys(p["application_id"] for p in pairs))
    client_names, client_first = places([[n] for n in usual] + [c[1] for c in portfolio] + [marks[i] for i in in_pairs[0]])
    right_names, right_first = places([[n] for n in journal] + [w[1] for w in week] + [marks[i] for i in in_pairs[1]])
    client_at = {i: client_first[len(usual) + len(portfolio) + n] for n, i in enumerate(in_pairs[0])}
    right_at = {i: right_first[len(journal) + len(week) + n] for n, i in enumerate(in_pairs[1])}
    cells = np.array([(client_at[p["client_id"]] + a, right_at[p["application_id"]] + b, n) for n, p in enumerate(pairs)
                      for a in range(len(marks[p["client_id"]])) for b in range(len(marks[p["application_id"]]))])
    owner_c = np.repeat(np.arange(len(portfolio)), [len(c[1]) for c in portfolio])
    owner_w = np.repeat(np.arange(len(week)), [len(w[1]) for w in week])
    here = slice(len(usual), len(usual) + len(owner_c))
    these = slice(len(journal), len(journal) + len(owner_w))
    print(f"{len(pairs)} pairs with a name on both sides; {len(client_names)} client names x {len(right_names)} names", flush=True)
    embed_missing(client_names + right_names, args.models, args.embedder)

    budgets = [tuple(map(float, b.split(","))) for b in args.budgets]
    saved = args.models / "cutoffs.json"
    cutoffs = json.loads(saved.read_text()) if saved.exists() else {}
    files = {}
    for b in budgets:
        folder = args.out / f"{b[0]:g}-{b[1]:g}"
        folder.mkdir(parents=True, exist_ok=True)
        files[b] = [csv.writer(open(folder / f, "w", encoding="utf-8", newline="")) for f in ("pairs.csv", "week.csv")]
        files[b][0].writerow(["pair_id", "alarm", "tripped", "score"])
        files[b][1].writerow(["client_id", "application_id", "alarm", "score"])

    clients, right = ([Mark(str(i), n) for i, n in enumerate(names)] for names in (client_names, right_names))
    has_latin = np.array([in_latin(n) for n in client_names])
    weekly = APPLICATIONS_A_WEEK / len(journal)
    for alarm in all_alarms(args.models):
        if args.alarms not in alarm.name:
            continue
        alarm.prepare(right)
        judged = [np.array([can_judge(alarm.name, n) for n in names]) for names in (client_names, right_names)]
        tails, on_pairs, on_week = [], np.zeros(len(cells), np.float32), np.zeros((len(owner_c), len(owner_w)), np.float32)
        for start in range(0, len(clients), 300):
            block = np.nan_to_num(alarm.scores(clients[start:start + 300], right), nan=0)
            block[~judged[0][start:start + 300]] = 0
            block[:, ~judged[1]] = 0
            mine = (cells[:, 0] >= start) & (cells[:, 0] < start + 300)
            on_pairs[mine] = block[cells[mine, 0] - start, cells[mine, 1]]
            low, high = max(start, here.start), min(start + 300, here.stop)
            if low < high:
                on_week[low - here.start:high - here.start] = block[low - start:high - start, these]
            earlier = block[:, :len(journal)]
            tails.append(-np.sort(-np.partition(earlier, -KEPT, axis=1)[:, -KEPT:], axis=1))
        alarm.right = None
        tails = np.concatenate(tails)
        for b in budgets:
            budget = b[0] if alarm.name in NETS else b[1]
            spare = budget / weekly                               # false trips allowed over all earlier names
            if args.calibrate:
                ranked = np.sort(tails[:len(usual)].ravel())[::-1]
                cutoffs.setdefault(alarm.name, {})[f"{budget:g}"] = float(ranked[min(int(spare * len(usual)), len(ranked) - 1)])
            shared = cutoffs[alarm.name][f"{budget:g}"]
            own = tails[:, min(int(np.ceil(spare)), KEPT - 1)].copy()
            # The journal types no name in Indian letters, so such a client has no close earlier names to go by.
            own[~has_latin] = np.inf
            cut = np.maximum(np.minimum(shared, own), FLOOR.get(alarm.name, 1e-6))
            strength = np.zeros(len(pairs), np.float32)
            np.maximum.at(strength, cells[:, 2], on_pairs / cut[cells[:, 0]])
            files[b][0].writerows((p["pair_id"], alarm.name, int(s >= 1), f"{s:.3f}") for p, s in zip(pairs, strength))
            against = on_week / cut[here][:, None]
            trips = {}
            for c, w in zip(*np.nonzero(against >= 1)):
                key = portfolio[owner_c[c]][0], week[owner_w[w]][0]
                trips[key] = max(trips.get(key, 0), against[c, w])
            files[b][1].writerows((*key, alarm.name, f"{s:.3f}") for key, s in trips.items())
        print(alarm.name, flush=True)
    if args.calibrate:
        saved.write_text(json.dumps(cutoffs, indent=1))


if __name__ == "__main__":
    main()
