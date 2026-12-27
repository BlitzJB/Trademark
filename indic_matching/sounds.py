"""Turn a word in Latin letters or an Indian script into comparable sound keys.

Every word becomes one or more *fine* keys (vowels kept, voicing kept) and each
fine key has a *coarse* key (vowels dropped, voiced and unvoiced merged). Words
that sound alike get similar keys whatever script they were written in.
"""
import gzip
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

# The nine Brahmi-derived Unicode blocks share one layout, 0x80 apart, so a
# single table indexed by offset covers all of them.
SCRIPTS = {0x0900: "deva", 0x0980: "beng", 0x0A00: "guru", 0x0A80: "gujr",
           0x0B00: "orya", 0x0B80: "taml", 0x0C00: "telu", 0x0C80: "knda", 0x0D00: "mlym"}

VOWELS = {0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "ri",
          0x0C: "li", 0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "e", 0x11: "o", 0x12: "o",
          0x13: "o", 0x14: "o", 0x60: "ri"}
SIGNS = {0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "ri", 0x44: "ri",
         0x45: "e", 0x46: "e", 0x47: "e", 0x48: "e", 0x49: "o", 0x4A: "o", 0x4B: "o",
         0x4C: "o", 0x57: "o"}
CONSONANTS = {0x15: "k", 0x16: "k", 0x17: "g", 0x18: "g", 0x19: "n",
              0x1A: "c", 0x1B: "c", 0x1C: "j", 0x1D: "j", 0x1E: "n",
              0x1F: "t", 0x20: "t", 0x21: "d", 0x22: "d", 0x23: "n",
              0x24: "t", 0x25: "t", 0x26: "d", 0x27: "d", 0x28: "n", 0x29: "n",
              0x2A: "p", 0x2B: "f", 0x2C: "b", 0x2D: "b", 0x2E: "m",
              0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "l",
              0x35: "v", 0x36: "s", 0x37: "s", 0x38: "s", 0x39: "h",
              0x58: "k", 0x59: "k", 0x5A: "g", 0x5B: "j", 0x5C: "d", 0x5D: "d",
              0x5E: "f", 0x5F: "y"}
NUKTA = {"k": "k", "g": "g", "j": "j", "f": "f", "d": "d", "y": "y", "s": "s", "l": "l"}
MALAYALAM_CHILLU = {"ൺ": "n", "ൻ": "n", "ർ": "r", "ൽ": "l", "ൾ": "l", "ൿ": "k"}
# Scripts whose written inherent vowel is usually silent at word ends.
SCHWA_DROPPING = {"deva", "beng", "guru", "gujr", "orya"}

INDIC = re.compile(r"[\u0900-\u0d7f]")
TOKEN = re.compile(r"[\u0900-\u0d7f\u200c\u200d]+|[a-z]+|[0-9]+")


def script_of(word):
    for ch in word:
        code = ord(ch)
        if 0x0900 <= code < 0x0D80:
            return SCRIPTS.get(code & ~0x7F)
    return "latn"


