"""One more alarm, "same pack look": the client's pack against a new mark's picture, under any name.

    python -m evals.visual_alarms.packs --out RESULTS/pack-look [--part open]

The other visual alarms measure a likeness against logos in general. Next to a logo, any two packs look alike: 43% of unrelated
packs in one goods class trip them. So here both pictures are measured against the packs of a past journal issue. Two packs must then
be closer to each other than to other packs. It speaks when either picture is a pack and the goods classes overlap, or one of them is
unknown. Mark client packs with "pack": true in their record, which is taken at its word. Otherwise the vision model decides, and it calls
about one pack in ten "symbol and words", so one recognised pack is enough. Two plain logos are left to the other alarms: next to packs, all logos look alike.

Reads the vectors and the trained layer that alarms.py uses, so it needs no model and no GPU. Writes pairs.csv and week.csv in the
corpus's shared format to a folder of its own. It adds trips and takes none away.
"""
import argparse
from pathlib import Path

import numpy as np

from .alarms import write
from .common import CORPUS, jsonl, load
from .describe import busy
from .scores import Data, Vectors, normal
from .train import layer

ALARM = "logo: same pack look"
NEAREST = 30        # past packs a picture is measured against; 10 to 60 give the same picture
# Passed by 5% of the mismatched pairs among 25 open disputes over packs. Not read off the journal, as the other cut-offs are:
# photographs in court papers resemble each other far more than journal packs do, so that would look much better than it is.
CUTOFF = 3.0


def is_pack(answer):
    """The vision model called the picture a pack, a label or a photo, or its answer was cut off by the amount of text."""
    return busy(answer, [])


def declared(part):
    """Client marks whose record says that the picture is a pack. Ask for this at intake: a model may take a plain pack for a logo."""
    files = [CORPUS / part / "marks.jsonl", *(p for name in (part, "corrected") if (p := CORPUS / f"background/clients-{name}.jsonl").exists())]
    return {m["id"] for path in files for m in jsonl(path) if m.get("pack")}


def level(pictures, packs):
    """Mean and spread of each picture's likeness to its nearest past packs."""
    if len(packs) <= NEAREST:
        raise SystemExit(f"only {len(packs)} past packs to measure against, more than {NEAREST} are needed")
    top = np.sort(pictures @ packs.T, axis=1)[:, -NEAREST:]
    return top.mean(1), np.maximum(top.std(1), 1e-3)


def pack_scores(clients, applications, packs):
    """How much closer each pair is than the two are to past packs, in standard deviations. All three are rows of unit vectors."""
    return normal(clients @ applications.T, level(clients, packs), level(applications, packs))


def same_goods(client, application):
    return not client.classes or not application.classes or bool(client.classes & application.classes)


class PackLook:
    def __init__(self, data):
        self.said, self.declared = load("vec/describe.json"), declared(data.part)
        usual = Vectors("pel", data)
        data.require("pel", usual.pictures, None)
        data.require("describe.json", self.said, None)
        self.vectors = Vectors("pel", data, layer("symbol", "pel", usual, data))
        self.packs = self.of([m for m in data.neutral["I"] if is_pack(self.said[m.image])])

    def of(self, marks):
        return self.vectors.v[[self.vectors.at[(m.image, "full")] for m in marks]]

    def shows_pack(self, mark):
        return mark.id in self.declared or is_pack(self.said[mark.image])

    def why_not(self, client, application):
        """The reason a pair is not judged, or nothing."""
        if not client.image or not application.image:
            return "no picture on one side"
        return "" if self.shows_pack(client) or self.shows_pack(application) else "neither picture is a pack"

    def scores(self, clients, applications):
        return pack_scores(self.of(clients), self.of(applications), self.packs)


def run(data):
    """Rows for pairs.csv and week.csv. A score is the margin over the cut-off."""
    look, pairs, week = PackLook(data), [], []
    judged = []
    for p in data.pairs:
        client, application = data.marks[p["client_id"]], data.marks[p["application_id"]]
        reason = look.why_not(client, application)
        if reason:
            pairs.append((p["pair_id"], ALARM, "na", "", reason))
        else:
            judged.append((p["pair_id"], client, application))
    if judged:
        # one row and one column a pair would be wasteful for many pairs, so each mark is taken once
        clients, applications = (list({m.id: m for m in side}.values()) for side in list(zip(*judged))[1:])
        table, row, column = look.scores(clients, applications), {m.id: i for i, m in enumerate(clients)}, {m.id: i for i, m in enumerate(applications)}
        for pair, client, application in judged:
            margin, same = float(table[row[client.id], column[application.id]]) - CUTOFF, same_goods(client, application)
            pairs.append((pair, ALARM, int(margin > 0 and same), round(margin, 3), "" if same else "other goods"))
    clients, applications = [m for m in data.watch if m.image], [m for m in data.week if m.image]
    if clients and applications:
        table = look.scores(clients, applications) - CUTOFF
        week = [(clients[i].id, applications[j].id, ALARM, round(float(table[i, j]), 3)) for i, j in zip(*(table > 0).nonzero())
                if same_goods(clients[i], applications[j]) and not look.why_not(clients[i], applications[j])]
    return sorted(pairs), sorted(week)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", choices=["open", "heldout"], default="open")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    pairs, week = run(Data(args.part))
    write(args.out / "pairs.csv", ["pair_id", "alarm", "tripped", "score", "reason"], pairs)
    write(args.out / "week.csv", ["client_id", "application_id", "alarm", "score"], week)


if __name__ == "__main__":
    main()
