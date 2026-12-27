"""Normalised scores for one check, wherever they are needed.

A raw likeness means little by itself: a plain word mark is "like" thousands of others. So each score is
compared with the 200 neutral marks most like the client, and the 200 neutral clients most like the application,
and expressed in standard deviations above them. Neutral marks come from journal issue 2291. The constructed
and near-miss cases were partly built from that issue; leaving their copies out changes no result.
"""
import collections
import json
import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .common import CORPUS, SOURCES, WORK, fingerprint, jsonl, key, load
from .describe import busy, lettering, read as described
from .figures import read as listed

SYMBOLS, LETTERS = ["sym0", "sym1", "sym2"], ["txt", "txt0"]
CROPS = ["c0", "c1", "c2", "c3", "c4", "L", "R", "T"]
PIECES = ["bart", "bsym0", "bsym1", "k0", "k1", "k2", "k3", "b0", "b1", "b2", "b3", "bL", "bR", "bT"]
COLOUR, BOXED = [f"{k}{i}" for i in range(6) for k in "fhi"], [f"{k}{i}" for i in range(6) for k in "gmno"]  # figures.py
OWN_LEVEL = {"own-boxed": ["bfull", *BOXED], "own-colour": ["bfull", *COLOUR], "own-figure": ["bfull", *COLOUR, *BOXED],
             "own-piece": ["bfull", *PIECES], "own-all": ["bfull", *PIECES, *COLOUR, *BOXED],
             "own-part": ["full", "art", *SYMBOLS, "L", "R", "T"], "own-device": ["full", "art", *SYMBOLS], "own-crop": ["full", "art", *SYMBOLS, *CROPS]}  # each look on its own level, see look_check
WINDOWS = [f"w{i}" for i in range(300)]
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
    "colour-figure": [(COLOUR, COLOUR), (["bfull"], COLOUR), (COLOUR, ["bfull"])],
    "boxed-figure": [(BOXED, BOXED), (["bfull"], BOXED), (BOXED, ["bfull"])],
    "any-figure": [(COLOUR + BOXED, COLOUR + BOXED), (["bfull"], COLOUR + BOXED), (COLOUR + BOXED, ["bfull"])],
}


@dataclass(eq=False)
class Mark:
    id: str
    image: str | None  # key of the picture
    text: str | None
    classes: frozenset = frozenset()  # goods classes; empty means unknown

    @property
    def kind(self):  # I: picture, T: typed name
        return "I" if self.image else "T"


def journal(source):
    out = [Mark(m["id"], key(source, m["id"]) if m.get("image") else None, m.get("text"), frozenset(m.get("classes") or [])) for m in jsonl(SOURCES[source] / "marks.jsonl")]
    return [m for m in out if m.image or (m.text or "").strip()]


