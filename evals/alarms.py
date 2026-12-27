"""Separate name alarms, each looking for one kind of resemblance.

An alarm is a matcher from name_matchers.py (scores over clients and applications).
It trips when its own score passes its own cut-off, and one trip from any alarm is enough to
send a pair on to be investigated. Scores of different alarms are never blended to
decide a trip; the safety net is itself one alarm, built from several scores.
"""
import re
from collections import Counter
from os.path import commonprefix
from functools import lru_cache
from pathlib import Path

import numpy as np

from .matchers import compact, normalise
from .name_matchers import (Aligned, Compared, Grams, Indic, Inside, NameMatcher, Pronouncer, Vectors, Words, consonants,
                            folded, framed, letter_costs, sound_costs, upper)

# -- sound, the way names are respelt in India ---------------------------------------------

INDIAN_SOUND = [(r"(?<=[aeiou])h(?=[^aeiou])", ""), (r"ph", "f"), (r"ck", "k"), (r"x", "ks"), (r"qu?", "k"), (r"c(?=[eiy])", "s"), (r"c(?!h)", "k"),
                (r"ch+", "c"), (r"(?<=[bdgjklprst])h", ""), (r"w", "v"), (r"ee|ea|ie|ei", "i"),
                (r"oo|ou", "u"), (r"au|aw|av(?![aeiou])", "o"), (r"y", "i"), (r"(.)\1+", r"\1"),
                (r"(?<=[^aeiou])e$", ""), (r"(?<=[aeiou])h$", ""), (r"(.)\1+", r"\1")]


def indian_sound(name, z="j"):
    """One spelling for names that are said alike: PH/F, W/V, Z/J (or Z/S), EE/I, TH/T, doubled letters."""
    words = []
    for word in normalise(name).split():
        word = word.replace("z", z)
        for pattern, plain in INDIAN_SOUND:
            word = re.sub(pattern, plain, word)
        words.append(word)
    return "".join(words) or compact(name)


def s_for_z(name):
    return indian_sound(name, "s")


# -- lookalike letters from other alphabets -------------------------------------------------

LATIN = str.maketrans("АВЕЗИЙКМНОРСТУХЬЯІЈЅΑΒΕΖΗΙΚΜΝΟΡΤΥΧΣΛаеиорсухягпѕіјαβεικνορτυω",
                      "ABE3NNKMHOPCTYXBRIJSABEZHIKMNOPTYXEAaenopcyxrrnsijaBeikvoptuw")


def latin(name):
    """Greek and Cyrillic letters as the Latin ones they look like (И0VA is NOVA)."""
    return (name or "").translate(LATIN)


def seen(name):
    return upper(latin(name))


# -- a shared run of letters that few names have --------------------------------------------

class RareRun(NameMatcher):
    """The rarest unbroken run of letters both names contain (IVYCAP / IVYLEAF)."""
    SHORTEST, LONGEST = 3, 12

    def __init__(self, name, key=compact):
        super().__init__(name)
        self.key = key

    def _runs(self, name):
        text = self.key(name)[:40]
        return {text[i:i + n] for n in range(self.SHORTEST, self.LONGEST + 1) for i in range(len(text) - n + 1)}

    def fit(self, names):
        self.total, self.where = len(names), {}
        for i, name in enumerate(names):
            for run in self._runs(name):
                self.where.setdefault(run, []).append(i)

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            whole = max(1, len(self.key(name)))
            for run in self._runs(name):
                found = self.where.get(run)
                if found:
                    rare = np.log(self.total / len(found)) / np.log(self.total)
                    # Long runs, and runs that make up most of the client's name, say more.
                    score = rare * min(1, 0.4 + 0.1 * len(run)) * (0.5 + 0.5 * min(1, len(run) / whole))
                    row[found] = np.maximum(row[found], score)
        return out


    def why(self, client, application):
        shared = self._runs(client) & self._runs(application)
        return max(shared, key=lambda r: (len(r), -len(self.where.get(r, ()))), default="")


# -- short codes, initials and numbers ---------------------------------------------------------

NUMBERS = {word: str(i) for words in (
    "zero one two three four five six seven eight nine ten".split(),
    "zero um dois tres quatro cinco seis sete oito nove dez".split(),
    "shunya ek do teen char paanch chhe saat aath nau das".split(),
    "〇 一 二 三 四 五 六 七 八 九 十".split()) for i, word in enumerate(words)}
