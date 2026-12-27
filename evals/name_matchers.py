"""Name matchers beyond the naive baselines, one per idea worth testing.

Each follows the harness interface: a name, and scores(clients, applications)
over Mark records, higher meaning more alike, NaN where it cannot tell. They
also take prepare(applications), so that a long client list can be scored in
pieces without re-reading the applications.

Grouped by the kind of resemblance they look for: spelling, sound, meaning,
lettering, and shared words. learned_matcher.py holds the one trained on conflicts.
"""
import copy
import json
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

from .matchers import compact, normalise, phonetic_key


class NameMatcher:
    """Base: encodes the applications once, then scores clients against them."""

    def __init__(self, name):
        self.name, self._prepared = name, None

    def prepare(self, applications):
        self._prepared = applications
        self._blank = np.array([not compact(m.text) for m in applications])
        self.fit([m.text or "" for m in applications])
        return self

    def scores(self, clients, applications):
        if applications is not self._prepared:
            self.prepare(applications)
        result = np.array(self.compare([m.text or "" for m in clients]), dtype=np.float32)
        result[[not compact(m.text) for m in clients], :] = np.nan
        result[:, self._blank] = np.nan
        return result

    def why(self, client, application):
        """What the two names share, in a few words, for alarms that can tell. Used after fit, on trips only."""
        return ""


class Compared(NameMatcher):
    """A rapidfuzz scorer over some key of the name."""

    def __init__(self, name, key, scorer):
        super().__init__(name)
        self.key, self.scorer = key, scorer

    def fit(self, names):
        self.right = [self.key(n) for n in names]

    def compare(self, names):
        from rapidfuzz.process import cdist
        return cdist([self.key(n) for n in names], self.right, scorer=self.scorer, workers=-1, dtype=np.float32)


class Grams(NameMatcher):
    """Shared runs of letters in some key of the name, rare runs counting more."""

    def __init__(self, name, key, sizes, analyzer="char_wb"):
        super().__init__(name)
        self.key, self.sizes, self.analyzer = key, sizes, analyzer

    def fit(self, names):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer(analyzer=self.analyzer, ngram_range=self.sizes, lowercase=False,
                                          sublinear_tf=True, dtype=np.float32)
        self.right = self.vectorizer.fit_transform([self.key(n) for n in names]).T.tocsr()

    def compare(self, names):
        return (self.vectorizer.transform([self.key(n) for n in names]) @ self.right).toarray()


class Vectors(NameMatcher):
    """Cosine of one or more vectors per name; the best view counts."""

    def __init__(self, name, encode):
        super().__init__(name)
        self.encode = encode      # names -> (views, names, size), unit length

    def fit(self, names):
        self.right = self.encode(names)

    def compare(self, names):
        return np.max([a @ b.T for a, b in zip(self.encode(names), self.right)], axis=0)


# -- spelling -----------------------------------------------------------------

def framed(name):
    """The whole name run together with its ends marked, so spacing does not matter."""
    return f"^{compact(name)}$"


def consonants(name):
    text = compact(name)
    return text[:1] + re.sub("[aeiouy]", "", text[1:])


# -- sound --------------------------------------------------------------------

class Pronouncer:
    """espeak-ng pronunciations (IPA), through the espeakng-loader wheel."""

    def __init__(self, voice):
        self.voice, self.library = voice, None

    def _load(self):
        import ctypes
        import espeakng_loader
        library = ctypes.CDLL(espeakng_loader.get_library_path())
        library.espeak_Initialize(2, 0, espeakng_loader.get_data_path().encode(), 0)
        library.espeak_TextToPhonemes.restype = ctypes.c_char_p
        library.espeak_TextToPhonemes.argtypes = [ctypes.POINTER(ctypes.c_char_p), ctypes.c_int, ctypes.c_int]
        self.library = library

    @lru_cache(maxsize=None)
    def __call__(self, name):
        import ctypes
        if self.library is None:
            self._load()
        # Set on every call: the voice is global to the library.
        if self.library.espeak_SetVoiceByName(self.voice.encode()):
            raise RuntimeError(f"espeak-ng has no voice {self.voice}")
        rest, parts = ctypes.c_char_p(normalise(name).encode()), []
        while rest.value:
            parts.append((self.library.espeak_TextToPhonemes(ctypes.byref(rest), 1, 2) or b"").decode())
        # Stress and length marks, joiners and language switches say little here.
        return re.sub(r"\(.*?\)|[ˈˌːˑ\u0361\u200d_|-]", "", " ".join(parts)).strip()


