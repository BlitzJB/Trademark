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

import numpy as np

from .common import WORK, load, model_files
from .describe import busy
from .details import DetailsCheck
from .figures import read
from .scores import BOXED, OWN_LEVEL, SYMBOLS, WINDOWS, Data, Vectors, cached, cutoff, everything, figure_name_check, figure_words_check, idea_check, look_check, name_check, objects, picture_check, same_object, same_thing_check, tile_check
from .train import layer

# alarm: {check: kinds it judges}; I is a picture, T a typed name, client first.
# model+safety and model+symbol are the two small trained layers in train.py.
ALARMS = {
    "same picture": {"pel+safety whole": ["II"], "so384+safety whole": ["II"], "so384+symbol plain-whole": ["II"], "qwen8b whole": ["II"], "gemma whole": ["II"]},
    "shared piece of a picture": {"pel+symbol plain-piece": ["II"], "pel+symbol piece-piece": ["II"], "pel+symbol drawing-in-whole": ["II"], "pel+symbol crop": ["II"],
                                  "pel+symbol own-part": ["II"], "pel+symbol own-boxed": ["II"], "pel+symbol own-colour": ["II"], "dinol own-part": ["II"],
                                  "pel+symbol own-window": ["II"], "details device-on-pack": ["II"], "details drawing-on-pack": ["II"],
                                  "same-object pel+symbol own-boxed": ["II"]},
    "picture idea in words": {"idea+gemma pic": ["II"], "idea+gemma figures": ["II"]},
    "same thing, same goods": {"same-thing same-goods": ["II"]},
    "typed name against logo": {"pel name-raw": ["TI", "IT"], "so384 name-logo": ["TI", "IT"], "qwen8b name-raw": ["TI", "IT"], "gemma name-raw": ["TI", "IT"]},
    "typed names, drawn": {"pel+safety whole": ["TT"], "so384+safety whole": ["TT"]},
    "typed names, not drawn": {"pel name-raw": ["TT"], "pel name-logo": ["TT"], "so384 name-logo": ["TT"],
                               "qwen8b name-raw": ["TT"], "qwen8b name-logo": ["TT"], "gemma name-raw": ["TT"], "gemma name-logo": ["TT"]},
}

# Added to the cut-off of these checks: more than half of their trips in a real week scored within 1 of it, and no conflict rested on
# those alone, on the open part or in 92 outside disputes.
STRICTER = {"idea+gemma pic": 1.0, "idea+gemma figures": 1.0}


class Checks:
    def __init__(self, data):
        self.data, self.vectors, self.checked, self.details = data, {}, set(), None

    def vectors_for(self, model, extra="", kind=""):
        name = (model, extra, kind)
        if name not in self.vectors:
            self.vectors = {k: v for k, v in self.vectors.items() if k[0] == model}  # one model at a time, or 16 GB is not enough
            project = layer(extra, model, self.vectors_for(model), self.data) if extra else None
            self.vectors[name] = Vectors(model, self.data, project, kind)
        return self.vectors[name]

    def function(self, check):
        if check.startswith("same-object "):
            return same_object(self.function(check[12:]), objects(self.data))
        if check == "same-thing same-goods":
            return same_thing_check(self.data)
        if check.startswith("details"):
            if not self.details:
                drawn = {k for k, look in self.vectors_for("pel").at if look == "art"} | self.data.wordless
                self.details = DetailsCheck(drawn)
            return self.details.check(check == "details drawing-on-pack")
        source, how = check.split(" ")
        model, _, extra = source.partition("+")
        if model == "tiles":
            return tile_check(extra, how)
        if check == "idea+gemma figures":
            return figure_words_check(extra)
        if check == "idea+gemma figure-name":
            return figure_name_check(extra)
        if model == "idea":
            return idea_check(extra, how)
        if how == "own-window":
            return look_check(self.vectors_for(model, extra, "windows"), self.data, OWN_LEVEL["own-device"], WINDOWS)
        if how in OWN_LEVEL:
            return look_check(self.vectors_for(model, extra, "" if how in ("own-part", "own-crop") else "figures"), self.data, OWN_LEVEL[how])
        if how == "name-pictured":
            return name_check(self.vectors_for(model), "pic", ["art", *SYMBOLS])
        if how == "name-figure":
            return name_check(self.vectors_for(model, kind="figures"), "pic", BOXED)
        if how.startswith("name-"):
            return name_check(self.vectors_for(model), how[5:])
        return picture_check(self.vectors_for(model, extra, "figures" if how.endswith("figure") else "plain" if how.startswith(("plain", "piece")) else ""), how)

    def inputs(self, check):
        """The saved files a check reads. Stops when one of them lacks a mark."""
        if check == "same-thing same-goods":
            return [WORK / "vec/figures.json", WORK / "vec/describe.json"]
        if check.startswith("same-object "):
            return [WORK / "vec/figures.json", *self.inputs(check[12:])]
        if check.startswith("details"):
            self.data.require(check, set(np.load(WORK / "vec/details.npz")["device_id"]), None)
            return [WORK / "vec/details.npz", WORK / "vec/pel.npz", Path(__file__).parent / "details.py"]
        model, _, extra = check.split(" ")[0].partition("+")
        if model in ("idea", "tiles"):
            files = {"idea": ["desc.npz", "describe.json", "figure_words.npz", "figures.json"], "tiles": [f"patch_{extra}.npz"]}[model]
            files = [WORK / "vec" / f for f in files if (WORK / "vec" / f).exists()]
            if model == "idea":
                said = load("vec/figures.json" if "figure" in check else "vec/describe.json")
                self.data.require(check, said, None)
            return files
        if model not in self.checked:
            at = self.vectors_for(model)
            self.data.require(model, at.pictures, at.text_at or None)  # some models cannot read names
            self.checked.add(model)
        if check.endswith("own-window"):
            have, said, figures = {k for k, look in self.vectors_for(model, extra, "windows").at if look == "w0"}, load("vec/describe.json"), load("vec/figures.json")
            self.data.require(check, have | {k for k in said if not busy(said[k], read(figures[k]))}, None)
        return model_files(model)

    def scores(self, check, kinds):
        """One kind at a time, so a check can be cached and reused by several alarms."""
        out = {"cal": {}, "pair": {}, "week": {}}
        for ab in kinds:
            one = cached(self.data, f"{check.replace(' ', '_')}_{ab}", self.inputs(check), lambda: everything(self.data, self.function(check), [ab]))
            for part in out:
                out[part].update(one[part])
        return out