NUMBERS.update({"onze": "11", "doze": "12", "treze": "13", "quatorze": "14", "quinze": "15", "vinte": "20", "trinta": "30", "cem": "100",
                "sette": "7", "quattro": "4", "due": "2", "uno": "1", "tres": "3", "quatre": "4", "sieben": "7",
                "gyarah": "11", "barah": "12", "terah": "13", "chaudah": "14", "pandrah": "15", "solah": "16", "satrah": "17",
                "atharah": "18", "unnis": "19", "bees": "20", "ikkis": "21", "bais": "22", "chaubees": "24", "pachees": "25",
                "tees": "30", "chalis": "40", "pachas": "50", "pachpan": "55", "saath": "60", "sattar": "70", "assi": "80",
                "nabbe": "90", "panch": "5", "chhah": "6", "sau": "100", "hazar": "1000", "hazaar": "1000",
                "seventeen": "17", "nineteen": "19",
                "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "eighteen": "18",
                "i": "1", "ii": "2", "iii": "3", "iv": "4", "eleven": "11", "twelve": "12", "twenty": "20", "thirty": "30",
                "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
                "hundred": "100", "thousand": "1000", "first": "1", "second": "2", "third": "3", "1st": "1", "2nd": "2", "3rd": "3"})
del NUMBERS["do"]          # "do" is far more often English or Portuguese than Hindi for two
_GLUED = "|".join(sorted((w for w in NUMBERS if len(w) > 2), key=len, reverse=True))
LITTLE = {"and", "e", "of", "the", "to", "de", "da", "do", "for", "n", "by"}


def pieces(name):
    """Words with numbers written as digits, and letters parted from digits (LIV52 -> liv 52)."""
    text = re.sub(r"(?<=\w)[.'’](?=\w\b)", "", name or "")                     # D.C.M. and D'S stay whole
    text = re.sub(r"([〇一二三四五六七八九十])", r" \1 ", text)
    out = []
    for word in normalise(text).split():
        # ONETWOTHREE is 123, and 4PIZZAS is 4 PIZZAS. Short mixes such as 3M and A1 stay whole.
        glued = re.fullmatch(f"(?:{_GLUED}){{2,}}", word)
        if glued:
            out.append("".join(NUMBERS[w] for w in re.findall(_GLUED, word)))
        elif re.search(r"\d", word) and len(word) > 4:
            out += re.findall(r"\d+|[^\d]+", word)
        else:
            out.append(NUMBERS.get(word, word))
    return out


def spoken_numbers(name):
    """Numbers said in several words: PAANCH SAU PACHPAN is 555, FIVE NOT ONE is 501, SEVEN TEN is 710 or 17."""
    found, run = set(), []
    for word in normalise(name).split() + [""]:
        value = NUMBERS.get(word) if len(word) > 1 else None
        if word in ("not", "nought", "oh", "o") and run:
            run.append("0")
        elif word == "and" and run:
            continue
        elif value is not None:
            run.append(value)
        else:
            if len(run) > 1:
                total = part = 0
                for v in map(int, run):
                    if v == 1000:
                        total, part = total + max(part, 1) * v, 0
                    elif v == 100:
                        part = max(part, 1) * v
                    else:
                        part += v
                found |= {str(total + part), "".join(run)}
            run = []
    return found


