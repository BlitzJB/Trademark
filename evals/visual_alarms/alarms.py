"""The visual alarms: which checks each one runs, how strict they are, and the shared results files.

    python -m evals.visual_alarms.alarms --strictness 0.5 --out RESULTS/visual-logos      open part
    python -m evals.visual_alarms.alarms --part heldout ...                               once, at the very end

strictness is one number for every check: how often a neutral client mark may trip it in a neutral week. The
cut-off of each check follows from it and from journal issue 2291 alone; no test case is used to set a cut-off.
Which checks are kept was decided on the open part.
"""
import argparse
import csv
from pathlib import Path

from .scores import Data, Vectors, cached, cutoff, everything, idea_check, name_check, picture_check, tile_check
from .train import layer

# alarm: {check: kinds it judges}; I is a picture, T a typed name, client first.
# model+safety and model+symbol are the two small trained layers in train.py.
ALARMS = {
    "same picture": {"pel+safety whole": ["II"], "so384+safety whole": ["II"], "so384+symbol plain-whole": ["II"], "qwen8b whole": ["II"], "gemma whole": ["II"]},
    "shared piece of a picture": {"pel+symbol plain-piece": ["II"], "pel+symbol piece-piece": ["II"], "pel+symbol drawing-in-whole": ["II"], "pel+symbol crop": ["II"]},
    "picture idea in words": {"idea+gemma pic": ["II"]},
    "typed name against logo": {"pel name-raw": ["TI", "IT"], "so384 name-logo": ["TI", "IT"], "qwen8b name-raw": ["TI", "IT"], "gemma name-raw": ["TI", "IT"]},
    "typed names, drawn": {"pel+safety whole": ["TT"], "so384+safety whole": ["TT"]},
    "typed names, not drawn": {"pel name-raw": ["TT"], "pel name-logo": ["TT"], "so384 name-logo": ["TT"],
                               "qwen8b name-raw": ["TT"], "qwen8b name-logo": ["TT"], "gemma name-raw": ["TT"], "gemma name-logo": ["TT"]},
}


class Checks:
    def __init__(self, data):
        self.data, self.vectors = data, {}

    def vectors_for(self, model, extra="", plain=False):
        name = (model, extra, plain)
        if name not in self.vectors:
            project = layer(extra, model, self.vectors_for(model), self.data) if extra else None
            self.vectors[name] = Vectors(model + ("_plain" if plain else ""), self.data, project)
        return self.vectors[name]

    def function(self, check):
        source, how = check.split(" ")
        model, _, extra = source.partition("+")
        if model == "tiles":
            return tile_check(extra, how)
        if model == "idea":
            return idea_check(extra, how)
        if how.startswith("name-"):
            return name_check(self.vectors_for(model), how[5:])
        return picture_check(self.vectors_for(model, extra, how.startswith(("plain", "piece"))), how)

    def scores(self, check, kinds):
        """One kind at a time, so a check can be cached and reused by several alarms."""
        out = {"cal": {}, "pair": {}, "week": {}}
        for ab in kinds:
            one = cached(self.data, f"{check.replace(' ', '_')}_{ab}", lambda: everything(self.data, self.function(check), [ab]))
            for part in out:
                out[part].update(one[part])
        return out


def run(data, strictness, alarms=ALARMS):
    """Rows for the shared results files. A check's margin is its score minus its cut-off; an alarm's score is its best margin."""
    checks, pairs, week, cutoffs = Checks(data), {}, {}, []
    for alarm, members in alarms.items():
        for check, kinds in members.items():
            s = checks.scores(check, kinds)
            at = {ab: cutoff(neutral, strictness) for ab, neutral in s["cal"].items()}
            cutoffs += [(alarm, check, ab, strictness, round(v, 4)) for ab, v in at.items()]
            for pair, (ab, v) in s["pair"].items():
                pairs[pair, alarm] = max(pairs.get((pair, alarm), -99), v - at[ab])
            for ab, (table, clients, applications) in s["week"].items():
                for i, j in zip(*(table > at[ab]).nonzero()):
                    k = clients[i], applications[j], alarm
                    week[k] = max(week.get(k, -99), float(table[i, j]) - at[ab])
    return pairs, week, cutoffs


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([header, *rows])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", choices=["open", "heldout"], default="open")
    ap.add_argument("--strictness", type=float, default=0.5)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    pairs, week, cutoffs = run(Data(args.part), args.strictness)
    write(args.out / "pairs.csv", ["pair_id", "alarm", "tripped", "score"], [(p, "logo: " + a, int(v > 0), round(v, 3)) for (p, a), v in sorted(pairs.items())])
    write(args.out / "week.csv", ["client_id", "application_id", "alarm", "score"], [(c, a, "logo: " + n, round(v, 3)) for (c, a, n), v in sorted(week.items())])
    # .txt, because the joint scorer reads every .csv it finds
    write(args.out / "settings" / "cutoffs.txt", ["alarm", "check", "kinds", "strictness", "cutoff"], cutoffs)


if __name__ == "__main__":
    main()
