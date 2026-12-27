"""How much does choosing the checks on the open part flatter its recall?

Chooses checks from every candidate with one mechanical rule on four fifths of the cases, scores the other fifth,
and repeats with new splits. The rule adds the check that catches most new conflicts for its load, on top of the
other threads' alarms and also on its own, until a check adds next to nothing. Open part only.

    python -m evals.visual_alarms.crossval [folder of other threads' results ...]
"""
import sys

import numpy as np

from .alarms import ALARMS, STRICTER, Checks
from .curve import other_alarms
from .scores import CHECKS, Data, cutoff

PLAIN = [c for c in CHECKS if c.startswith(("plain", "piece")) or c.endswith("figure")]
USUAL = [c for c in CHECKS if c not in PLAIN and c != "turned"]


def candidates():
    out = {(check, k) for members in ALARMS.values() for check, kinds in members.items() for k in kinds}
    for m in ("pel", "so384"):
        out |= {(f"{m}{layer} {look}", "II") for layer in ("", "+safety", "+symbol") for look in USUAL + PLAIN if m == "pel" or "figure" not in look}
        out |= {(f"{m}+safety whole", k) for k in ("TI", "IT", "TT")} | {(f"{m} lettering", "TI")}
    out |= {(f"{m} whole", "II") for m in ("gemma", "qwen8b")}
    out |= {(f"{m} own-part", "II") for m in ("pel", "pel+safety", "pel+symbol", "so384", "so384+safety", "so384+symbol", "dinol")}
    out |= {(f"pel{layer} own-{look}", "II") for layer in ("", "+symbol") for look in ("boxed", "colour", "piece")} | {("dinol whole", "II"), ("dinol crop", "II")}
    out |= {(f"{m} name-{p}", k) for m in ("pel", "so384", "gemma", "qwen8b") for p in ("raw", "logo") for k in ("TI", "IT", "TT")}
    out |= {(f"{m} name-{p}", "TI") for m, p in (("pel", "pictured"), ("so384", "pictured"), ("pel", "figure"))}
    out |= {("pel own-window", "II"), ("same-object pel+symbol own-part", "II")}
    out |= {(f"idea+gemma {f}", "II") for f in ("pic", "subj", "figures")}
    return sorted(out)


def trips(checks, check, kinds, strictness):
    """(cases tripped, {(client brand, application)} tripped in the real week)"""
    data = checks.data
    s = checks.scores(check, [kinds])
    at = cutoff(s["cal"][kinds], strictness) + STRICTER.get(check, 0)
    case_of = data.first_records()
    cases = {case_of[p] for p, (_, v) in s["pair"].items() if v > at and p in case_of}
    week = set()
    if kinds in s["week"]:
        table, clients, applications = s["week"][kinds]
        week = {(data.brand[clients[i]], applications[j]) for i, j in zip(*(table > at).nonzero()) if clients[i] in data.brand}
    return cases, week


def choose(found, worth, others, least=0.2):
    """Greedy. A new conflict counts 1 if no other thread's alarm has it and 0.2 if one does; trips cost a little."""
    chosen, cases, week, left = [], set(), set(), dict(found)
    while left:
        def value(k):
            new = left[k][0] - cases
            return sum(worth.get(c, 0) * (0.2 if c in others else 1) for c in new) / (1 + len(left[k][1] - week) / 100)
        k = max(sorted(left), key=value)
        if value(k) < least:
            break
        chosen.append(k)
        more, load = left.pop(k)
        cases, week = cases | more, week | load
    return chosen


def main(folders, strictness=0.5, repeats=6):
    data = Data("open")
    checks, cases, others, _ = Checks(data), data.cases(), *other_alarms(data, folders)
    found = {c: trips(checks, *c, strictness) for c in candidates()}
    real = {c for c, v in cases.items() if v["kind"] == "conflict" and not v["constructed"]}
    worth = {c: 1 if c in real else 0.2 for c, v in cases.items() if v["kind"] == "conflict"}
    caught = lambda chosen: set().union(*(found[c][0] for c in chosen))
    print(f"{len(found)} candidate checks, {len(real)} real conflicts")
    ours = [(c, k) for members in ALARMS.values() for c, ks in members.items() for k in ks]
    everything = choose(found, worth, others)
    ids, seen, both = np.array(sorted(cases)), [], []
    for r in range(repeats):
        fold = np.random.default_rng(r).integers(0, 5, len(ids))
        got = set()
        for q in range(5):
            unseen = set(ids[fold == q])
            got |= caught(choose(found, {c: w for c, w in worth.items() if c not in unseen}, others)) & unseen
        seen.append(len(got & real)), both.append(len((got | others) & real))
    print("checks | visual alone | with the other alarms")
    print(f"our list ({len(ours)}) | {len(caught(ours) & real)} | {len((caught(ours) | others) & real)}")
    print(f"chosen by rule on every case ({len(everything)}) | {len(caught(everything) & real)} | {len((caught(everything) | others) & real)}")
    print(f"chosen by rule, scored on unseen cases | {min(seen)} to {max(seen)} | {min(both)} to {max(both)}")
    print("rule's list:", *(" ".join(c) for c in everything), sep="\n  ")


if __name__ == "__main__":
    main(sys.argv[1:])