class ShortCode(NameMatcher):
    """Exact rules for initials, codes of up to three characters, and numbers."""

    def _views(self, name):
        words = pieces(name)
        core = [w for w in words if w not in LITTLE] or words
        whole = "".join(core)
        initials = "".join(w[0] for w in core) if len(core) > 1 else ""
        # THE TIMES OF INDIA is known as TOI: the little words can count too, and a first THE need not.
        every = "".join(w[0] for w in words)
        others = {i for i in (every, every[words[:1] == ["the"]:]) if len(i) > 2} - {initials}
        # A run of single letters is one code: D & D is DD.
        joined, run = set(), ""
        for w in core + ["  "]:
            if len(w) == 1:
                run += w
            else:
                joined.add(run)
                run = ""
        tokens = {w for w in core if len(w) <= 3 or any(c.isdigit() for c in w)} | joined
        tokens |= spoken_numbers(name)
        for word in core:
            tokens |= set(re.findall(r"\d{2,}", word))
        return whole, initials, {t for t in tokens if len(t) > 1 or t.isdigit()}, re.sub(r"\d+", "#", whole), others

    def _keys(self, name):
        whole, initials, tokens, shape, others = self._views(name)
        return {("whole", whole), ("initials", initials), ("shape", shape)} | {("token", t) for t in tokens} | {("initials", i) for i in others}

    def fit(self, names):
        self.total, self.index = len(names), {}
        for i, name in enumerate(names):
            for key in self._keys(name):
                self.index.setdefault(key, []).append(i)

    def _tries(self, name):
        """[(kind, key, weight)] to look for among the applications."""
        whole, initials, tokens, shape, others = self._views(name)
        tries = [("whole", whole, 1.0)]
        if 2 <= len(whole) <= 5:
            tries.append(("initials", whole, 0.95))
        if len(initials) > 1:
            tries.append(("whole", initials, 0.95))
        tries += [("whole", i, 0.95) for i in others]
        tries += [("token", i, 0.9) for i in {initials} | others if len(i) > 2]       # DELHI PUBLIC SCHOOL / DPS INTERNATIONAL
        if len(initials) > 2:
            tries.append(("initials", initials, 0.5))
        if "#" in shape and len(shape) > 2:
            tries.append(("shape", shape, 0.9))
        for token in tokens:
            if len(token) == 1:
                continue
            tries.append(("token", token, 0.9 if token == whole else 0.75))
            if token.isdigit() and len(token) >= 3:              # HAYWARDS 5000 / COX 5001
                tries += [("token", str(int(token) + step), 0.7) for step in (-1, 1)]
            if len(token) > 1 and token.isalpha():
                tries.append(("initials", token, 0.7))           # SF SPORT / SERENO FASHION
        if len(whole) <= 3:
            tries.append(("token", whole, 0.9))
        return [t for t in tries if t[1]]

    def why(self, client, application):
        keys = self._keys(application)
        kind, key, _ = max((t for t in self._tries(client) if t[:2] in keys), key=lambda t: t[2], default=("", "", 0))
        return f"{kind} {key}".strip()

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            for kind, key, weight in self._tries(name):
                found = self.index.get((kind, key))
                if found:
                    rare = np.log(self.total / len(found)) / np.log(self.total)
                    row[found] = np.maximum(row[found], weight * (0.5 + 0.5 * rare))
        return out


class Reversed(NameMatcher):
    """Another matcher with the two sides changed over: the application's main word in the client's name."""

    def __init__(self, name, matcher):
        super().__init__(name)
        self.matcher = matcher

    def fit(self, names):
        self.right = names
        self.matcher.fit(names)            # only for how rare each word is
        self.keys = [max(normalise(n).split() or ["?"], key=self.matcher.words._rarity) for n in names]

    def compare(self, names):
        from rapidfuzz import fuzz
        from rapidfuzz.process import cdist
        left = [compact(n) for n in names]
        inside = cdist(left, self.keys, scorer=fuzz.partial_ratio, workers=-1, dtype=np.float32)
        lengths = np.minimum.outer([len(n) for n in left], [len(k) for k in self.keys])
        rare = np.array([self.matcher.words._rarity(k) for k in self.keys], dtype=np.float32)
        return inside * np.minimum(1, lengths / 4) * (0.5 + 0.5 * rare)

    def why(self, client, application):
        return self.matcher.why(application, client)


class SameStart(NameMatcher):
    """The two names begin alike, and few names begin that way (IVYCAP VENTURES / IVY GROWTH)."""

    def fit(self, names):
        self.total, self.where = len(names), {}
        for i, name in enumerate(names):
            text = compact(name)
            for n in range(3, min(len(text), 15) + 1):
                self.where.setdefault(text[:n], []).append(i)

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            text, first = compact(name), len((normalise(name).split() or ["?"])[0])
            for n in range(3, min(len(text), 15) + 1):
                found = self.where.get(text[:n])
                if not found:
                    break
                rare = np.log(self.total / len(found)) / np.log(self.total)
                row[found] = np.maximum(row[found], rare * min(1, 0.4 + 0.1 * n) * (0.5 + 0.5 * min(1, n / max(first, 3))))
        return out

    def why(self, client, application):
        return commonprefix([compact(client), compact(application)])


# -- Indian scripts, said aloud -----------------------------------------------------------------------

VOICES = {0x0900: "hi", 0x0980: "bn", 0x0A00: "pa", 0x0A80: "gu", 0x0B00: "or", 0x0B80: "ta", 0x0C00: "te", 0x0C80: "kn", 0x0D00: "ml"}


def script(name):
    """The start of the Unicode block of the first Indian letter, or 0."""
    return next((ord(c) & ~0x7F for c in name or "" if ord(c) & ~0x7F in VOICES), 0)


