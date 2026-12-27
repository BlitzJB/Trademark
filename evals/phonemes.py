"""How alike two names sound, phoneme by phoneme. An experiment (evals/SOUND.md): no alarm uses it yet.

A name is read in several ways: as an Indian reader would say the spelling, as an English voice says it, and from the CMU
dictionary; a name in an Indian script by the rules of that script. Two names are as alike as their closest two readings.

Readings are written in one small alphabet, where one character is one sound:
    p b t d k g C(ch) J f v s S(sh) z h m n r l y   and the vowels a e i o u @ (@ is the unstressed vowel of "about")
W and V are one sound, as are dental, retroflex and aspirated T, because Indian spellings use them freely for one another.
"""
import re
from functools import lru_cache

import numpy as np

from .matchers import compact, normalise
from .name_matchers import Indic, Pronouncer

SOUNDS = "pbtdkgCJfvszShmnrlyaeiou@"
VOWELS = "aeiou@"
AT = {s: i for i, s in enumerate(SOUNDS)}

# (place 0 lips .. 4 throat, how it is made, voiced). Sounds that differ in one of them are near.
CONSONANTS = {"p": (0, "stop", 0), "b": (0, "stop", 1), "t": (1, "stop", 0), "d": (1, "stop", 1), "k": (3, "stop", 0), "g": (3, "stop", 1),
              "C": (2, "affricate", 0), "J": (2, "affricate", 1), "f": (0, "fricative", 0), "v": (0, "fricative", 1),
              "s": (1, "fricative", 0), "z": (1, "fricative", 1), "S": (2, "fricative", 0), "h": (4, "fricative", 0),
              "m": (0, "nasal", 1), "n": (1, "nasal", 1), "r": (1, "liquid", 1), "l": (1, "liquid", 1), "y": (2, "glide", 1)}
VOWEL_PLACE = {"i": (0, 0), "e": (0, 1), "@": (1, 1.2), "a": (1, 2), "o": (2, 1), "u": (2, 0)}       # front to back, close to open
# Swaps that Indian speech or spelling makes, whatever the features say.
SWAPS = {"zJ": 0.15, "zs": 0.3, "sS": 0.2, "pf": 0.25, "vb": 0.3, "CS": 0.35, "Cs": 0.4, "Js": 0.6, "Jy": 0.5, "rl": 0.6, "vf": 0.4, "kg": 0.35, "td": 0.35,
         "pb": 0.35, "CJ": 0.35, "mn": 0.35, "SJ": 0.6, "a@": 0.05, "@e": 0.2, "@i": 0.3, "@o": 0.3, "@u": 0.3, "iy": 0.2, "uv": 0.3, "ov": 0.5}
VOWEL = 0.5                                     # what a vowel weighs beside a consonant's 1
LIGHT = {"h": 0.35, "@": 0.3, "y": 0.6}


def costs(vowel=VOWEL):
    """(what leaving each sound out costs, what swapping each two costs)"""
    gap = np.array([LIGHT.get(s, vowel if s in VOWELS else 1) for s in SOUNDS], np.float32)
    swap = np.zeros((len(SOUNDS),) * 2, np.float32)
    for a in SOUNDS:
        for b in SOUNDS:
            if a == b:
                continue
            known = SWAPS.get(a + b, SWAPS.get(b + a))
            if a in VOWELS and b in VOWELS:
                (x, y), (z, w) = VOWEL_PLACE[a], VOWEL_PLACE[b]
                cost = vowel * (known if known is not None else min(1, 0.3 * (abs(x - z) + abs(y - w))))
            elif known is not None:
                cost = known
            elif (a in VOWELS) != (b in VOWELS):
                cost = 1.5                       # a consonant never stands for a vowel: dearer than one, cheaper than two gaps
            else:
                (p, m, v), (q, n, w) = CONSONANTS[a], CONSONANTS[b]
                cost = min(1.2, 0.35 * abs(p - q) + 0.5 * (m != n) + 0.35 * (v != w))
            swap[AT[a], AT[b]] = cost
    return gap, swap


# -- reading a name aloud ---------------------------------------------------------------------------

SPELLING = [(r"tion\b", "S@n"), (r"tch", "C"), (r"sch|sh", "S"), (r"ksh|x", "kS"), (r"^x", "z"), (r"^ps", "s"), (r"^kn", "n"), (r"^wr", "r"), (r"chh|ch", "C"), (r"qu(?=[aeiou])", "kv"),
            (r"ph", "f"), (r"(?<=[tdbkgjpr])h", ""), (r"ck|q", "k"), (r"c(?=[eiy])", "s"), (r"c", "k"), (r"dg(?=e)", "J"), (r"j", "J"), (r"w", "v"),
            (r"ee|ea|ie(?!$)", "i"), (r"oo|ou", "u"), (r"ai|ay(?![aeiou])|ei|ey(?![aeiou])", "e"), (r"au|aw", "o"), (r"(?<=[^aeiou])e$", ""),
            (r"y(?![aeiou])", "i"), (r"(?<=[aeiou])h(?![aeiou])", ""), (r"igh", "ai")]