def run(data, strictness, alarms=ALARMS):
    """Rows for the shared results files. A check's margin is its score minus its cut-off; an alarm's score is its best margin."""
    checks, pairs, week, cutoffs = Checks(data), {}, {}, []
    for alarm, members in alarms.items():
        for check, kinds in members.items():
            s = checks.scores(check, kinds)
            at = {ab: cutoff(neutral, strictness) + STRICTER.get(check, 0) for ab, neutral in s["cal"].items()}
            cutoffs += [(alarm, check, ab, strictness, round(v, 4)) for ab, v in at.items()]
            for pair, (ab, v) in s["pair"].items():
                pairs[pair, alarm] = max(pairs.get((pair, alarm), -99), v - at[ab])
            for ab, (table, clients, applications) in s["week"].items():
                for i, j in zip(*(table > at[ab]).nonzero()):
                    k = clients[i], applications[j], alarm
                    week[k] = max(week.get(k, -99), float(table[i, j]) - at[ab])
    return pairs, week, cutoffs


def unjudged(data, pairs, alarms=ALARMS):
    """[(pair, alarm, why)] for every pair of a kind the alarm judges that none of its checks could score."""
    out = []
    for alarm, members in alarms.items():
        judges = {ab for kinds in members.values() for ab in kinds}
        why = "the vision model named nothing specific in one of the pictures, or in both" if alarm in ("picture idea in words", "same thing, same goods") else "nothing to compare on one side"
        for p in data.pairs:
            client, application = data.marks[p["client_id"]], data.marks[p["application_id"]]
            if client.kind + application.kind in judges and (p["pair_id"], alarm) not in pairs:
                out.append((p["pair_id"], alarm, why))
    return out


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
    data = Data(args.part)
    pairs, week, cutoffs = run(data, args.strictness)
    rows = [(p, "logo: " + a, int(v > 0), round(v, 3), "") for (p, a), v in pairs.items()]
    rows += [(p, "logo: " + a, "na", "", why) for p, a, why in unjudged(data, pairs)]
    write(args.out / "pairs.csv", ["pair_id", "alarm", "tripped", "score", "reason"], sorted(rows, key=lambda r: r[:2]))
    write(args.out / "week.csv", ["client_id", "application_id", "alarm", "score"], [(c, a, "logo: " + n, round(v, 3)) for (c, a, n), v in sorted(week.items())])
    # .txt, because the joint scorer reads every .csv it finds
    write(args.out / "settings" / "cutoffs.txt", ["alarm", "check", "kinds", "strictness", "cutoff"], cutoffs)


if __name__ == "__main__":
    main()