class SaidAcrossScripts(NameMatcher):
    """English said by an English voice against an Indian script said by a voice of that language (GLOBE / குளோப்)."""

    def __init__(self, name):
        super().__init__(name)
        self.voices = {0: Pronouncer("en-us"), **{block: Pronouncer(v) for block, v in VOICES.items()}}
        self.near, self.near_unvoiced = (Aligned("", lambda said: said, sound_costs) for _ in range(2))

    def _said(self, name):
        said = self.voices[script(name)](name).replace(" ", "")
        for a, b in (("ʈ", "t"), ("ɖ", "d"), ("ɭ", "l"), ("ʋ", "v"), ("ɾ", "r"), ("ɹ", "r"), ("ɡ", "g"), ("ɳ", "n"), ("ɨ", ""), ("ɪ", "i"),
                     ("ʊ", "u"), ("ɔ", "o"), ("ɑ", "a"), ("ʌ", "a"), ("ə", "a"), ("ɐ", "a"), ("ɛ", "e"), ("ʰ", ""), ("ʱ", "")):
            said = said.replace(a, b)
        return re.sub(r"(.)\1", r"\1", said).replace("g", "ɡ")

    @staticmethod
    def _unvoiced(said):
        """Tamil writes K and G, P and B, T and D, S and J with one letter each."""
        return said.translate(str.maketrans("ɡbdʒz", "kptʃs"))

    def fit(self, names):
        self.other = np.array([script(n) for n in names])
        said = [self._said(n) for n in names]
        self.near.fit(said)
        self.near_unvoiced.fit([self._unvoiced(s) for s in said])

    def compare(self, names):
        mine, said = np.array([script(n) for n in names])[:, None], [self._said(n) for n in names]
        tamil = (mine == 0x0B80) | (self.other == 0x0B80)
        near = np.where(tamil, self.near_unvoiced.compare([self._unvoiced(s) for s in said]), self.near.compare(said))
        return near * (mine != self.other)


# -- meaning of Indian words -----------------------------------------------------------------------------

class IndianWords(NameMatcher):
    """Indian words in Latin letters against their English meaning, or another Indian word for it (NEELKAMAL / BLUE LOTUS).

    Trade words and words that very many names have say little, so SONA BRAND is nearly as close to BANGARAM as SONA is.
    """
    TRADE = set("chhap chaap chap brand marka mark super new royal premium special".split())
    OFTEN = 60                 # an untranslated word in this many names counts as a trade word

    def __init__(self, name):
        super().__init__(name)
        self.indian, self.english, self.meanings, self.count = {}, {}, [], 0
        self.often = Counter()
        for indian, english in self._lines("indian_words.txt"):
            for word in indian:
                self.indian.setdefault(indian_sound(word), set()).add(self.count)
            for word in english:
                self.english.setdefault(word, set()).add(self.count)
            self.meanings.append(" ".join(english))
            self.count += 1
        for indian, (idea, *_) in self._lines("indian_words_more.txt"):
            if idea not in self.english:
                self.english[idea] = {self.count}
                self.meanings.append(idea)
                self.count += 1
            for word in indian:
                self.indian.setdefault(indian_sound(word), set()).update(self.english[idea])

    @staticmethod
    def _lines(file):
        for line in (Path(__file__).parent / file).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                yield tuple(part.split() for part in line.split("="))

    def _look(self, word):
        """[(ideas, is it Indian)] for a word, or for the two or three Indian words it is made of."""
        plain = word[:-1] if word.endswith("s") and word[:-1] in self.english else word
        if plain in self.english:
            return [(self.english[plain], False)]
        said = indian_sound(word)
        if said in self.indian:
            return [(self.indian[said], True)]
        if len(said) > 6:
            for i in range(3, len(said) - 2):
                if said[:i] in self.indian and said[i:] in self.indian:
                    return [(self.indian[said[:i]], True), (self.indian[said[i:]], True)]
            for ending in ("i", "a"):
                if said + ending in self.indian:
                    return [(self.indian[said + ending], True)]
        for i in range(3, len(plain) - 2):
            if plain[:i] in self.english and plain[i:] in self.english:         # SUNLIGHT
                return [(self.english[plain[:i]], False), (self.english[plain[i:]], False)]
        return []

    @lru_cache(maxsize=None)
    def _ideas(self, name):
        found, unknown, words = [], 0, normalise(name).split()
        only_trade = all(w in self.TRADE for w in words)
        for word in words:
            looked = self._look(word) if word not in self.TRADE or only_trade else []
            found += looked
            if not looked and len(word) > 2:
                unknown += 0.1 if word in self.TRADE or self.often[word] >= self.OFTEN else 1
        return found, unknown

    def fit(self, names):
        self.often = Counter(w for n in names for w in set(normalise(n).split()))
        self._ideas.cache_clear()
        self.right = [self._ideas(n) for n in names]
        self.having = {}
        for i, (found, _) in enumerate(self.right):
            for ideas, indian in found:
                for idea in ideas:
                    self.having.setdefault((idea, indian), set()).add(i)

    def _others(self, idea, indian):
        """Names with this idea, unless both sides say it in English."""
        found = self.having.get((idea, True), set())
        return found | self.having.get((idea, False), set()) if indian else found

    def compare(self, names):
        total = len(self.right)
        out = np.zeros((len(names), total), dtype=np.float32)
        for row, name in zip(out, names):
            found, unknown = self._ideas(name)
            mine = [set().union(*(self._others(i, indian) for i in ideas)) for ideas, indian in found]
            for i in set().union(*mine):
                shared = sum(i in m for m in mine)
                theirs = len(self.right[i][0]) + self.right[i][1]
                row[i] = 2 * shared / (len(found) + unknown + theirs)
        return out

    def why(self, client, application):
        mine, theirs = (set().union(*(ideas for ideas, _ in self._ideas(n)[0])) for n in (client, application))
        return ", ".join(self.meanings[i] for i in sorted(mine & theirs))


