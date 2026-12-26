"""Ways one word mark can be turned into a confusingly similar one.

Each change takes (text, rng) and returns the new text, or None when it does
not apply to that mark.
"""
import re

# Words that describe the goods or the business, not whose they are.
GENERIC = set("""
academy accounts agro and app bank bath bazaar bakery beauty bharat biosciences building cafe
cable care center centre charitable chemicals classes clinic club code collection college company
conveyors cookies cookware corporation decor digest digital drink electric electronics emulsion
energy enterprise enterprises eye family fashion fashions feeds foods food for foundation fresh
gold group hair health herbal home hospital house india industries industry infra innovations
institute institutions international jewellers jewels kitchen label labs limited living logistics
ltd mall masala medicine natural nutrition nutritions of on organic organics packers paints pharma
pipes plus plywood power prestige private products pvt quick real retail salon scans school
schools seeds services shop smart soaps solutions spices store studio super supermarket syrup
systems tea tech technologies the traders trust with
""".split())

EXTRA_BEFORE = ["NEW", "THE", "SUPER", "ROYAL", "SHREE", "MY", "ORIGINAL"]
EXTRA_AFTER = ["PLUS", "INDIA", "GOLD", "PRO", "CARE", "INTERNATIONAL", "24X7", "PREMIUM", "LITE"]
DESCRIPTORS = ["ENTERPRISES", "FOODS", "INDUSTRIES", "SOLUTIONS", "PRODUCTS", "STORE", "TRADERS"]

KEYBOARD = {
    "q": "w", "w": "e", "e": "r", "r": "t", "t": "y", "y": "u", "u": "i", "i": "o", "o": "p",
    "a": "s", "s": "d", "d": "f", "f": "g", "g": "h", "h": "j", "j": "k", "k": "l", "l": "k",
    "z": "x", "x": "c", "c": "v", "v": "b", "b": "n", "n": "m", "m": "n", "p": "o",
}

# Respellings an English reader would say the same way.
SAME_SOUND = [
    ("ph", "f"), (r"f(?!f)", "ph"), ("ck", "k"), (r"c(?=[aou])", "k"), (r"k(?=[aou])", "c"),
    (r"(?<=[aeiou])x", "ks"), ("cks|ks", "x"), ("qu", "kw"), (r"c(?=[eiy])", "s"),
    (r"(?<=[aeiou])s(?=[ei])", "z"), (r"(?<=[aeiou])z", "s"), ("ee", "ea"), ("ea", "ee"),
    ("oo", "u"), ("tion", "shun"), (r"(?<=[a-z]{3})y\b", "ie"), (r"(?<=[a-z]{3})i\b", "y"),
    (r"(?<=[a-z]{3})ie\b", "y"), ("igh", "y"), ("ight", "ite"), ("ai", "ay"), ("ay", "ai"),
    (r"(?<=[aeiou])ll", "l"), (r"(?<=[aeiou])l(?=[aeiou])", "ll"), (r"(?<=[aeiou])t(?=[aeiou])", "tt"),
    (r"er\b", "ar"), (r"or\b", "er"), (r"(?<=[a-z]{2})e\b", ""), (r"\bkn", "n"), (r"y(?=[bcdfgklmnprstvz])", "i"),
]

# Equally common ways of writing the same Indian-language word in Latin letters.
INDIC_SPELLING = [
    ("laxmi", "lakshmi"), ("lakshmi", "laxmi"), (r"\bshree\b", "sri"), (r"\bsri\b", "shree"),
    (r"\bshri\b", "sri"), ("ksh", "x"), ("aa", "a"), (r"(?<=[bdghjklmnprstv])a(?=[bdgjklmnprstvy][aeiou])", "aa"),
    ("ee", "i"), ("oo", "u"), (r"(?<![aeiou])i(?=[^aeiou\W])", "ee"),
    (r"(?<![aeiou])u(?=[^aeiou\W])", "oo"), ("v", "w"), ("w", "v"),
    ("th", "t"), (r"t(?!h)", "th"), ("dh", "d"), ("bh", "b"), ("sh", "s"), ("ay", "ai"),
    (r"(?<=[nmrltdv])a\b", ""), (r"(?<=[nmrltdvy])\b", "a"), (r"\bchh", "ch"), ("j", "z"),
]
INDIC_HINTS = re.compile("|".join("""
aksh amara arihant arya ashw ayur bafna bapu bharat bhog bihar brij chaat chakra chikki chowk
daksh dayal devi dhan divya ganesh ghan gokhar goda hanuman ispat jai jal janta jewar kailash
kaival kedar kesar kesh krishna kunj laxmi lakshmi maha mahesh makhan mandar maruti masala mehta
nasheel neera nirvigh ojas pashmi prabhu punnagai raj rani rathi sajal samay saubhag saurabh
shakti shala shanti sharma shiv shree shri shyam shubh singh snigdh soorya sri suraksh surya swar
tattva thuritham tulsi urmesh vada vama vidhi vihar vijay vismay yojan yuva
""".split()), re.I)

