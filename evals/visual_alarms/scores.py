"""Normalised scores for one check, wherever they are needed.

A raw likeness means little by itself: a plain word mark is "like" thousands of others. So each score is
compared with the 200 neutral marks most like the client, and the 200 neutral clients most like the application,
and expressed in standard deviations above them. Neutral marks come from journal issue 2291, which is in no test.
"""
import json
import pickle
import re
from dataclasses import dataclass

import numpy as np

from .common import CORPUS, SOURCES, WORK, jsonl, key, load

SYMBOLS, LETTERS = ["sym0", "sym1", "sym2"], ["txt", "txt0"]
CROPS = ["c0", "c1", "c2", "c3", "c4", "L", "R", "T"]
PIECES = ["bart", "bsym0", "bsym1", "k0", "k1", "k2", "k3", "b0", "b1", "b2", "b3", "bL", "bR", "bT"]
# check: (looks of the client, looks of the application). DRAWING is the logo with its words painted out.
CHECKS = {
    "whole": [(["full"], ["full"])],
    "turned": [(["full", "gray", "flip", "r90", "r180", "r270", "inv"], ["full", "gray"])],
    "drawing": [("DRAWING", "DRAWING")],
    "drawing-in-whole": [("DRAWING", ["full"]), (["full"], "DRAWING")],
    "crop": [(["full", "sym0"], SYMBOLS + CROPS), (SYMBOLS + CROPS, ["full", "sym0"])],
    "lettering": [(LETTERS, LETTERS)],
    "plain-whole": [(["bfull"], ["bfull"])],
    "plain-piece": [(["bfull"], PIECES), (PIECES, ["bfull"])],
    "piece-piece": [(PIECES, PIECES)],
}


@dataclass(eq=False)
class Mark:
    id: str
    image: str | None  # key of the picture
    text: str | None

    @property
    def kind(self):  # I: picture, T: typed name
        return "I" if self.image else "T"


def journal(source):
    out = [Mark(m["id"], key(source, m["id"]) if m.get("image") else None, m.get("text")) for m in jsonl(SOURCES[source] / "marks.jsonl")]
    return [m for m in out if m.image or (m.text or "").strip()]


class Data:
    """The neutral week, the real week, and one part of the corpus. The part's answers are never read here."""

    def __init__(self, part="open"):
        self.part, source, self.roles = part, "open" if part == "open" else "held", load("store/roles.json")
        self.lettering = load("store/lettering.json")
        neutral, self.week = journal("w1"), journal("w2")
        self.neutral = {k: [m for m in neutral if m.kind == k] for k in "IT"}
        chosen = set(self.roles["cal"])
        pick = sorted(np.random.default_rng(11).choice(len(self.neutral["T"]), 500, replace=False))
        self.neutral_clients = {"I": [m for m in self.neutral["I"] if m.image in chosen], "T": [self.neutral["T"][i] for i in pick]}
        self.pairs = jsonl(CORPUS / part / "pairs.jsonl")
        self.marks = {m["id"]: Mark(m["id"], key(source, m["id"]) if m["image"] else None, m["text"]) for m in jsonl(CORPUS / part / "marks.jsonl")}
        watch = jsonl(CORPUS / f"background/clients-{part}.jsonl")
        self.watch = [Mark(m["id"], self.roles[part + "_bg"].get(m["id"]), m["text"]) for m in watch]
        self.brand = {m["id"]: m["brand"] for m in watch}
        self._same = {}

    def name(self, mark):
        text = " ".join(self.lettering[mark.image][1]) if mark.image else mark.text or ""
        return re.sub(r"[\W_]+", "", text.casefold())

    def same_name(self, kinds):
        """Neutral pairs that read alike are probably one owner filing twice, so they do not count as false trips."""
        from rapidfuzz import fuzz, process
        if kinds not in self._same:
            ours, theirs = self.neutral_clients[kinds[0]], self.neutral[kinds[1]]
            same = process.cdist([self.name(m) for m in ours], [self.name(m) for m in theirs], scorer=fuzz.ratio, workers=-1, dtype=np.uint8) >= 80
            for i, mark in enumerate(ours):
                if len(self.name(mark)) < 3:
                    same[i] = False
            place = {id(m): j for j, m in enumerate(theirs)}
            for i, mark in enumerate(ours):
                if id(mark) in place:
                    same[i, place[id(mark)]] = True
            self._same[kinds] = same
        return self._same[kinds]