# -- the list --------------------------------------------------------------------------------------

class InsideBySound(NameMatcher):
    """One of the client's words, respelt, somewhere inside the application (CONTA LINX / LYNXBET)."""

    def fit(self, names):
        self.words = Words("", None, "best")
        self.words.fit(names)
        self.right = [indian_sound(n) for n in names]

    def compare(self, names):
        from rapidfuzz import fuzz
        from rapidfuzz.process import cdist
        split, starts = [], []
        for name in names:
            words = normalise(name).split() or ["?"]
            main = max(words, key=self.words._rarity)
            starts.append(len(split))
            split += [main] + [w for w in words if len(w) >= 4 and w != main]
        rare = np.array([self.words._rarity(w) for w in split], dtype=np.float32)[:, None]
        said = [indian_sound(w) for w in split]
        inside = cdist(said, self.right, scorer=fuzz.partial_ratio, workers=-1, dtype=np.float32)
        # partial_ratio also finds the shorter name inside the longer one: only the client's word counts here.
        lengths = np.minimum(1, np.array([[len(r) for r in self.right]]) / np.array([[len(w)] for w in said]))
        whole = cdist(said, self.right, scorer=fuzz.ratio, workers=-1, dtype=np.float32)
        by_word = (inside * lengths * (0.4 + 0.6 * rare) + 0.1 * whole) / 100
        return np.maximum.reduceat(by_word, starts, axis=0)

    def why(self, client, application):
        from rapidfuzz import fuzz
        said = indian_sound(application)
        return max(normalise(client).split() or [""], key=lambda w: (len(w) >= 4) * fuzz.partial_ratio(indian_sound(w), said) * self.words._rarity(w))


def is_stem(name):
    """MC- or -PE: a hyphen at one end of a few letters."""
    return bool(re.fullmatch(r"[^\W\d_]{2,8}-|-[^\W\d_]{2,8}", name or ""))


class MovedPart(NameMatcher):
    """What ends one word begins the other (MANKIND / KINDPAN, WINTECH / TECHWIN)."""
    SHORTEST = 4

    def _ends(self, name):
        """{part: longest word it begins or ends}, for the first and last letters of each word."""
        first, last = {}, {}
        for word in normalise(name).split():
            for n in range(self.SHORTEST, len(word)):
                first[word[:n]] = min(len(word), first.get(word[:n], 99))
                last[word[-n:]] = min(len(word), last.get(word[-n:], 99))
        return first, last

    def fit(self, names):
        self.total, self.first, self.last = len(names), {}, {}
        for i, name in enumerate(names):
            for ends, index in zip(self._ends(name), (self.first, self.last)):
                for part, length in ends.items():
                    index.setdefault(part, []).append((i, length))

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            first, last = self._ends(name)
            for mine, theirs in ((first, self.last), (last, self.first)):
                for part, length in mine.items():
                    for i, other in theirs.get(part, ()):
                        row[i] = max(row[i], len(part) / max(length, other))
        return out

    def why(self, client, application):
        (first, last), (their_first, their_last) = self._ends(client), self._ends(application)
        return max((first.keys() & their_last.keys()) | (last.keys() & their_first.keys()), key=len, default="")