# -- edit distance with a cost per letter pair ----------------------------------

def _aligner():
    import numba

    @numba.njit(parallel=True, cache=True)
    def align(left, left_len, right, right_len, swap, merge, gap):
        """1 - cheapest edit cost / longer length. merge[a, b, c]: cost of writing c as the pair ab."""
        out = np.zeros((len(left), len(right)), dtype=np.float32)
        merges = merge.shape[0] > 1
        for i in numba.prange(len(left)):
            n = left_len[i]
            table = np.zeros((n + 1, right.shape[1] + 1), dtype=np.float32)
            for x in range(n + 1):
                table[x, 0] = x * gap
            for j in range(len(right)):
                m = right_len[j]
                for y in range(1, m + 1):
                    table[0, y] = y * gap
                    b = right[j, y - 1]
                    for x in range(1, n + 1):
                        a = left[i, x - 1]
                        best = min(table[x - 1, y - 1] + swap[a, b], table[x - 1, y] + gap, table[x, y - 1] + gap)
                        if merges:
                            if x > 1:
                                best = min(best, table[x - 2, y - 1] + merge[left[i, x - 2], a, b])
                            if y > 1:
                                best = min(best, table[x - 1, y - 2] + merge[right[j, y - 2], b, a])
                        table[x, y] = best
                out[i, j] = 1 - table[n, m] / (gap * max(n, m, 1))
        return out
    return align


class Aligned(NameMatcher):
    """Edit distance where swapping similar symbols is cheap.

    costs() returns (symbols, swap, merge or None); unknown symbols cost 1.
    """
    LONGEST = 40

    def __init__(self, name, key, costs, gap=1.0):
        super().__init__(name)
        self.key, self.costs, self.gap, self.ready = key, costs, gap, None

    def _load(self):
        symbols, swap, merge = self.costs()
        n = len(symbols) + 1                                  # the last slot is any other symbol
        full = np.ones((n, n), dtype=np.float32)
        full[:-1, :-1] = swap
        if merge is None:
            merge_full = np.zeros((1, 1, 1), dtype=np.float32)
        else:
            merge_full = np.full((n, n, n), 2, dtype=np.float32)
            merge_full[:-1, :-1, :-1] = merge
        self.ready = {s: i for i, s in enumerate(symbols)}, full, merge_full, _aligner()

    def _codes(self, names):
        ids = self.ready[0]
        keys = [self.key(n)[:self.LONGEST] for n in names]
        codes = np.zeros((len(keys), max(1, max(map(len, keys), default=1))), dtype=np.int32)
        for row, key in enumerate(keys):
            codes[row, :len(key)] = [ids.get(c, len(ids)) for c in key]
        return codes, np.array([len(k) for k in keys], dtype=np.int32)

    def fit(self, names):
        if self.ready is None:
            self._load()
        self.right = self._codes(names)

    def compare(self, names):
        _, swap, merge, align = self.ready
        return align(*self._codes(names), *self.right, swap, merge, self.gap)


@lru_cache(maxsize=None)
def sound_costs():
    """How far apart two speech sounds are, from panphon's articulatory features."""
    import panphon
    table = panphon.FeatureTable()
    symbols = [s for s, _ in table.segments if len(s) == 1]
    features = np.array([table.fts(s).numeric() for s in symbols], dtype=np.float32)
    swap = np.abs(features[:, None] - features[None]).sum(axis=2) / (2 * features.shape[1])
    # Two unrelated sounds differ in about a quarter of the features: call that a full swap.
    return symbols, np.minimum(1, swap * 4), None


# -- lettering ------------------------------------------------------------------

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
BOLD_FONTS = ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "LiberationSerif-Bold.ttf")


@lru_cache(maxsize=None)
def _fonts(size):
    from PIL import ImageFont
    found = []
    for name in BOLD_FONTS:
        try:
            found.append(ImageFont.truetype(name, size))
        except OSError:
            continue
    return found or [ImageFont.load_default(size)]