class Vectors:
    def __init__(self, model, data, project=None):
        z = np.load(WORK / f"vec/{model}.npz")
        self.v = z["v"].astype(np.float32)
        if project is not None:
            self.v = self.v @ project
            self.v /= np.linalg.norm(self.v, axis=1, keepdims=True)
        self.at = {pair: i for i, pair in enumerate(zip(z["id"], z["view"]))}
        self.lettering = data.lettering
        self.drawn = {t: i for i, t in enumerate(load("store/drawn_names.json"))}
        text = WORK / f"vec/{model}_text.npz"
        self.texts, self.text_at = None, {}
        if text.exists():
            t = np.load(text)
            self.texts, self.text_at = {k: t[k].astype(np.float32) for k in ("raw", "logo")}, {n: i for i, n in enumerate(t["id"])}

    def looks(self, marks, wanted):
        """Vectors for these looks, and which mark each belongs to."""
        rows, owner = [], []
        for j, m in enumerate(marks):
            if not m.image:
                found = [self.at.get((f"rend{s}__{self.drawn[m.text]}", "full")) for s in (0, 1)] if m.text in self.drawn else []
            elif wanted == "DRAWING":  # a wordless logo is its own drawing; a words-only logo has none
                found = [self.at.get((m.image, "art"))]
                if found == [None] and not self.lettering[m.image][0]:
                    found = [self.at.get((m.image, "full"))]
            else:
                found = [self.at.get((m.image, w)) for w in wanted]
            found = [f for f in found if f is not None]
            rows += found
            owner += [j] * len(found)
        return self.v[rows], np.array(owner, int)

    def typed(self, marks, prompt):
        there = [j for j, m in enumerate(marks) if not m.image and m.text in self.text_at]
        return self.texts[prompt][[self.text_at[marks[j].text] for j in there]], np.array(there, int)


def best(a, owner_a, n_a, b, owner_b, n_b):
    """Highest similarity over every pair of looks, for each pair of marks."""
    out = np.full((n_a, n_b), np.nan, np.float32)
    if len(owner_a) and len(owner_b):
        starts = lambda o: np.flatnonzero(np.r_[True, np.diff(o) > 0])
        sa, sb = starts(owner_a), starts(owner_b)
        s = np.concatenate([np.maximum.reduceat(a @ b[i:i + 20000].T, sa, axis=0) for i in range(0, len(b), 20000)], 1)
        out[np.ix_(owner_a[sa], owner_b[sb])] = np.maximum.reduceat(s, sb, axis=1)
    return out


def picture_check(vectors, check):
    def f(clients, applications):
        scores = [best(*vectors.looks(clients, c), len(clients), *vectors.looks(applications, a), len(applications)) for c, a in CHECKS[check]]
        return np.fmax.reduce(scores)
    return f


def name_check(vectors, prompt):
    """A typed name against a picture, or another typed name, with no drawing step."""
    side = lambda marks: vectors.looks(marks, ["full", "txt"]) if marks[0].image else vectors.typed(marks, prompt)
    return lambda clients, applications: best(*side(clients), len(clients), *side(applications), len(applications))


def tile_check(model, field):
    z = np.load(WORK / f"vec/patch_{model}.npz")
    table, c, a = z[field], {k: i for i, k in enumerate(z["C"])}, {k: i for i, k in enumerate(z["A"])}
    return lambda clients, applications: table[np.ix_([c[m.image] for m in clients], [a[m.image] for m in applications])].astype(np.float32)


NO_DRAWING = re.compile(r"\b(logo|text|words?|script|letters?|lettering|typography|monogram|font|calligraphy|name|numbers?|abstract|initials|signature|brand)\b")