# What the swaps of an Indian accent or alphabet cost, where any other letter costs 1.
ACCENT = {frozenset(pair): cost for pairs, cost in (("vb fp sj sc jc bp dt gk ao ei yj", 0.15), ("vp bf iy zj zs uo ae ai lr", 0.35)) for pair in pairs.split()}


def accent(name):
    """A name in one spelling, whatever its script, for a comparison under accent_costs (VIVO / BHIBHO)."""
    parts = re.findall(r"[\u0900-\u0d7f]+|[^\u0900-\u0d7f]+", normalise(Indic._whole(name)).replace(" ", ""))
    said = "".join(_read_indian(p) if script(p) else "".join(c for c in latin(p).lower() if c.isascii()) for p in parts)
    return re.sub(r"^i(?=s[kptcmnl])", "", indian_sound(said) if said else "")           # ISKOOL, ISTAAR


def _read_indian(word):
    from indic_matching.sounds import fine_keys
    return fine_keys(word)[0]


def accent_costs():
    symbols = "abcdefghijklmnopqrstuvwxyz0123456789"
    swap = np.array([[0 if a == b else ACCENT.get(frozenset((a, b)), 0.6 if a in "aeiou" and b in "aeiou" else 1) for b in symbols]
                     for a in symbols], dtype=np.float32)
    return list(symbols), swap, None


class MovedSyllables(NameMatcher):
    """A long word turned round at any point, or its three or more syllables in another order (VOLINI / LIVONI)."""
    SHORTEST = 5

    def _keys(self, name):
        for word in {*normalise(name).split(), compact(name)}:
            if len(word) >= self.SHORTEST:
                yield min(word[i:] + word[:i] for i in range(len(word))), word
                syllables = re.findall(r"[^aeiou\d]*[aeiou]+(?:[^aeiou\d]+$)?", indian_sound(word)) if word.isascii() else []
                if len(syllables) >= 3:
                    yield tuple(sorted(syllables)), word

    def fit(self, names):
        self.total, self.having = len(names), {}
        for i, name in enumerate(names):
            for key, word in self._keys(name):
                self.having.setdefault(key, []).append((i, word))

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            for key, word in self._keys(name):
                row[[i for i, other in self.having.get(key, ()) if other != word]] = 1
        return out

    def why(self, client, application):
        theirs = dict(self._keys(application))
        return next((f"{word} / {theirs[key]}" for key, word in self._keys(client) if theirs.get(key, word) != word), "")


class SaidDigit(NameMatcher):
    """A digit inside a word, read aloud in English or Hindi (EKTA / 1TA)."""
    DIGITS = {"0": "zero o shunya", "1": "ek one", "2": "do two to", "3": "teen tin three tri", "4": "char chau four for", "5": "panch five",
              "6": "chhe six", "7": "saat sat seven", "8": "aath eight ate", "9": "nau nav nava nine", "10": "das dash ten"}

    def _read(self, name):
        found = re.fullmatch(r"([a-z]*)(\d{1,2})([a-z]*)", compact(name))
        if not found or found[2] not in self.DIGITS or len(found[1] + found[3]) < 2:
            return set()
        return {indian_sound(found[1] + word + found[3]) for word in self.DIGITS[found[2]].split()}

    def fit(self, names):
        self.total, self.said, self.read = len(names), {}, {}
        for i, name in enumerate(names):
            self.said.setdefault(indian_sound(name), []).append(i)
            for key in self._read(name):
                self.read.setdefault(key, []).append(i)

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            row[self.read.get(indian_sound(name), [])] = 1
            for key in self._read(name):
                row[self.said.get(key, [])] = 1
        return out

    def why(self, client, application):
        return ", ".join(sorted((self._read(client) & {indian_sound(application)}) | (self._read(application) & {indian_sound(client)})))


class FamilyStem(NameMatcher):
    """The start or end a client gives all its names, listed by the client as MC- or -PE (MC- / MCSLEEP)."""
    REST = 3                   # letters the rest of the word needs

    def fit(self, names):
        self.words = [normalise(n).split() for n in names]

    def _made_with(self, stem, words):
        part = compact(stem)
        fits = str.endswith if stem.startswith("-") else str.startswith
        return next((w for w in words if fits(w, part) and len(w) >= len(part) + self.REST), "")

    def compare(self, names):
        return np.array([[bool(is_stem(n) and self._made_with(n, words)) for words in self.words] for n in names], dtype=np.float32)

    def why(self, client, application):
        return self._made_with(client, normalise(application).split())