NEAR_SOUNDS = [("b", "p"), ("p", "b"), ("d", "t"), ("t", "d"), ("g", "k"), ("k", "g"), ("m", "n"),
               ("n", "m"), ("v", "b"), ("z", "j"), ("l", "r"), ("r", "l")]
ENDINGS = ["a", "ia", "ix", "on", "ex", "in", "o", "um", "is", "ol", "en", "us"]

NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
           "seven": "7", "eight": "8", "nine": "9", "ten": "10", "for": "4", "to": "2"}
LEET = {"a": "@", "e": "3", "i": "1", "o": "0", "s": "$"}
SHAPES = [("rn", "m"), ("m", "rn"), ("w", "vv"), ("cl", "d"), ("d", "cl"), ("nn", "m")]
CAPITAL_SHAPES = [("O", "Q"), ("I", "l"), ("U", "V"), ("E", "F"), ("C", "G"), ("W", "VV")]
CYRILLIC = str.maketrans("AaEeOoCcPpXxTKMHB", "АаЕеОоСсРрХхТКМНВ")


def words(text):
    return re.findall(r"[^\W_]+", text)


def key(text):
    """The text with case, spaces and punctuation removed."""
    return "".join(words(text)).lower()


def core(text):
    """The word that carries the mark: its longest word that is not generic."""
    candidates = [w for w in words(text) if w.lower() not in GENERIC and w.isalpha()]
    return max(candidates, key=len, default=None)