def nameable(answer):
    """The one thing drawn, or nothing when the model could only say "logo" or "stylised letters"."""
    subject = re.search(r'"subject"\s*:\s*"([^"]*)', answer)
    return bool(subject and subject[1].strip() and not NO_DRAWING.search(subject[1].lower()))


def idea_check(model, field):
    """What a vision model says is drawn, in words, against the same for the other mark or against its typed name."""
    z, names = np.load(WORK / "vec/desc.npz"), {t: i for i, t in enumerate(load("store/texts.json"))}
    clear = {k for k, answer in load("vec/describe.json").items() if nameable(answer)}
    at, said, typed = {k: i for i, k in enumerate(z["id"]) if k in clear}, z[f"{model}_{field}"].astype(np.float32), z[f"{model}_names"].astype(np.float32)

    def side(marks):
        there = [j for j, m in enumerate(marks) if (m.image in at if m.image else m.text in names)]
        rows = [said[at[marks[j].image]] if marks[j].image else typed[names[marks[j].text]] for j in there]
        return np.stack(rows) if rows else np.zeros((0, said.shape[1]), np.float32), np.array(there, int)
    return lambda clients, applications: best(*side(clients), len(clients), *side(applications), len(applications))


def spread(scores, k=200):
    """Mean and spread of the k most similar neutral marks, for each row."""
    x = np.where(np.isnan(scores), -9, scores)
    k = min(k, x.shape[1] - 1)
    x = np.partition(x, x.shape[1] - k, axis=1)[:, -k:]
    x = np.ma.masked_less(x, -8)
    return x.mean(1).filled(np.nan), np.maximum(x.std(1).filled(np.nan), 1e-3)


def normal(scores, ours, theirs):
    return 0.5 * ((scores - ours[0][:, None]) / ours[1][:, None] + (scores - theirs[0][None]) / theirs[1][None])


def everything(data, f, kinds):
    """Normalised scores of check f: {"cal": {kinds: neutral x neutral}, "pair": {pair_id: (kinds, score)}, "week": {kinds: (scores, client ids, application ids)}}"""
    out = {"cal": {}, "pair": {}, "week": {}}
    for ab in kinds:
        ours, theirs = data.neutral_clients[ab[0]], data.neutral[ab[1]]

        def scored(clients, applications, raw=None):
            raw = f(clients, applications) if raw is None else raw
            return normal(raw, spread(f(clients, theirs)), spread(f(ours, applications).T))

        neutral = np.where(data.same_name(ab), np.nan, f(ours, theirs))
        out["cal"][ab] = normal(neutral, spread(neutral), spread(neutral.T))
        pairs = [p for p in data.pairs if data.marks[p["client_id"]].kind + data.marks[p["application_id"]].kind == ab]
        if pairs:
            c, a = (list(dict.fromkeys(p[side] for p in pairs)) for side in ("client_id", "application_id"))
            s, ci, ai = scored([data.marks[i] for i in c], [data.marks[i] for i in a]), {i: n for n, i in enumerate(c)}, {i: n for n, i in enumerate(a)}
            for p in pairs:
                v = float(s[ci[p["client_id"]], ai[p["application_id"]]])
                if v == v:
                    out["pair"][p["pair_id"]] = (ab, v)
        clients, applications = [m for m in data.watch if m.kind == ab[0]], [m for m in data.week if m.kind == ab[1]]
        if clients:
            out["week"][ab] = (scored(clients, applications), [m.id for m in clients], [m.id for m in applications])
    return out


def cutoff(neutral, strictness):
    """The score a neutral client mark passes this many times in a neutral week, on average."""
    x = np.where(np.isnan(neutral), -99, neutral).ravel()
    n = int(round(strictness * len(neutral)))
    return float(np.partition(x, -n - 1)[-n - 1])


def cached(data, name, make):
    path = WORK / f"sc/{data.part}__{name}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    out = make()
    path.write_bytes(pickle.dumps(out, protocol=4))
    return out
