"""Picture alarms added after reading the filings behind the conflicts no alarm caught (evals/FILINGS.md).

  logo: name, pictured        the application's drawing shows what the client's name names. A court stopped CHETTINAD oil
                              because its label showed Hanuman, the client's name and device. Two image models compare the
                              name with the drawing, and a text model with what a vision model called each figure in it.
  logo: same figurative code  both marks carry the same rare Vienna code, the code offices give to what a logo shows.

    python -m evals.filing_picture_alarms --strictness 0.5 --out DIR      the first alarm; needs WORK from evals.visual_alarms
"""
import argparse
from pathlib import Path

import numpy as np

RARE_CODE = 0.005                         # a code on more than this share of marks says little
LETTERING_CODES = ("27.", "28.", "29.")   # lettering, inscriptions and colours, not things drawn
DRAWN = ["art", "sym0", "sym1", "sym2"]   # looks without words, so that a name spelled out does not count


def same_code(ours, theirs, share):
    """1 when the two sets of codes have a rare one in common. share: how often each code is used, from 0 to 1."""
    common = [c for c in set(ours) & set(theirs) if not c.startswith(LETTERING_CODES)]
    return max((1.0 for c in common if share.get(c, 0) <= RARE_CODE), default=0.0)


def pictured_check(vectors):
    """The client's typed name, read as "a logo with a picture of NAME", against an application's drawings."""
    from .visual_alarms.scores import best
    return lambda clients, applications: best(*vectors.typed(clients, "pic"), len(clients), *vectors.looks(applications, DRAWN), len(applications))


def main():
    from .visual_alarms.alarms import unjudged, write
    from .visual_alarms.common import WORK
    from .visual_alarms.scores import Data, Vectors, cutoff, everything, figure_name_check
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    parser.add_argument("--strictness", type=float, default=0.5)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data, pairs, week, checks = Data(args.part), {}, {}, []
    known = set(np.load(WORK / "vec/figure_words.npz")["name"])
    typed = {m.text for m in [*data.watch, *(data.marks[p["client_id"]] for p in data.pairs)] if m.kind == "T"}
    if unknown := sorted(t for t in typed if t.casefold() not in known):
        raise SystemExit(f"{len(unknown)} client names have no vector in figure_words.npz, so they would be skipped: {unknown[:5]}")
    for model in ("pel", "so384"):
        vectors = Vectors(model, data)
        vectors.texts["pic"] = np.load(WORK / f"vec/{model}_text.npz")["pic"].astype(np.float32)
        checks.append(pictured_check(vectors))
    for check in (*checks, figure_name_check()):
        scores = everything(data, check, ["TI"])
        at = cutoff(scores["cal"]["TI"], args.strictness)
        for pair, (_, score) in scores["pair"].items():
            pairs[pair] = max(pairs.get(pair, -99), score - at)
        table, clients, applications = scores["week"]["TI"]
        for i, j in zip(*(table > at).nonzero()):
            key = clients[i], applications[j]
            week[key] = max(week.get(key, -99), float(table[i, j]) - at)
    name = "logo: name, pictured"
    rows = [(p, name, int(v > 0), round(v, 3), "") for p, v in pairs.items()]
    rows += [(p, name, "na", "", why) for p, _, why in unjudged(data, {(p, name): 0 for p in pairs}, {name: {"any": ["TI", "IT"]}})]
    write(args.out / "pairs.csv", ["pair_id", "alarm", "tripped", "score", "reason"], sorted(rows))
    write(args.out / "week.csv", ["client_id", "application_id", "alarm", "score"], [(c, a, name, round(v, 3)) for (c, a), v in sorted(week.items())])


if __name__ == "__main__":
    main()