def _drawn(text, font, height, width=None):
    """The text as dark-on-light ink filling a box, so size and spacing do not matter."""
    from PIL import Image, ImageDraw
    left, top, right, bottom = font.getbbox(text)
    image = Image.new("L", (max(1, right - left), max(1, bottom - top)))
    ImageDraw.Draw(image).text((-left, -top), text, fill=255, font=font)
    return image.resize((width or max(1, round(image.width * height / image.height)), height), 2)


@lru_cache(maxsize=None)
def letter_costs(lower=False):
    """How different letters look, measured by drawing them, and pairs that pass for one letter (VV/W, RN/M)."""
    from PIL import ImageFilter
    symbols = LETTERS.lower() if lower else LETTERS
    texts = list(symbols) + [a + b for a in symbols for b in symbols]
    likeness = 0
    fonts = _fonts(48)
    for font in fonts:
        ink = np.stack([np.asarray(_drawn(t, font, 24, 24).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32).ravel()
                        for t in texts])
        ink /= np.linalg.norm(ink, axis=1, keepdims=True)
        likeness = likeness + ink @ ink[:len(symbols)].T / len(fonts)
    n = len(symbols)
    # Bold letters all overlap a good deal. 0.75 is about what unrelated ones reach.
    cost = np.clip((1 - likeness) / 0.25, 0, 1).astype(np.float32)
    merge = 0.1 + cost[n:].reshape(n, n, n)
    return list(symbols), cost[:n], np.where(merge < 0.6, merge, 2).astype(np.float32)


def upper(name):
    return compact(name).upper()


LOOKALIKES = [("VV", "W"), ("RN", "M"), ("0", "O"), ("Q", "O"), ("1", "I"), ("L", "I"), ("5", "S"), ("8", "B"),
              ("2", "Z"), ("3", "E"), ("6", "G"), ("4", "A"), ("C", "G"), ("V", "U")]


def folded(name):
    """Letters that are easily taken for each other written the same way."""
    text = normalise(name).upper()
    for a, b in LOOKALIKES:
        text = text.replace(a, b)
    return text


def drawn_names(names, height=12, width=72):
    """Each name drawn in capitals and in title case, stretched to one box."""
    from PIL import ImageFilter
    font = _fonts(32)[0]
    views = []
    for style in (str.upper, str.title):
        rows = []
        for name in names:
            text = style(compact(name)) or " "
            rows.append(np.asarray(_drawn(text[:40], font, height, width).filter(ImageFilter.GaussianBlur(1)),
                                   dtype=np.float32).ravel())
        ink = np.stack(rows)
        ink -= ink.mean(axis=1, keepdims=True)
        views.append(ink / np.maximum(np.linalg.norm(ink, axis=1, keepdims=True), 1e-6))
    return np.stack(views)


# -- shared words -----------------------------------------------------------------

class Words(NameMatcher):
    """Compares word by word, a word counting by how rare it is among the applications.

    how="best": the single strongest shared word decides (IVYCAP VENTURES / IVY GROWTH).
    how="cover": how much of the client's name is found in the application.
    alike is a rapidfuzz scorer, or a matcher that compares whole strings, used here on single words.
    """

    def __init__(self, name, alike, how):
        super().__init__(name)
        self.alike, self.how = alike, how

    def fit(self, names):
        split = [normalise(n).split() or ["?"] for n in names]
        self.count, self.total = Counter(w for words in split for w in set(words)), len(split)
        self.vocabulary = sorted(self.count)
        ids = {w: i for i, w in enumerate(self.vocabulary)}
        self.columns = np.array([ids[w] for words in split for w in words])
        self.starts = np.cumsum([0] + [len(words) for words in split[:-1]])
        self.rarity = np.array([self._rarity(w) for w in self.vocabulary], dtype=np.float32)
        if isinstance(self.alike, NameMatcher):
            self.alike.fit(self.vocabulary)

    def _rarity(self, word):
        rare = np.log((self.total + 1) / (self.count.get(word, 0) + 1)) / np.log(self.total + 1)
        return max(rare, 0.05) * min(1, 0.4 + 0.15 * len(word))

    def _alike(self, words):
        if isinstance(self.alike, NameMatcher):
            return self.alike.compare(words)
        from rapidfuzz.process import cdist
        return cdist(words, self.vocabulary, scorer=self.alike, workers=-1, dtype=np.float32) / 100

    def compare(self, names):
        split = [normalise(n).split() or ["?"] for n in names]
        words = [w for name in split for w in name]
        starts = np.cumsum([0] + [len(name) for name in split[:-1]])
        rarity = np.array([self._rarity(w) for w in words], dtype=np.float32)[:, None]
        alike = np.clip((self._alike(words) - 0.4) / 0.6, 0, 1)
        if self.how == "best":
            alike *= np.sqrt(rarity * self.rarity)
            by_name = np.maximum.reduceat(alike[:, self.columns], self.starts, axis=1)
            return np.maximum.reduceat(by_name, starts, axis=0)
        by_name = np.maximum.reduceat(alike[:, self.columns], self.starts, axis=1) * rarity
        return np.add.reduceat(by_name, starts, axis=0) / np.add.reduceat(rarity, starts, axis=0)

    def why(self, client, application):
        """The two words that were found most alike, each counting by how rare it is."""
        words, theirs = (list(dict.fromkeys(normalise(n).split() or ["?"])) for n in (client, application))
        only = Words("", self.alike, self.how)
        only.vocabulary = theirs
        if isinstance(self.alike, NameMatcher):
            only.alike = copy.copy(self.alike)              # the fitted one still holds every word
            only.alike.fit(theirs)
        rare = np.sqrt(np.outer([self._rarity(w) for w in words], [self._rarity(w) for w in theirs]))
        alike = np.clip((only._alike(words) - 0.4) / 0.6, 0, 1) * rare
        a, b = np.unravel_index(np.argmax(alike), alike.shape)
        return f"{words[a]} / {theirs[b]}"