class TwoWordIdea(NameMatcher):
    """One Indian word whose meaning takes two English words (POORNIMA / FULL MOON)."""

    def _look(self, name):
        from indic_matching.matcher import _stem, concepts
        from indic_matching.sounds import tokens
        words = tokens(Indic._whole(name))
        pairs = {" ".join(map(_stem, two)) for two in zip(words, words[1:])}
        ideas = {}
        for word in words:
            for meaning, weight in concepts(word).items():
                if meaning.count(" ") == 1:
                    ideas[meaning] = max(weight / len(words), ideas.get(meaning, 0))
        return pairs, ideas, len(words)

    def fit(self, names):
        self.total, self.pairs, self.ideas = len(names), {}, {}
        for i, name in enumerate(names):
            pairs, ideas, count = self._look(name)
            for pair in pairs:
                self.pairs.setdefault(pair, []).append((i, 2 / count))
            for idea, weight in ideas.items():
                self.ideas.setdefault(idea, []).append((i, weight))

    def compare(self, names):
        """How much of each name the shared idea makes up, averaged over the two names."""
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            pairs, ideas, count = self._look(name)
            for mine, theirs in (({p: 2 / count for p in pairs}, self.ideas), (ideas, self.pairs)):
                for idea, weight in mine.items():
                    for i, other in theirs.get(idea, ()):
                        row[i] = max(row[i], (weight + other) / 2)
        return out

    def why(self, client, application):
        (pairs, ideas, _), (their_pairs, their_ideas, _) = self._look(client), self._look(application)
        return ", ".join(sorted((pairs & their_ideas.keys()) | (ideas.keys() & their_pairs)))


class SameIdea(Vectors):
    """Single words that mean the same but are spelt differently (LOBO / WOLF), for use inside Words."""
    UNRELATED = 0.87           # cosine that unrelated words rarely pass with embeddinggemma-2

    def fit(self, names):
        super().fit(names)
        self.spelt = names

    def compare(self, names):
        from rapidfuzz import fuzz
        from rapidfuzz.process import cdist
        near = np.clip((super().compare(names) - self.UNRELATED) / (1 - self.UNRELATED), 0, 1)
        near[cdist(names, self.spelt, scorer=fuzz.ratio, workers=-1, dtype=np.float32) >= 60] = 0
        return 0.4 + 0.6 * near                                       # Words counts from 0.4


class SplitWords(Words):
    """Words, after parting words that were run together (KIDSPARK is KIDS PARK)."""
    OFTEN = 5                  # a part has to be a word in at least this many names

    def fit(self, names):
        counts = Counter(w for n in names for w in set(normalise(n).split()))
        self.known = {w for w, k in counts.items() if k >= self.OFTEN and len(w) >= 3}
        super().fit([self.parted(n) for n in names])

    def parted(self, name):
        out = []
        for word in normalise(name).split():
            cuts = [i for i in range(3, len(word) - 2) if word[:i] in self.known and word[i:] in self.known]
            i = max(cuts, key=lambda i: min(i, len(word) - i), default=0) if word not in self.known else 0
            out += [word[:i], word[i:]] if i else [word]
        return " ".join(out)

    def compare(self, names):
        return super().compare([self.parted(n) for n in names])

    def why(self, client, application):
        return super().why(self.parted(client), self.parted(application))


class Share(Compared):
    """A rapidfuzz scorer as a share from 0 to 1, for use inside Words."""

    def compare(self, names):
        return super().compare(names) / 100