def like(new, old):
    """Write `new` in the letter case of `old`."""
    if old.isupper():
        return new.upper()
    if old[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def replace_core(text, new, old):
    return re.sub(rf"\b{re.escape(old)}\b", lambda _: like(new, old), text, count=1)


def respell(word, rules, rng, times):
    """Apply up to `times` different rules that fit, each at one place."""
    out, applied = word.lower(), 0
    for pattern, new in rng.sample(rules, len(rules)):
        places = list(re.finditer(pattern, out))
        if not places:
            continue
        place = rng.choice(places)
        candidate = out[:place.start()] + new + out[place.end():]
        if candidate == word.lower() or re.search(r"(.)\1\1", candidate):
            continue
        out, applied = candidate, applied + 1
        if applied == times:
            break
    return out if applied and out != word.lower() else None


def on_core(change, single_word=False):
    def apply(text, rng):
        word = core(text)
        if not word or len(word) < 5 or (single_word and len(words(text)) > 1):
            return None
        new = change(word, rng)
        return replace_core(text, new, word) if new else None
    return apply


def _misspell(word, rng):
    w = word.lower()
    i = rng.randrange(1, len(w) - 1)
    kind = rng.choice(["drop", "double", "swap", "neighbour", "vowel"])
    if kind == "drop":
        return w[:i] + w[i + 1:]
    if kind == "double":
        return w[:i] + w[i] + w[i:]
    if kind == "swap":
        return w[:i] + w[i + 1] + w[i] + w[i + 2:]
    if kind == "neighbour":
        return w[:i] + KEYBOARD.get(w[i], w[i]) + w[i + 1:]
    vowels = [j for j in range(1, len(w)) if w[j] in "aeiou"]
    if not vowels:
        return None
    j = rng.choice(vowels)
    return w[:j] + rng.choice([v for v in "aeiou" if v != w[j]]) + w[j + 1:]


def _near_sound(word, rng):
    return respell(word, NEAR_SOUNDS, rng, 1)


def _ending(word, rng):
    w = word.lower()
    if len(w) < 6:
        return None
    stem = w[:-1].rstrip("aeiou")
    if len(stem) < max(4, 0.6 * len(w)):
        return None
    return stem + rng.choice([e for e in ENDINGS if not w.endswith(e)])


def _beginning(word, rng):
    w = word.lower()
    if len(w) < 6:
        return None
    if w[0] in "aeiou":
        return rng.choice("vznkl") + w
    if w[1] not in "aeiou":  # a new first letter would be unsayable
        return None
    return rng.choice([c for c in "bdfgklmnprstvz" if c != w[0]]) + w[1:]


def indic_spelling(text, rng):
    word = core(text)
    if not word or not INDIC_HINTS.search(word):
        return None
    new = respell(word, INDIC_SPELLING, rng, rng.choice([1, 2]))
    return replace_core(text, new, word) if new else None


def spacing(text, rng):
    parts = text.split()
    options = []
    if len(parts) > 1:
        options += ["".join(parts), "-".join(parts)]
    word = core(text)
    if word:
        # Split where a syllable is likely to end, or at a capital inside the word.
        cuts = [m.start() for m in re.finditer(r"(?<=[a-z])(?=[A-Z])", word)] or [
            m.start() for m in re.finditer(r"(?<=[aeiou]|[lmnrst])(?=[bcdfghjklmnpqrstvwxz][aeiouhlr])",
                                           word.lower()) if 3 <= m.start() <= len(word) - 3]
        if cuts:
            cut = rng.choice(cuts)
            options += [text.replace(word, word[:cut] + sep + like(word[cut:], word), 1)
                        for sep in (" ", "-")]
    if len(key(text)) <= 5 and text.isalpha():
        options.append(".".join(text) + ".")
    return rng.choice(options) if options else None


def symbols(text, rng):
    options = []
    for old, new in [("&", "AND"), (r"\band\b", "&"), (r"\band\b", "N"), ("&", "N")]:
        if re.search(old, text, re.I):
            options.append(re.sub(old, new, text, count=1, flags=re.I))
    for word, digit in NUMBERS.items():
        options += [re.sub(rf"\b{word}\b", digit, text, flags=re.I),
                    re.sub(rf"\b{digit}\b", word.upper(), text) if word not in ("for", "to") else text]
    options = [o for o in options if o != text]
    if options:
        return rng.choice(options)
    word = core(text)
    if not word or len(word) < 5:
        return None
    spots = [i for i, c in enumerate(word.lower()) if c in LEET]
    if not spots:
        return None
    for i in rng.sample(spots, min(len(spots), rng.choice([1, 2]))):
        word_new = word[:i] + LEET[word[i].lower()] + word[i + 1:]
        text, word = text.replace(word, word_new, 1), word_new
    return text


def same_shape(text, rng):
    word = core(text)
    if not word or len(word) < 5:
        return None
    if rng.random() < 0.25:
        new = word.translate(CYRILLIC)
        return text.replace(word, new, 1) if new != word else None
    pairs = CAPITAL_SHAPES if word.isupper() else SHAPES
    fits = [(a, b) for a, b in pairs if a in word]
    if not fits:
        return None
    a, b = rng.choice(fits)
    return text.replace(word, word.replace(a, b, 1), 1)


def word_order(text, rng):
    parts = text.split()
    if len(parts) != 2 or not all(p.isalnum() and len(p) > 2 for p in parts):
        return None
    if {"and", "for", "the", "with"} & {p.lower() for p in parts}:
        return None
    return f"{parts[1]} {parts[0]}"


def extra_word(text, rng):
    if rng.random() < 0.4:
        word = rng.choice(EXTRA_BEFORE)
        new = f"{like(word.lower(), core(text) or 'A')} {text}"
    else:
        word = rng.choice(EXTRA_AFTER)
        new = f"{text} {like(word.lower(), core(text) or 'A')}"
    return None if word.lower() in text.lower().split() else new


def shared_core(text, rng):
    """Keep the word that carries the mark and change the descriptive rest."""
    word = core(text)
    if not word or len(word) < 5 or len(words(text)) < 2:
        return None
    if any(w.lower() not in GENERIC for w in words(text) if w != word):
        return None
    if rng.random() < 0.4:
        return word
    new = rng.choice([d for d in DESCRIPTORS if d.lower() not in text.lower()])
    return f"{word} {like(new.lower(), word)}"


def combined(text, rng):
    """Two or three changes at once, the way a deliberate copy often looks."""
    out = on_core(lambda w, r: respell(w, SAME_SOUND, r, 2))(text, rng)
    if not out:
        return None
    second = rng.choice([spacing, extra_word])(out, rng)
    return second


# category: (change, difficulty from 1, easy, to 3, hard)
NAME_CHANGES = {
    "name/misspelling": (on_core(_misspell), 1),
    "name/same-sound": (on_core(lambda w, r: respell(w, SAME_SOUND, r, r.choice([1, 2]))), 2),
    "name/near-sound": (on_core(_near_sound), 2),
    "name/indic-spelling": (indic_spelling, 2),
    "name/spacing": (spacing, 1),
    "name/symbols": (symbols, 2),
    "name/same-shape": (same_shape, 2),
    "name/word-order": (word_order, 2),
    "name/extra-word": (extra_word, 1),
    "name/shared-core": (shared_core, 2),
    "name/new-ending": (on_core(_ending, single_word=True), 3),
    "name/new-beginning": (on_core(_beginning, single_word=True), 3),
    "name/combined": (combined, 3),
}


def change_name(category, text, rng, tries=12):
    """A changed name that differs from `text` in more than letter case, or None."""
    change, _ = NAME_CHANGES[category]
    for _ in range(tries):
        new = change(text, rng)
        if new and new.casefold() != text.casefold():
            return new
    return None