def tokens(text):
    """Split a mark into lower-case words, one script per word."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z][a-z])", " ", text)        # VijayaMasala
    text = unicodedata.normalize("NFKD", text) if not INDIC.search(text) else text
    text = "".join(ch for ch in text if not (unicodedata.combining(ch) and ord(ch) < 0x0900))
    text = re.sub(r"(?<=[a-zA-Z])['’](?=[sS]\b)", "", text)
    return TOKEN.findall(text.lower())


def _syllables(word, script):
    """[[consonant, vowel]] where vowel None means the unwritten inherent vowel."""
    out = []
    for ch in word:
        if ch in MALAYALAM_CHILLU:
            out.append([MALAYALAM_CHILLU[ch], ""])
            continue
        off = ord(ch) & 0x7F if 0x0900 <= ord(ch) < 0x0D80 else -1
        if script == "guru" and off == 0x70:            # tippi
            out.append(["n", ""])
        elif script == "guru" and off == 0x71:          # addak doubles; keys ignore doubling
            continue
        elif script == "beng" and off == 0x4E:          # khanda ta
            out.append(["t", ""])
        elif off in VOWELS:
            out.append(["", VOWELS[off]])
        elif off in CONSONANTS:
            out.append([CONSONANTS[off], None])
        elif off in SIGNS and out:
            out[-1][1] = SIGNS[off]
        elif off == 0x4D and out:                        # virama
            out[-1][1] = ""
        elif off in (0x01, 0x02):                        # chandrabindu, anusvara
            out.append(["n", ""])
        elif off == 0x03 and script == "taml":
            out.append(["f", "?"])                       # aytham, as in ஃபேன்
    return out


def _drop_schwas(syl):
    syl = [s[:] for s in syl]
    if len(syl) > 1 and syl[-1][1] is None:
        syl[-1][1] = ""
    for i in range(len(syl) - 2, 0, -1):
        # VC(a)CV: the middle inherent vowel is silent.
        if (syl[i][1] is None and syl[i + 1][1] != "" and syl[i - 1][1] != ""
                and syl[i][0] and syl[i + 1][0]):
            syl[i][1] = ""
    return syl


def _tamil_voicing(syl):
    """Tamil writes k/g, c/s, t/d and p/b with one letter; position decides."""
    voiced = {"k": "g", "c": "s", "t": "d", "p": "b"}
    out = [s[:] for s in syl]
    for i, (cons, vowel) in enumerate(syl):
        if cons not in voiced or vowel == "":
            continue
        after_vowel = i > 0 and syl[i - 1][1] != ""
        after_nasal = i > 0 and syl[i - 1][1] == "" and syl[i - 1][0] in "nm"
        if after_vowel or after_nasal:
            out[i][0] = voiced[cons] if not (cons == "c" and after_nasal) else "j"
    return out


def _spell(syl, inherent="a"):
    return "".join(c + (inherent if v is None else v.replace("?", "")) for c, v in syl)


def _indic_keys(word):
    script = script_of(word)
    if script == "taml":
        word = word.replace("ட்ச", "க்ஷ")                # லட்சுமி is Lakshmi
    if script == "mlym":
        word = word.replace("റ്റ", "ട്ട")                 # doubled rra is a t sound
    syl = _syllables(word, script)
    keys = [_spell(syl)]
    if script in SCHWA_DROPPING:
        dropped = _drop_schwas(syl)
        keys.insert(0, _spell(dropped))
        if script in ("beng", "orya"):
            keys.append(_spell(dropped, "o"))
    if script == "taml":
        keys.insert(0, _spell(_tamil_voicing(syl)))
        if keys[0][:1] == "c":                             # சூரியன் is Suriyan
            keys.insert(0, "s" + keys[0][1:])
    return keys


LATIN_RULES = [(re.compile(p), r) for p, r in [
    (r"tion\b", "san"), (r"tch", "c"), (r"ksh|x", "ks"), (r"chh|ch", "c"), (r"sch|sh", "s"),
    (r"qu(?=[aeiou])", "kv"), (r"ph", "f"), (r"th", "t"), (r"dh", "d"), (r"bh", "b"), (r"kh", "k"), (r"gh", "g"),
    (r"jh", "j"), (r"zh", "l"), (r"ck|q", "k"), (r"c(?=[eiy])", "s"), (r"c(?![eiy])", "K"),
    (r"jn|gn(?=[aeiouy])", "gy"), (r"w", "v"), (r"z", "j"),
    (r"ee|ea", "i"), (r"oo|ou", "u"), (r"ai|ay(?![aeiou])|ei|ey(?![aeiou])", "e"), (r"au|aw|ow", "o"),
    (r"y(?![aeiou])", "i"),
]]
# "ch" is rewritten to "c" before the hard-c rule runs, so protect it.
_CH = "\x01"

ARPA = {"AA": "a", "AE": "a", "AH": "a", "AO": "o", "AW": "o", "AY": "ai", "B": "b",
        "CH": "c", "D": "d", "DH": "d", "EH": "e", "ER": "ar", "EY": "e", "F": "f",
        "G": "g", "HH": "h", "IH": "i", "IY": "i", "JH": "j", "K": "k", "L": "l",
        "M": "m", "N": "n", "NG": "ng", "OW": "o", "OY": "oi", "P": "p", "R": "r",
        "S": "s", "SH": "s", "T": "t", "TH": "t", "UH": "u", "UW": "u", "V": "v",
        "W": "v", "Y": "y", "Z": "j", "ZH": "j"}
DATA = Path(__file__).parent / "data"


@lru_cache(maxsize=None)
def english_sounds():
    """{word: fine key} from the CMU pronouncing dictionary."""
    with gzip.open(DATA / "english_sounds.tsv.gz", "rt") as fh:
        return dict(line.rstrip("\n").split("\t") for line in fh)


def _latin_key(word):
    for pattern, repl in LATIN_RULES:
        word = pattern.sub(repl.replace("c", _CH), word)
    return word.replace(_CH, "c").replace("K", "k")


LETTER_NAMES = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    "e bi si di i ef ji ec ai je ke el em en o pi kyu ar es ti yu vi dablyu eks vai jed").split()))


def _spelled_out(word):
    """TCS is written in Indian scripts by its letter names, tee-see-ess."""
    return "".join(LETTER_NAMES[ch] for ch in word)


def tidy(key):
    key = key.replace("jn", "gy")                        # ज्ञ is said gya
    key = re.sub(r"ay(?![aeiou])", "e", key)              # समय, samay
    key = re.sub(r"ah(?=[^aeiouh])", "eh", key)          # गहना is usually spelt gehna
    key = re.sub(r"n(?=[pbmf])", "m", key)
    key = re.sub(r"iy(?=[aeou])", "i", key)
    return re.sub(r"(.)\1+", r"\1", key)


@lru_cache(maxsize=None)
def fine_keys(word):
    """Sound keys for one word, best guess first."""
    if not word.isalpha() and not INDIC.search(word):    # digits, or no name at all
        return (word,)
    if INDIC.search(word):
        keys = _indic_keys(word)
    else:
        keys = [_latin_key(word)]
        if word in english_sounds():
            keys.append(english_sounds()[word])
        if len(word) <= 4 or (len(word) <= 5 and not re.search(r"[aeiouy]", word)):
            keys.append(_spelled_out(word))
    return tuple(dict.fromkeys(filter(None, map(tidy, keys)))) or (word,)


_COARSE = str.maketrans({"g": "k", "j": "s", "c": "s", "d": "t", "b": "p", "f": "p",
                         "v": "p", "m": "n", "h": None, "y": None,
                         "a": None, "e": None, "i": None, "o": None, "u": None})


@lru_cache(maxsize=None)
def coarse_key(key):
    lead = "a" if key[:1] in "aeiou" else ""
    return re.sub(r"(.)\1+", r"\1", lead + key.translate(_COARSE)) or key