def name_alarms():
    """(kind, matcher) for every alarm that needs no saved vectors or training."""
    from rapidfuzz import fuzz
    english = Pronouncer("en-us")

    def said(name):
        return english(name).replace(" ", "")

    return [
        ("spelling", Compared("spelling: letters", compact, fuzz.ratio)),
        ("spelling", Grams("spelling: runs", framed, (2, 4), "char")),
        ("spelling", Compared("spelling: consonants", consonants, fuzz.ratio)),
        ("sound", Aligned("sound: English", said, sound_costs)),
        ("sound", Compared("sound: Indian respelling", indian_sound, fuzz.ratio)),
        ("sound", Words("sound: shared word", Aligned("", said, sound_costs), "best")),
        ("sound", Words("sound: shared word, Indian respelling", Share("", indian_sound, fuzz.ratio), "best")),
        ("sound", Words("sound: shared word, S for Z", Share("", s_for_z, fuzz.ratio), "best")),
        ("sound", Words("sound: shared word, Indian accent", Aligned("", accent, accent_costs), "best")),
        ("sound", Aligned("sound: Indian accent", accent, accent_costs)),
        ("sound", SaidDigit("sound: digit read aloud")),
        ("lookalike", Aligned("lookalike: capitals", seen, letter_costs)),
        ("lookalike", Aligned("lookalike: small letters", lambda n: seen(n).lower(), lambda: letter_costs(True))),
        ("lookalike", Grams("lookalike: folded letters", lambda n: folded(latin(n)), (2, 4))),
        ("mainword", Words("main word: shared", fuzz.ratio, "best")),
        ("mainword", SplitWords("main word: shared, parted", fuzz.ratio, "best")),
        ("mainword", Words("main word: covered", fuzz.ratio, "cover")),
        ("mainword", Inside("main word: inside")),
        ("mainword", InsideBySound("main word: inside, respelt")),
        ("mainword", Reversed("main word: other way round", Inside(""))),
        ("mainword", RareRun("main word: rare run")),
        ("mainword", MovedPart("main word: moved part")),
        ("mainword", SameStart("main word: same start")),
        ("mainword", MovedSyllables("main word: moved syllables")),
        ("mainword", FamilyStem("family stem")),
        ("shortcode", ShortCode("short code")),
        ("script", SaidAcrossScripts("Indian scripts: said aloud")),
        ("meaning", IndianWords("meaning: Indian words")),
    ]


# A conflict each alarm has to catch in every run. An alarm that misses its own is broken, whatever else it finds.
PLANTS = {
    "spelling: letters": ("GLUCOVITA", "GLUVITA"),
    "spelling: runs": ("GLUCOVITA", "GLUCOVITTA"),
    "spelling: consonants": ("ZANDOPRIM", "ZENDAPROM"),
    "sound: English": ("KWIKFLOW", "QUICKFLOE"),
    "sound: Indian respelling": ("PHOOLWATI", "FULVATI"),
    "sound: shared word": ("KWIKFLOW TOOLS", "QUICKFLOE PAINTS"),
    "sound: shared word, Indian respelling": ("PHOOLWATI TOOLS", "FULVATI PAINTS"),
    "sound: shared word, S for Z": ("ZIVANTA TOOLS", "SIVANTA PAINTS"),
    "sound: shared word, Indian accent": ("VOLTIVA TOOLS", "BHOLTIBHA"),
    "sound: Indian accent": ("VOLTIVA", "BHOLTIBHA"),
    "sound: digit read aloud": ("EKTARA", "1TARA"),
    "lookalike: capitals": ("NOVAREX", "И0VAREX"),
    "lookalike: small letters": ("modernix", "rnodemix"),
    "lookalike: folded letters": ("NOVAREX", "N0VAREX"),
    "lookalike: drawn name": ("NOVAREX", "N0VAREX"),
    "main word: shared": ("ZIVANTA TOOLS", "ZIVANTA PAINTS"),
    "main word: shared, parted": ("ZIVANTA TOOLS", "ZIVANTA PAINTS"),
    "main word: covered": ("ZIVANTA", "ZIVANTA PAINTS"),
    "main word: inside": ("ZIVANTA", "ROYALZIVANTA"),
    "main word: inside, respelt": ("CONTA LINX", "LYNXBET"),
    "main word: other way round": ("ROYALZIVANTA", "ZIVANTA"),
    "main word: rare run": ("ZIVANTA", "THE ZIVANLEAF"),
    "main word: moved part": ("WINTECH", "TECHWIN"),
    "main word: same start": ("ZIVANTA", "ZIVANLEAF"),
    "main word: moved syllables": ("VOLINIRA", "LIVONIRA"),
    "family stem": ("MC-", "MCSLEEP"),
    "short code": ("555", "PAANCH SAU PACHPAN"),
    "Indian scripts": ("टाटा", "TATA"),
    "Indian scripts: said aloud": ("GLOBE", "ગ્લોબ"),
    "meaning: Indian words": ("KUTHIRAI", "GHODA BRAND"),
    "meaning: two-word ideas": ("FULL MOON", "POORNIMA"),
    "meaning": ("GOLDEN EAGLE", "THE GOLD EAGLE"),
    "meaning: shared word": ("WOLF", "LOBO"),
    "safety net: tuned embeddings": ("GLUCOVITA", "GLUCOVITTA"),
    "safety net: trained on conflicts": ("GLUCOVITA", "GLUCOVITTA"),
    "weak signs together": ("SOFTIVA", "SOVTIBEL"),       # run_alarms.WEAK_SIGNS; kept last
}
