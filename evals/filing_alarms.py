"""Name alarms added after reading the filings behind the conflicts no alarm caught (evals/FILINGS.md).

Each one follows a reason given in a decision:
  meaning: dictionary      "translates into English as SUNRISE" (SONOP), CORCEL / STEED, FRUIT SALT / FALAXAR
  meaning: same pattern    "words denoting a color followed by a term for a bovine" (RED BULL / PINKCOW)
  short code: joined       a client's initials run together with another word (MG SPORTS / BOTINASMG)
  sound: Chinese           a Chinese name against its spelling in Latin letters (欧司朗 / AOSILANG)

    python -m evals.filing_alarms --dictionary foreign-words.tsv <the arguments of evals.run_alarms>
"""
import re
import sys
from collections import Counter
from functools import lru_cache
from itertools import product

import numpy as np

from .alarms import indian_sound
from .build_dictionary import plain
from .matchers import compact, normalise
from .name_matchers import NameMatcher

INDIAN = {"Hindi", "Marathi", "Gujarati", "Bengali", "Punjabi", "Tamil", "Telugu", "Kannada", "Malayalam", "Sanskrit", "Urdu"}
# Words that say what is sold or how it is owned, in the languages the journal uses.
FILLER = set("""the and of for by in on to de da do das dos e o a la le el los las del di y com inc ltd llc co pvt private limited company
group shop store industries enterprises products brand india indian new""".split())


@lru_cache(maxsize=None)
def english(word):
    """{idea: strength} of an English word: itself, its synonyms, what it is the adjective of, and the parts of a compound."""
    from nltk.corpus import wordnet
    base = wordnet.morphy(word) or word
    senses = wordnet.synsets(base)
    if not senses:
        return {}
    out = {base: 1.0}
    for sense in senses[:3]:
        for lemma in sense.lemmas():
            for name in [lemma.name()] + [p.name() for p in lemma.pertainyms()]:
                if name.isalpha():
                    out.setdefault(name.lower(), 0.8)
    for idea in list(out):
        for i in range(3, len(idea) - 2):                              # SUNRISE is SUN + RISE
            if len(idea) > 5 and wordnet.synsets(idea[:i]) and wordnet.synsets(idea[i:]) and wordnet.morphy(idea[:i]) == idea[:i]:
                out.setdefault(idea[:i], 0.9 * out[idea])
    return out


def bare(key):
    """Without N and M before a consonant: a nasal vowel is written with them in Latin letters (CHAND) and without in dictionaries (cad)."""
    return re.sub(r"[nm](?=[^aeiou])", "", key)


def tamil_voiced(word):
    """Tamil letters do not mark voicing: scholars write CINKAM and TANKAM, brands write SINGAM and THANGAM."""
    word = re.sub("^c(?!h)", "s", word.replace("nk", "ng").replace("nt", "nd").replace("nc", "nj"))
    between = lambda letter: rf"(?<=[aeiou]){letter}(?=[aeiou])"
    return {word, re.sub(between("p"), "b", re.sub(between("t"), "d", re.sub(between("k"), "g", word)))}


ARABIC = re.compile("[\u0600-\u06ff]")
URDU = dict(zip("بپتٹثجچخدڈذرڑزژسشصضطظغفقکكگلمنں", "bpttsjckddzrrzzsssztzgfkkkglmnn"))


def written(word):
    """The consonants Urdu writes for certain. Vowels, H, V and Y are left out, in Urdu letters and in Latin ones."""
    if ARABIC.search(word):
        return "".join(URDU.get(c, "") for c in word)
    return re.sub("[^bptsjckdzrgflmn]", "", word.replace("q", "k").replace("x", "k"))


TAPER = 0.06          # what each further meaning of a word loses