class Data:
    """The neutral week, the real week, and one part of the corpus. The part's answers are never read here."""

    def __init__(self, part="open"):
        self.part, source, self.roles = part, "open" if part == "open" else "held", load("store/roles.json")
        self.lettering = lettering()
        # the word finder reads nothing in 3% of logos, and half of those do have words: ask the describer before calling a logo wordless
        self.wordless = {k for k, answer in load("vec/describe.json").items() if not self.lettering[k][0] and len(described(answer)["text"]) < 2}
        neutral, self.week = journal("w1"), journal("w2")
        self.neutral = {k: [m for m in neutral if m.kind == k] for k in "IT"}
        chosen = set(self.roles["cal"])
        pick = sorted(np.random.default_rng(11).choice(len(self.neutral["T"]), 500, replace=False))
        self.neutral_clients = {"I": [m for m in self.neutral["I"] if m.image in chosen], "T": [self.neutral["T"][i] for i in pick]}
        self.pairs = jsonl(CORPUS / part / "pairs.jsonl")
        goods_files = [p for f in (part, f"clients-{part}", *(["clients-corrected"] if part == "open" else [])) if (p := CORPUS / f"classes/{f}.jsonl").exists()]
        goods = {m["id"]: frozenset(m["classes"]) for path in goods_files for m in jsonl(path)}
        self.marks = {m["id"]: Mark(m["id"], key(source, m["id"]) if m["image"] else None, m["text"], goods.get(m["id"], frozenset())) for m in jsonl(CORPUS / part / "marks.jsonl")}
        watch = jsonl(CORPUS / f"background/clients-{part}.jsonl")
        self.watch = [Mark(m["id"], self.roles[part + "_bg"].get(m["id"]), m["text"], goods.get(m["id"], frozenset())) for m in watch]
        self.brand = {m["id"]: m["brand"] for m in watch}  # the usual 100 clients, which every load figure is about
        fixed = CORPUS / "background/clients-corrected.jsonl"  # client marks from corrected records; their load is reported apart
        extra = [fixed] if part == "open" and fixed.exists() else []
        self.watch += [Mark(m["id"], key(source, Path(m["image"]).stem) if m["image"] else None, m["text"], goods.get(m["id"], frozenset())) for path in extra for m in jsonl(path)]
        self._same = {}
        self.files = [*(SOURCES[s] / "marks.jsonl" for s in ("w1", "w2")), *(CORPUS / part / f for f in ("marks.jsonl", "pairs.jsonl")),
                      CORPUS / f"background/clients-{part}.jsonl", *extra, *goods_files, *(WORK / f"store/{f}.json" for f in ("roles", "lettering", "drawn_names", "texts")), WORK / "vec/describe.json"]

    def cases(self):
        """The answers. Only for the reports, never for a cut-off."""
        return {c["case_id"]: c for c in jsonl(CORPUS / self.part / "cases.jsonl")}

    def first_records(self):
        """{pair: case} without the corrected records, which are reported on their own."""
        return {p["pair_id"]: p["case_id"] for p in self.pairs if p.get("record") != "corrected"}

    def every_mark(self):
        return [*self.neutral["I"], *self.neutral["T"], *self.week, *self.marks.values(), *self.watch]

    def require(self, what, pictures, names):
        """Stop when a mark has no vector: it would otherwise be skipped and look like a mark that never trips."""
        lost = [m.id for m in self.every_mark() if (m.image not in pictures if m.image else names is not None and m.text not in names)]
        if lost:
            raise SystemExit(f"{what}: {len(lost)} marks have no saved vector, for example {', '.join(lost[:5])}. Embed them first.")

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
    def __init__(self, model, data, project=None, kind=""):
        """kind: "" for the usual looks, "plain" for the plain-style ones, "figures" for those plus every figure alone, "windows" for the
        usual looks plus the squares of busy pictures."""
        files = [np.load(WORK / f"vec/{model}{k}.npz") for k in {"": [""], "plain": ["_plain"], "figures": ["_plain", "_figures"], "windows": ["", "_windows"]}[kind]]
        ids, looks, self.v = (np.concatenate([z[f] for z in files]) for f in ("id", "view", "v"))
        self.v = self.v.astype(np.float32)
        if project is not None:
            self.v = self.v @ project
            self.v /= np.linalg.norm(self.v, axis=1, keepdims=True)
        self.at = {pair: i for i, pair in enumerate(zip(ids, looks))}
        self.wordless = data.wordless
        self.drawn = {t: i for i, t in enumerate(load("store/drawn_names.json"))}
        text = WORK / f"vec/{model}_text.npz"
        self.texts, self.text_at = None, {}
        self.pictures = {k for k, look in self.at if look in ("full", "bfull")}
        if text.exists():
            t = np.load(text)
            self.texts, self.text_at = {k: t[k].astype(np.float32) for k in ("raw", "logo", "pic")}, {n: i for i, n in enumerate(t["id"])}

    def looks(self, marks, wanted):
        """Vectors for these looks, and which mark each belongs to."""
        rows, owner = [], []
        for j, m in enumerate(marks):
            if not m.image:
                found = [self.at.get((f"rend{s}__{self.drawn[m.text]}", "full")) for s in (0, 1)] if m.text in self.drawn else []
            elif wanted == "DRAWING":  # a wordless logo is its own drawing; a words-only logo has none
                found = [self.at.get((m.image, "art"))]
                if found == [None] and m.image in self.wordless:
                    found = [self.at.get((m.image, "full"))]
            else:
                found = [self.at.get((m.image, w)) for w in wanted]
                if "art" in wanted and "full" not in wanted and m.image in self.wordless and not any(f is not None for f in found):
                    found = [self.at.get((m.image, "full"))]  # a wordless logo of one blob is its own drawing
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