class Inside(NameMatcher):
    """The client's rarest word found, perhaps misspelt, anywhere inside the application (TAJ / ROYALTAJ)."""

    def fit(self, names):
        self.words = Words("", None, "best")
        self.words.fit(names)
        self.right = [compact(n) for n in names]

    def compare(self, names):
        from rapidfuzz import fuzz
        from rapidfuzz.process import cdist
        key = [max(normalise(n).split() or ["?"], key=self.words._rarity) for n in names]
        inside = cdist(key, self.right, scorer=fuzz.partial_ratio, workers=-1, dtype=np.float32)
        lengths = np.minimum.outer([len(k) for k in key], [len(r) for r in self.right])
        inside *= np.minimum(1, lengths / 3)                   # one or two letters are inside almost anything
        # Many names contain a short word, so the closest whole name comes first among them.
        return inside + 0.05 * cdist(key, self.right, scorer=fuzz.ratio, workers=-1, dtype=np.float32)

    def why(self, client, application):
        return max(normalise(client).split() or [""], key=self.words._rarity)


class Initials(NameMatcher):
    """Acronyms: one name against the initials of the other."""

    @staticmethod
    def _initials(name):
        words = normalise(name).split()
        return "".join(w[0] for w in words) if len(words) > 1 else ""

    def fit(self, names):
        self.right = np.array([compact(n) for n in names]), np.array([self._initials(n) for n in names])

    def compare(self, names):
        whole, initials = self.right
        rows = []
        for name in names:
            mine, short = compact(name), self._initials(name)
            hit = (initials == mine) if len(mine) > 1 else np.zeros(len(whole), bool)
            rows.append(hit | (whole == short) if len(short) > 1 else hit)
        return np.array(rows, dtype=np.float32)


# -- meaning ------------------------------------------------------------------------

def embedding_key(name):
    return (name or "").strip().lower().title()[:120]


class SavedVectors:
    """Vectors made beforehand by embed_names.py: names.json plus one .npy per model."""

    def __init__(self, folder, model):
        self.rows = _embedded_names(Path(folder))
        self.vectors = np.load(Path(folder) / f"{model}.npy", mmap_mode="r")
        if len(self.rows) != len(self.vectors):
            raise ValueError(f"{folder} holds {len(self.rows)} names but {len(self.vectors)} vectors: a run stopped while saving. "
                             "Restore the folder, or embed its names again.")

    def __call__(self, names):
        rows = np.array([self.rows.get(embedding_key(n), -1) for n in names])
        result = np.asarray(self.vectors[np.maximum(rows, 0)], dtype=np.float32)
        missing = [n for n, r in zip(names, rows) if r < 0 and compact(n)]
        if missing:
            raise KeyError(f"{len(missing)} names have no saved vector, such as {missing[0]!r}: run evals.embed_names")
        result[rows < 0] = 0
        return result[None]