class Dictionary:
    def __init__(self, path):
        self.latin, self.said, self.urdu = {}, {}, {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                language, word, meanings = line.rstrip("\n").split("\t")
                # The first meanings are the usual ones; a word's tenth meaning says less about the name.
                meanings = [(meaning, max(0.7, 1 - TAPER * n)) for n, meaning in enumerate(meanings.split("|"))]
                if language not in INDIAN:
                    self.latin.setdefault(word, {}).setdefault(language, []).extend(meanings)
                    continue
                # Scholars write the sound CH as C.
                for key in {indian_sound(re.sub("c(?!h)", "ch", w)) for w in {word} | (tamil_voiced(word) if language == "Tamil" else set())}:
                    self.said.setdefault(key, {}).setdefault("Indian", []).extend(meanings)
                if language == "Urdu" and len(written(word)) > 1:
                    self.urdu.setdefault(written(word), []).extend(meanings)
        self.bare = {}
        for key, found in self.said.items():
            self.bare.setdefault(bare(key), []).append(found)

    def entries(self, word):
        """{language: meanings} for a word as written, or as an Indian word is said."""
        if ARABIC.search(word):
            found = self.urdu.get(written(word))
            return {"Indian": found} if found else {}
        if not word.isascii():
            from indic_matching.sounds import fine_keys, script_of
            keys = list(fine_keys(word)) if script_of(word) != "latn" else []
        else:
            keys = [indian_sound(word)] if len(word) > 2 else []
        out = dict(self.latin.get(word, {}))
        for key in keys:
            out.update(self.said.get(key, {}))
        if not english(word):
            found = [m for key in keys for table in self.bare.get(bare(key), []) for ms in table.values() for m in ms]
            if found:
                out["Indian"] = out.get("Indian", []) + found
        return out

    @lru_cache(maxsize=None)
    def ideas(self, word):
        """[(ideas in English, ideas by translation)], one item for each word a run-together name is made of."""
        found = self._one(word)
        if found[0] or found[1] or len(word) < 6:
            return [found] if found[0] or found[1] else []
        best = []
        for i in range(3, len(word) - 2):
            left, right = word[:i], word[i:]
            shared = set(self.entries(left)) & set(self.entries(right))
            if shared or english(left) and english(right):
                best.append((min(i, len(word) - i), [self._one(left), self._one(right)]))
        whole = indian_sound(word)
        for i in range(3, len(whole) - 2):                               # FALAXAR is PHAL + KSHAR: a joining A is dropped
            left = whole[:i] if whole[:i] in self.said else whole[:i].rstrip("a")
            if len(left) > 2 and left in self.said and whole[i:] in self.said:
                best.append((min(i, len(whole) - i) - 0.5, [({}, self._ideas(self.said[left])), ({}, self._ideas(self.said[whole[i:]]))]))
        return max(best, key=lambda b: b[0])[1] if best else []

    def _one(self, word):
        return english(word), self._ideas(self.entries(word))

    @staticmethod
    def _ideas(entries):
        out = {}
        for meanings in entries.values():
            for meaning, weight in meanings:
                for idea, strength in (english(meaning) or {meaning: 1.0}).items():
                    out[idea] = max(out.get(idea, 0), strength * weight)
        return out


LONE_PIECE = 0.6      # what is left of a match on one piece of a longer word


def whole(ideas, used):
    """For each idea, whether every piece of the word it came from has a partner. COLGATE cut into COL + GATE often matches by its
    GATE alone, and that says little; REISOLAR and KING SUN match by both pieces."""
    missing = {ideas[k][2] for k in range(len(ideas)) if k not in used}
    return [n not in missing for _, _, n in ideas]


class Translated(NameMatcher):
    """How much of both names is the same idea, said in different languages. English against English is left to other alarms."""

    def __init__(self, name, dictionary):
        super().__init__(name)
        self.dictionary = dictionary

    @lru_cache(maxsize=None)
    def _words(self, name):
        words = [w for w in normalise(name).split() if w not in FILLER and len(w) > 2] or normalise(name).split()
        found = [(n, idea) for n, w in enumerate(words) for idea in (self.dictionary.ideas(plain(w)) or [({}, {})])]
        return [(same, foreign, n) for n, (same, foreign) in found]

    def fit(self, names):
        self.right = [self._words(n) for n in names]
        self.having, seen = {}, Counter()
        for i, words in enumerate(self.right):
            for w, (same, foreign, _) in enumerate(words):
                for kind, ideas in enumerate((same, foreign)):
                    for idea, strength in ideas.items():
                        self.having.setdefault((idea, kind), []).append((i, w, strength))
            seen.update({idea for same, foreign, _ in words for idea in (*same, *foreign)})
        self.rarity = {idea: np.log(len(names) / k) / np.log(len(names)) for idea, k in seen.items()}

    def compare(self, names):
        out = np.zeros((len(names), len(self.right)), dtype=np.float32)
        for row, name in zip(out, names):
            mine, hits = self._words(name), {}
            for c, (same, foreign, _) in enumerate(mine):
                for kind, ideas in enumerate((same, foreign)):
                    for idea, strength in ideas.items():
                        for other in ((1,) if kind == 0 else (0, 1)):
                            for i, a, theirs in self.having.get((idea, other), ()):
                                score = strength * theirs * (0.4 + 0.6 * self.rarity[idea]) * (1 if kind != other else 0.8)
                                pairs = hits.setdefault(i, {})
                                pairs[c, a] = max(pairs.get((c, a), 0), score)
            for i, pairs in hits.items():
                used_c, used_a, taken = set(), set(), []
                for (c, a), score in sorted(pairs.items(), key=lambda p: -p[1]):
                    if c not in used_c and a not in used_a:
                        used_c.add(c), used_a.add(a)
                        taken.append((c, a, score))
                whole_c, whole_a = whole(mine, used_c), whole(self.right[i], used_a)
                scores = [score * (1 if whole_c[c] and whole_a[a] else LONE_PIECE) for c, a, score in taken]
                total, top = sum(scores), max(scores)
                covered = 2 * total / (len(mine) + len(self.right[i]))
                row[i] = 0.35 * top + 0.65 * covered
        return out

    def why(self, client, application):
        """The ideas both names hold, such as "fish: FISH = MACHLI"."""
        found = []
        for ours in normalise(client).split():
            for theirs in normalise(application).split():
                ideas = {}
                for (same, foreign, _), (their_same, their_foreign, _) in product(self._words(ours), self._words(theirs)):
                    for a, b in ((same, their_foreign), (foreign, their_same), (foreign, their_foreign)):
                        for idea in a.keys() & b.keys():
                            ideas[idea] = max(ideas.get(idea, 0), a[idea] * b[idea] * (0.4 + 0.6 * self.rarity.get(idea, 1)))
                if ideas:
                    best = max(ideas, key=ideas.get)
                    found.append((ideas[best], f"{best}: {ours.upper()} = {theirs.upper()}"))
        return "; ".join(text for _, text in sorted(found, reverse=True)[:3])


# -- the same pattern of ideas --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def kinds(word):
    """What a word is a kind of, up to three steps up, for its first senses: BULL and COW are cattle, RED and PINK are colours."""
    from nltk.corpus import wordnet
    base = wordnet.morphy(word)
    up = lambda sense: sense.closure(lambda s: s.hypernyms(), depth=3)
    return {h for s in wordnet.synsets(base, "n")[:3] for h in up(s) if h.min_depth() > 4} if base else set()


class SamePattern(NameMatcher):
    """Two or more words, each of the same kind as its opposite number, and in the same order."""

    @staticmethod
    @lru_cache(maxsize=None)
    def _words(name):
        words = [w for w in normalise(name).split() if w not in FILLER]
        if len(words) == 1 and not kinds(words[0]):                       # PINKCOW
            w = words[0]
            cuts = [i for i in range(3, len(w) - 2) if kinds(w[:i]) and kinds(w[i:])]
            words = [w[:cuts[0]], w[cuts[0]:]] if cuts else words
        return words

    def fit(self, names):
        self.total, self.having = len(names), {}
        self.right = [self._words(n) for n in names]
        for i, words in enumerate(self.right):
            for w, word in enumerate(words):
                for kind in kinds(word):
                    self.having.setdefault((len(words), w, kind), []).append(i)

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            words = self._words(name)
            if not 2 <= len(words) <= 4:
                continue
            strength = np.ones(self.total, dtype=np.float32)
            changed = np.zeros(self.total, dtype=np.int8)
            for w, word in enumerate(words):
                here = np.zeros(self.total, dtype=np.float32)
                for kind in kinds(word):
                    found = self.having.get((len(words), w, kind))
                    if found:
                        here[found] = np.maximum(here[found], 0.4 + 0.6 * np.log(self.total / len(set(found))) / np.log(self.total))
                strength *= here
            for i in np.flatnonzero(strength):
                changed[i] = sum(a != b for a, b in zip(words, self.right[i]))
            row[:] = np.where(changed > 0, strength ** (1 / len(words)), 0)
        return out

    def why(self, client, application):
        shared = ((a, b, kinds(a) & kinds(b)) for a, b in zip(self._words(client), self._words(application)))
        return "; ".join(f"{a.upper()} and {b.upper()} are both {max(k, key=lambda h: h.min_depth()).lemma_names()[0].replace('_', ' ')}" for a, b, k in shared if k)


# -- a short code joined to another word -----------------------------------------------------------------

class JoinedCode(NameMatcher):
    """A client's code of two or three letters at the start or end of a longer word whose rest is a word (BOTINAS + MG)."""

    def __init__(self, name, dictionary):
        super().__init__(name)
        self.dictionary = dictionary

    def _is_word(self, rest):
        return len(rest) > 3 and bool(self.dictionary.latin.get(rest) or english(rest) or rest in self.dictionary.said)

    def fit(self, names):
        self.total, self.having = len(names), {}
        for i, name in enumerate(names):
            for word in normalise(name).split():
                for n in (2, 3):
                    for code, rest in ((word[:n], word[n:]), (word[-n:], word[:-n])):
                        if len(word) < 12 + n and self._is_word(rest) and not self._is_word(word):
                            self.having.setdefault(code, {})[i] = 1.0
                        elif n == 3 and len(rest) in (2, 3) and word.startswith(code) and not self._is_word(word):
                            self.having.setdefault(code, {}).setdefault(i, 0.8)                      # OCB + ERG

    def compare(self, names):
        out = np.zeros((len(names), self.total), dtype=np.float32)
        for row, name in zip(out, names):
            for code in {w for w in normalise(name).split() if w not in FILLER and (len(w) == 2 or len(w) == 3 and not english(w))}:
                found = self.having.get(code, {})
                rare = np.log(self.total / max(1, len(found))) / np.log(self.total)
                for i, strength in found.items():
                    row[i] = max(row[i], strength * (0.5 + 0.5 * rare))
        return out

    def why(self, client, application):
        words = normalise(application).split()
        return "; ".join(code.upper() for code in normalise(client).split() if any(w != code and (w.startswith(code) or w.endswith(code)) for w in words))


# -- Chinese names in Latin letters ------------------------------------------------------------------------

CHINESE = re.compile("[\u3400-\u9fff]")


class Pinyin(NameMatcher):
    """One side in Chinese characters, read aloud in Mandarin, against the other side's Latin letters."""

    @staticmethod
    @lru_cache(maxsize=None)
    def _said(name):
        from pypinyin import lazy_pinyin
        return "".join(lazy_pinyin("".join(CHINESE.findall(name)))) if CHINESE.search(name) else ""

    def fit(self, names):
        self.right = [(self._said(n), compact(n)) for n in names]

    def compare(self, names):
        from rapidfuzz import fuzz
        from rapidfuzz.process import cdist
        out = np.zeros((len(names), len(self.right)), dtype=np.float32)
        chinese = [j for j, (said, _) in enumerate(self.right) if said]
        latin = [j for j, (said, _) in enumerate(self.right) if not said]
        for row, name in zip(out, names):
            said = self._said(name)
            if said:
                row[latin] = cdist([said], [self.right[j][1] for j in latin], scorer=fuzz.ratio, dtype=np.float32)[0]
            elif chinese:
                row[chinese] = cdist([compact(name)], [self.right[j][0] for j in chinese], scorer=fuzz.ratio, dtype=np.float32)[0]
        return out / 100

    def why(self, client, application):
        return "; ".join(filter(None, (self._said(client), self._said(application))))


def filing_alarms(dictionary):
    return [Translated("meaning: dictionary", dictionary), SamePattern("meaning: same pattern"),
            JoinedCode("short code: joined", dictionary), Pinyin("sound: Chinese")]


FLOOR = {"meaning: dictionary": 0.3, "meaning: same pattern": 0.5, "short code: joined": 0.6, "sound: Chinese": 0.8}


# One conflict each alarm must catch in every run (see run_alarms).
PLANTS = {"meaning: dictionary": ("ELEPHANT", "HAATHI"), "meaning: same pattern": ("RED BULL", "PINKCOW"),
          "short code: joined": ("MG SPORTS", "BOTINASMG"), "sound: Chinese": ("欧司朗", "OUSILANG")}


def main():
    from . import run_alarms
    at = sys.argv.index("--dictionary")
    path = sys.argv[at + 1]
    del sys.argv[at:at + 2]
    run_alarms.main(build=lambda models: filing_alarms(Dictionary(path)), plants=PLANTS, floors=FLOOR)


if __name__ == "__main__":
    main()