def look_check(vectors, data, looks, others=None):
    """Like picture_check, but every look is first measured against its own neutral likenesses.

    With many looks a side, the best raw match is nearly always two ordinary letters. An O resembles thousands of
    neutral pieces and a leaping cat almost none, so each look gets its own mean and spread before the best is taken.
    With others, looks of either mark are compared with others of the other mark: a device against every window of a pack."""
    levels = {}

    def level(marks, mine, neutral, theirs):
        """Per look of these marks: vectors, owner, mean and spread of its 200 closest neutral marks. The three closest are
        left out for everyone, because a neutral mark would otherwise be compared with itself."""
        key = tuple(m.image for m in marks), id(mine), id(neutral)
        if key not in levels:
            v, owner = vectors.looks(marks, mine)
            w, w_owner = vectors.looks(neutral, theirs)
            starts = np.flatnonzero(np.r_[True, np.diff(w_owner) > 0])
            mean, sd = np.zeros(len(v), np.float32), np.ones(len(v), np.float32)
            for i in range(0, len(v), 1000):
                top = -np.partition(-np.maximum.reduceat(v[i:i + 1000] @ w.T, starts, axis=1), 200, axis=1)[:, :200]
                top = -np.sort(-top, axis=1)[:, 3:]
                mean[i:i + 1000], sd[i:i + 1000] = top.mean(1), np.maximum(top.std(1), 5e-3)
            levels[key] = v, owner, mean, sd
        return levels[key]

    def one(clients, applications, mine, theirs, neutral_clients):
        v, owner, mean, sd = level(clients, mine, data.neutral["I"], theirs)
        w, w_owner, w_mean, w_sd = level(applications, theirs, neutral_clients, mine)
        out = np.full((len(clients), len(applications)), np.nan, np.float32)
        if len(v) and len(w):
            rows, columns = (np.flatnonzero(np.r_[True, np.diff(o) > 0]) for o in (owner, w_owner))
            for a, b in zip(rows, np.r_[rows[1:], len(v)]):
                s = v[a:b] @ w.T
                s = 0.5 * ((s - mean[a:b, None]) / sd[a:b, None] + (s - w_mean) / w_sd)
                out[owner[a], w_owner[columns]] = np.maximum.reduceat(s.max(0), columns)
        return out

    if others is None:
        return lambda clients, applications: one(clients, applications, looks, looks, data.neutral_clients["I"])
    # too few of the 500 neutral clients are packs, so both levels come from every neutral mark
    return lambda clients, applications: np.fmax(one(clients, applications, looks, others, data.neutral["I"]), one(clients, applications, others, looks, data.neutral["I"]))


def name_check(vectors, prompt, looks=("full", "txt")):
    """A typed name against a picture, or another typed name, with no drawing step. With prompt "pic" it asks whether the
    picture shows what the name names, so the looks must have no words in them."""
    side = lambda marks: vectors.looks(marks, looks) if marks[0].image else vectors.typed(marks, prompt)
    return lambda clients, applications: best(*side(clients), len(clients), *side(applications), len(applications))


def tile_check(model, field):
    z = np.load(WORK / f"vec/patch_{model}.npz")
    table, c, a = z[field], {k: i for i, k in enumerate(z["C"])}, {k: i for i, k in enumerate(z["A"])}
    return lambda clients, applications: table[np.ix_([c[m.image] for m in clients], [a[m.image] for m in applications])].astype(np.float32)


NO_DRAWING = re.compile(r"\b(logo|text|words?|script|letters?|lettering|typography|monogram|font|calligraphy|name|numbers?|abstract|initials|signature|brand)\b")


PLAIN_SHAPE = re.compile(r"\b(circles?|squares?|rectangles?|triangles?|lines?|ovals?|geometric|emblem|badge|shapes?|symbols?|ornament|border|frame|swirls?|banner|ribbon|icon)\b")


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


def figure_rows():
    """{picture: rows of its figures in figure_words.npz}. Generic names (circle, emblem) are left out."""
    z, rows = np.load(WORK / "vec/figure_words.npz"), {}
    for i, (k, what) in enumerate(zip(z["id"], z["what"])):
        if not NO_DRAWING.search(what) and not PLAIN_SHAPE.search(what):
            rows.setdefault(k, []).append(i)
    return rows


def figure_words_check(model):
    """The closest two figures of the two logos, by what a vision model calls them. Mostly pairs named in the same unusual
    words: a lion against another lion is too common to trip, see same_object."""
    v, rows = np.load(WORK / "vec/figure_words.npz")["v"].astype(np.float32), figure_rows()

    def side(marks):
        found = [(i, j) for j, m in enumerate(marks) for i in rows.get(m.image, [])]
        return v[[i for i, _ in found]], np.array([j for _, j in found], int)
    return lambda clients, applications: best(*side(clients), len(clients), *side(applications), len(applications))


def figure_name_check(model="gemma"):
    """A typed name against the names of the figures in a logo: LEO or LION against a drawn lion."""
    z, rows = np.load(WORK / "vec/figure_words.npz"), figure_rows()
    said, names, name_at = z["v"].astype(np.float32), z["name_v"].astype(np.float32), {n: i for i, n in enumerate(z["name"])}

    def side(marks):
        if marks[0].image:
            found = [(i, j) for j, m in enumerate(marks) for i in rows.get(m.image, [])]
            return said[[i for i, _ in found]], np.array([j for _, j in found], int)
        there = [j for j, m in enumerate(marks) if m.text.casefold() in name_at]
        return names[[name_at[marks[j].text.casefold()] for j in there]], np.array(there, int)
    return lambda clients, applications: best(*side(clients), len(clients), *side(applications), len(applications))