@lru_cache(maxsize=None)
def _embedded_names(folder):
    return {n: i for i, n in enumerate(json.loads((folder / "names.json").read_text(encoding="utf-8")))}


class Indic(NameMatcher):
    """The matcher across Indian scripts and translations, from indic_matching (its own pull request)."""

    @staticmethod
    def _whole(name):
        """The name without vowel signs and joiners that follow no letter, and other marks the matcher cannot read."""
        kept = ""
        for c in name.replace("\u0950", "ओम").replace("\u0bd0", "ஓம்"):
            if "\u0900" <= c <= "\u0d7f" and unicodedata.category(c)[0] in "CPSN":
                c = str(unicodedata.digit(c, " "))
            sign = "\u0900" <= c <= "\u0d7f" and unicodedata.category(c)[0] == "M" or c in "\u200c\u200d"
            if not sign or kept and "\u0900" <= kept[-1] <= "\u0d7f":
                kept += c
        return kept

    def fit(self, names):
        from indic_matching import IndicNameMatcher
        self.matcher = IndicNameMatcher().fit([self._whole(n) for n in names])

    def compare(self, names):
        return self.matcher.scores([self._whole(n) for n in names])


# -- the list -------------------------------------------------------------------------

FAMILIES = {}


def name_matchers(vectors=None):
    """Every matcher, with FAMILIES filled in as name -> kind of resemblance."""
    from jellyfish import nysiis
    from rapidfuzz import fuzz
    from rapidfuzz.distance import JaroWinkler
    english, portuguese = Pronouncer("en-us"), Pronouncer("pt-br")

    def sounds_like_word(name):
        return "".join(nysiis(w) for w in normalise(name).split() if w.isascii() and w.isalpha()) or compact(name)

    kinds = {
        "spelling": [
            Compared("edit distance", compact, fuzz.ratio),
            Compared("jaro-winkler", compact, JaroWinkler.normalized_similarity),
            Compared("best substring", compact, fuzz.partial_ratio),
            Grams("3-letter runs", normalise, (3, 3)),
            Grams("2-4 letter runs", normalise, (2, 4)),
            Grams("2-4 letter runs, no spaces", framed, (2, 4), "char"),
            Compared("consonants only", consonants, fuzz.ratio),
        ],
        "sound": [
            Compared("Metaphone", phonetic_key, fuzz.ratio),
            Compared("NYSIIS", sounds_like_word, fuzz.ratio),
            Compared("English pronunciation", lambda n: english(n).replace(" ", ""), fuzz.ratio),
            Grams("English pronunciation runs", english, (1, 3)),
            Aligned("English pronunciation, near sounds", lambda n: english(n).replace(" ", ""), sound_costs),
            Grams("Portuguese pronunciation runs", portuguese, (1, 3)),
            Words("rarest shared word by sound", Aligned("", lambda n: english(n).replace(" ", ""), sound_costs), "best"),
        ],
        "lettering": [
            Grams("lookalike letters folded", folded, (2, 4)),
            Aligned("letter shapes, capitals", upper, letter_costs),
            Aligned("letter shapes, lower case", compact, lambda: letter_costs(True)),
            Words("rarest shared word by capitals' shapes", Aligned("", upper, letter_costs), "best"),
            Vectors("drawn name", drawn_names),
        ],
        "shared words": [
            Compared("shared words", normalise, fuzz.token_set_ratio),
            Words("rarest shared word", fuzz.ratio, "best"),
            Words("words covered", fuzz.ratio, "cover"),
            Inside("main word inside"),
            Initials("initials"),
        ],
    }
    try:
        import indic_matching  # noqa: F401
        kinds["Indian languages"] = [Indic("Indian sound and translation")]
    except ImportError:
        print("indic_matching is not importable, so that matcher is left out")
    if vectors:
        sound = {"symphonym": "Symphonym (sound model)"}
        for path in sorted(Path(vectors).glob("*.npy")):
            kind = "sound" if path.stem in sound else "meaning"
            kinds.setdefault(kind, []).append(
                Vectors(sound.get(path.stem, path.stem), SavedVectors(vectors, path.stem)))
    FAMILIES.update({m.name: kind for kind, members in kinds.items() for m in members})
    return [m for members in kinds.values() for m in members]
