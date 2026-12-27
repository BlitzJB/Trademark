"""Build the trained parts of the name alarms from known conflicts: learned.pt and map.npy.

    python -m evals.train_name_models --suites SUITE_DIR ... --journal NAMES.json --vectors DIR --exclude MARKS.jsonl ... --out DIR

Only the tuning part of each suite is used, and only its real conflicts. --exclude takes every marks file of the failure corpus:
a pair with a name that appears there is left out, or the corpus would be scoring names the models have seen. --vectors is a
folder written by embed_names.py that covers the suites and the journal names. After this, run evals.run_alarms --calibrate.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from .learned_matcher import Learned, Tuned
from .matchers import compact
from .name_matchers import SavedVectors
from .suite import Suite


def tuning_part(suite):
    """[(client name, application name)] of the conflicts whose client is in the first half of the suite's tuning part."""
    tuning, _ = suite.split(0.3)
    first, _ = suite.split(0.15)
    clients = {p.client_id for p in tuning.pairs}
    chosen, seen = [], []
    for p in tuning.pairs:
        if p.label != 1 or p.client_id not in first.marks or p.application_id in clients:
            continue
        client, application = tuning.marks[p.client_id], tuning.marks.get(p.application_id)
        if application and application.text:
            chosen.append((client.text, application.text))
    return chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--suites", nargs="+", type=Path, required=True)
    parser.add_argument("--exclude", nargs="+", type=Path, required=True)
    for name in ("--journal", "--vectors", "--out"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args()

    import torch
    known = set()
    for path in args.exclude:
        for line in path.read_text(encoding="utf-8").splitlines():
            text = json.loads(line)["text"] or ""
            known |= {compact(n) for n in [text, *text.split(" + ")]}
    pairs = [(a, b) for s in args.suites for a, b in tuning_part(Suite.load(s)) if not {compact(a), compact(b)} & known]
    names = json.loads(args.journal.read_text(encoding="utf-8"))
    print(f"{len(pairs)} conflicts to learn from", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    np.save(args.out / "map.npy", Tuned("", SavedVectors(args.vectors, "embeddinggemma-2")).train(pairs, names, steps=300, hold=0.03).map)
    torch.save(Learned().train(pairs, names, steps=300, invented=0.5).model.state_dict(), args.out / "learned.pt")


if __name__ == "__main__":
    main()