# words in a figure's name that do not say what it is: how it is drawn or posed, parts that many things have, and joining words
NOT_AN_OBJECT = set("""a an and at behind between by for from in inside into its of on or over the through to under up with within
abstract black blue bold bottom brown circular colorful colourful cartoon central curved dark decorative drawn double facing floral flying geometric gold golden gray green grey
half holding inner jumping large leaping left letter light line lines little lying main orange ornate outline outlined outstretched pair pink pink purple red
right running seated separate side silhouette silver simple single sitting small smiling solid standing striped styled stylised stylized three two walking wavy white yellow young
animal animals body design element elements face figure figures group hand hands head heads image motif object objects pattern people person part picture shape shaped
tail thing top
arc baby background bar box boy child colored coloured container drawing girl graphic horizontal human label leave like man mark open overlapping package packaging plus product profile shopping sign sketch structure
texture trademark woman""".split())


def objects(data):
    """{picture: the things drawn in it, as single words}, from both answers of the vision model."""
    said, figures = load("vec/describe.json"), load("vec/figures.json")
    out = {}
    for k, answer in said.items():
        names = [what for what, _ in listed(figures.get(k))] + ([described(answer)["subject"].lower()] if nameable(answer) else [])
        words = {w for n in names if not NO_DRAWING.search(n) for w in re.findall(r"[a-z]{3,}", PLAIN_SHAPE.sub(" ", n))}
        words = {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us")) else w for w in words - NOT_AN_OBJECT} - NOT_AN_OBJECT
        if words:
            out[k] = words
    return out


def same_object(check, things):
    """The same check, but only pairs whose logos show the same thing count. A lion is then measured against other lions'
    likeness, not against every logo, so a differently drawn lion needs far less likeness to trip."""
    def shown(clients, applications):
        words = {w: i for i, w in enumerate(sorted(set().union(*things.values())))}
        table = []
        for marks in (clients, applications):
            table.append(np.zeros((len(marks), len(words)), np.float32))
            for j, m in enumerate(marks):
                table[-1][j, [words[w] for w in things.get(m.image, ())]] = 1
        return table[0] @ table[1].T > 0
    f = lambda clients, applications: check(clients, applications)
    f.only = shown
    return f


def same_thing_check(data):
    """Logos that show the same thing on the same goods, however differently it is drawn. The rarer the thing in the neutral week, the
    higher the score, so the cut-off leaves out leaves and stars by itself. Unknown goods count as the same goods."""
    things = objects(data)
    seen = collections.Counter(w for m in data.neutral["I"] for w in things.get(m.image, ()))
    rare = lambda w: float(np.log(len(data.neutral["I"]) / max(1, seen[w])))

    def f(clients, applications):
        out, showing = np.full((len(clients), len(applications)), np.nan, np.float32), collections.defaultdict(list)
        for j, m in enumerate(applications):
            for w in things.get(m.image, ()):
                showing[w].append(j)
        known = [j for j, m in enumerate(applications) if m.image in things]
        for i, m in enumerate(clients):
            if m.image in things:
                out[i, known] = 0
                for w in things[m.image]:
                    for j in showing[w]:
                        if not m.classes or not applications[j].classes or m.classes & applications[j].classes:
                            out[i, j] = max(out[i, j], rare(w))
        return out
    f.absolute = True
    return f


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

        only = getattr(f, "only", lambda clients, applications: True)  # pairs the check speaks about; applied last, so the levels see every mark

        absolute = getattr(f, "absolute", False)  # the check's own score already means the same for every mark

        def scored(clients, applications):
            s = f(clients, applications) if absolute else normal(f(clients, applications), spread(f(clients, theirs)), spread(f(ours, applications).T))
            return np.where(only(clients, applications), s, np.nan)

        neutral = np.where(data.same_name(ab), np.nan, f(ours, theirs))
        out["cal"][ab] = np.where(only(ours, theirs), neutral if absolute else normal(neutral, spread(neutral), spread(neutral.T)), np.nan)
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


def cached(data, name, inputs, make):
    """Scores are saved under a hash of the marks, the weeks, the vectors and this code, so they cannot be reused for others."""
    here = Path(__file__).parent
    code = [here / f for f in ("scores.py", "train.py", "describe.py", "figures.py")]
    path = WORK / f"sc/{data.part}__{name}__{fingerprint(*data.files, *code, *inputs)}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    out = make()
    path.write_bytes(pickle.dumps(out, protocol=4))
    return out