SPELLING = [(re.compile(p), r) for p, r in SPELLING]
IPA = [("tʃ", "C"), ("dʒ", "J"), ("aɪ", "ai"), ("eɪ", "e"), ("oʊ", "o"), ("aʊ", "au"), ("ɔɪ", "oi"), ("ɜː?", "ar"), ("ɚ", "@r"), ("ŋɡ|ŋ", "ng"), ("[θʈ]", "t"),
       ("[ðɖ]", "d"), ("ɾ", "t"), ("[ɹɻ]", "r"), ("[ɭɫ]", "l"), ("ɡ", "g"), ("[ʃʂ]", "S"), ("ʒ", "z"), ("[wʋ]", "v"), ("j", "y"), ("ɳ|ɲ", "n"), ("[ɪiᵻ]", "i"), ("[ɛæ]", "e"),
       ("[ʊu]", "u"), ("[ɔoɒ]", "o"), ("[ɑaʌ]", "a"), ("[əɐ]", "@"), ("x", "k")]
CMU = str.maketrans({"c": "C", "j": "J", "w": "v"})
_english = Pronouncer("en-us")


def _tidy(said):
    said = re.sub(r"n(?=[pbmf])", "m", re.sub(r"(.)\1+", r"\1", said))
    return "".join(c for c in said if c in AT)


def _spelt(word):
    for pattern, plain in SPELLING:
        word = pattern.sub(plain, word)
    return word


@lru_cache(maxsize=None)
def readings(name, voices=("spelling", "english", "cmu")):
    """Every way this name may be said, words run together."""
    from indic_matching.sounds import INDIC, english_sounds, fine_keys, tokens
    if INDIC.search(name or ""):
        found = {_tidy("".join(fine_keys(w)[min(k, len(fine_keys(w)) - 1)] for w in tokens(Indic._whole(name))).translate(CMU)) for k in range(3)}
        return tuple(sorted(found - {""}))
    words, found = normalise(name).split(), []
    if "spelling" in voices:
        found.append("".join(map(_spelt, words)))
    if "english" in voices:
        said = _english(name).replace(" ", "")
        for pattern, plain in IPA:
            said = re.sub(pattern, plain, said)
        found.append(said)
    if "cmu" in voices and any(w in english_sounds() for w in words):
        found.append("".join(english_sounds()[w].translate(CMU) if w in english_sounds() else _spelt(w) for w in words))
    return tuple(sorted({_tidy(f) for f in found} - {""}))


# -- comparing two readings -------------------------------------------------------------------------

def _tables(a, b, gap, swap, onset, inside):
    """Cheapest way to turn a into b. onset: how many times as much a sound before or in the first syllable counts.
    inside: b may go on before and after the part that is a."""
    x, y = [AT[c] for c in a], [AT[c] for c in b]

    def weights(said):
        first = next((i for i, c in enumerate(said) if c in VOWELS), 0)
        return [onset if i <= first else 1.0 for i in range(len(said))]

    u, w = weights(a), weights(b) if not inside else [1.0] * len(b)
    row = [0.0]
    for j in range(len(y)):
        row.append(0.0 if inside else row[-1] + gap[y[j]] * w[j])
    for i in range(len(x)):
        new = [row[0] + gap[x[i]] * u[i]]
        for j in range(len(y)):
            weight = u[i] if inside else max(u[i], w[j])
            new.append(min(row[j] + swap[x[i]][y[j]] * weight, row[j + 1] + gap[x[i]] * u[i], new[j] + gap[y[j]] * w[j]))
        row = new
    mine, theirs = sum(gap[c] * k for c, k in zip(x, u)), sum(gap[c] * k for c, k in zip(y, w))
    return (min(row), mine) if inside else (row[-1], max(mine, theirs))


class Phonemes:
    """alike(a, b): 1 when two names sound the same, near 0 when nothing agrees."""

    def __init__(self, vowel=VOWEL, onset=1.0, voices=("spelling", "english", "cmu")):
        gap, swap = costs(vowel)
        self.gap, self.swap, self.onset, self.voices = gap.tolist(), swap.tolist(), onset, voices
        self._one = lru_cache(maxsize=None)(self._one)

    def _one(self, a, b, inside):
        cost, whole = _tables(a, b, self.gap, self.swap, self.onset, inside)
        return max(0.0, 1 - cost / whole)

    def alike(self, a, b, inside=False):
        return max((self._one(x, y, inside) for x in readings(a, self.voices) for y in readings(b, self.voices)), default=0.0)


# -- a second look at what the sound alarms flag -----------------------------------------------------

SOUND_ALARMS = {"sound: English", "sound: Indian respelling", "sound: Indian accent", "sound: shared word", "sound: shared word, Indian respelling",
                "sound: shared word, S for Z", "sound: shared word, Indian accent", "main word: inside, respelt", "Indian scripts: said aloud"}
# 98 in 100 of the conflicts these alarms find in the tuning part of the cmad and ttab suites score at least this much.
CUT = {"whole": 0.42, "word": 0.67, "inside": 0.78, "indic": 0.29}
SHORT = 3                                       # letters. In HSN / HSK one sound is a third of the name: left to the alarm
_plain = Phonemes()


def confirmed(trip):
    """False if a trip of a sound alarm (a row of its results) does not sound alike on a second look. Other alarms' trips always pass."""
    from indic_matching.sounds import INDIC
    alarm = trip["alarm"].removeprefix("same goods, ")
    if alarm not in SOUND_ALARMS:
        return True
    ours, theirs, how, shared = trip["client_name"], trip["application_name"], "whole", trip.get("shared") or ""
    if alarm.startswith("sound: shared word") and " / " in shared:
        (ours, theirs), how = shared.split(" / ", 1), "word"
    elif alarm == "main word: inside, respelt":
        ours, how = shared or ours, "inside"
    if min(len(compact(ours)), len(compact(theirs))) <= SHORT:
        return True
    return _plain.alike(ours, theirs, how == "inside") >= CUT["indic" if INDIC.search(ours + theirs) else how]
