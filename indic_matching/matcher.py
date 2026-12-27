"""Match trademark names across Indian scripts, Latin spellings and translations.

    matcher = IndicNameMatcher().fit(application_names)
    matcher.search("MAYUR", k=50)        # [(index, score), ...], best first
    matcher.scores(client_names)         # clients x applications array

Scores run from 0 to 1 and higher means more alike. Weak matches are returned
too, so the caller picks how far down the list a person should read. A mark with no
readable words, such as a logo whose text was not extracted, cannot be scored.
"""
import gzip
import math
from collections import defaultdict
from functools import lru_cache

import numpy as np
from rapidfuzz.distance import Levenshtein
from rapidfuzz.process import cdist

from .sounds import DATA, INDIC, coarse_key, english_sounds, fine_keys, tokens

NO_NAME = "?"              # stands in for a mark with no readable words
MAX_TOKENS = 10           # words of a mark that are compared one by one
SAME_MEANING = 0.95       # a translated word counts slightly less than the word itself
FULL_COARSE = 4           # consonants needed before the coarse key has full say
SOFT_FLOOR = 0.45         # word similarity at or below this counts as nothing


@lru_cache(maxsize=None)
def _lexicon():
    """({native word: [meanings]}, {sound key: {meaning: weight}})."""
    words, by_sound = {}, defaultdict(dict)
    with gzip.open(DATA / "lexicon.tsv.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            word, senses = line.rstrip("\n").split("\t")
            words[word] = senses.split("|")
            for key in fine_keys(word):
                if len(key) > 2:
                    for rank, meaning in enumerate(words[word]):
                        weight = _sense_weight(rank)
                        if weight > by_sound[key].get(meaning, 0):
                            by_sound[key][meaning] = weight
    return words, dict(by_sound)


def _sense_weight(rank):
    return max(0.8, 1 - 0.04 * rank)


BRITISH = {"jewellery": "jewelry", "colour": "color", "grey": "gray", "honour": "honor"}


def _stem(word):
    word = BRITISH.get(word, word)
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


@lru_cache(maxsize=None)
def concepts(token):
    """{English meaning: weight} for a word in any script or in Latin letters."""
    found = {}

    def add(meaning, weight):
        meaning = " ".join(map(_stem, meaning.split()))
        found[meaning] = max(weight, found.get(meaning, 0))

    words, by_sound = _lexicon()
    if INDIC.search(token):
        for rank, meaning in enumerate(words.get(token, ())):
            add(meaning, _sense_weight(rank))
        source_weight = 0.85          # spelling variant of a dictionary word
    else:
        if token.isalpha():
            add(token, 1.0)
            for part in _halves(token):
                add(part, 0.8)
        # A Latin word that sounds like an Indian one. If it is also an English
        # word the Indian reading is less likely, but it is still kept.
        source_weight = 0.8 if token in english_sounds() else 0.95
    for key in fine_keys(token):
        for meaning, weight in by_sound.get(key, {}).items():
            add(meaning, weight * source_weight)
        if INDIC.search(token):
            # An English word written in an Indian script: रेड is "red".
            for word in _english_by_sound().get(key, ()):
                add(word, 0.9)
    return found


@lru_cache(maxsize=None)
def _english_words():
    """English words the dictionary uses as meanings."""
    return {m for meanings in _lexicon()[0].values() for m in meanings if " " not in m}


def _halves(token):
    """SUNLIGHT is sun + light. Only splits into two known English words."""
    known = _english_words()
    for cut in range(3, len(token) - 2):
        if token[:cut] in known and token[cut:] in known:
            yield from (token[:cut], token[cut:])


@lru_cache(maxsize=None)
def _english_by_sound():
    """Sound key to English words, limited to words the dictionary uses."""
    used = _english_words()
    index = defaultdict(list)
    for word, key in english_sounds().items():
        if word in used and len(key) > 2:
            index[key].append(word)
    return dict(index)


def _flatten(words):
    keys, starts = [], []
    for word in words:
        starts.append(len(keys))
        keys.extend(word)
    return keys, starts


def sound_similarity(left, right, coarse_share=0.5):
    """Best key-to-key similarity for each pair of words (given as key tuples)."""
    a, a_starts = _flatten(left)
    b, b_starts = _flatten(right)

    def ratio(x, y):
        return cdist(x, y, scorer=Levenshtein.normalized_similarity,
                     dtype=np.float32, workers=-1)
    a_coarse, b_coarse = [coarse_key(k) for k in a], [coarse_key(k) for k in b]
    # Two shared consonants say little, so short coarse keys count for less.
    length = np.maximum.outer([len(k) for k in a_coarse], [len(k) for k in b_coarse])
    share = coarse_share * np.minimum(1, length / FULL_COARSE).astype(np.float32)
    sim = (1 - share) * ratio(a, b) + share * ratio(a_coarse, b_coarse)
    sim = np.maximum.reduceat(sim, a_starts, axis=0)
    return np.maximum.reduceat(sim, b_starts, axis=1)


class IndicNameMatcher:
    def __init__(self, translate=True, coarse_share=0.5, balance=0.35):
        self.translate = translate
        self.coarse_share = coarse_share
        self.balance = balance     # how much the less-covered name pulls the score down

    # -- index -----------------------------------------------------------------
    def fit(self, candidates):
        self.names = list(candidates)
        split = [self._words(name) for name in self.names]
        self.vocab = sorted({w for words in split for w in words})
        ids = {w: i for i, w in enumerate(self.vocab)}
        # The last slot is a dummy word that never matches; it pads short names.
        self.slots = np.full((len(split), MAX_TOKENS), len(self.vocab), dtype=np.int32)
        for row, words in enumerate(split):
            self.slots[row, :len(words)] = [ids[w] for w in words]
        self.vocab_keys = [fine_keys(w) for w in self.vocab]
        self.joined = [self._joined(words) for words in split]

        self.nameless = np.array([words == [NO_NAME] for words in split], dtype=bool)

        self.key_count = defaultdict(int)
        for words in split:
            for key in {k for w in words for k in fine_keys(w)}:
                self.key_count[key] += 1
        weights = [self._weight(w) for w in self.vocab] + [0.0]
        self.slot_weights = np.array(weights, dtype=np.float32)[self.slots]
        self.meaning_index = defaultdict(list)
        if self.translate:
            for i, word in enumerate(self.vocab):
                for meaning, weight in concepts(word).items():
                    self.meaning_index[meaning].append((i, weight))
        return self

    @staticmethod
    def _words(name):
        return list(dict.fromkeys(tokens(name)))[:MAX_TOKENS] or [NO_NAME]

    @staticmethod
    def _joined(words):
        """Whole name run together, so that spacing does not matter."""
        first = "".join(fine_keys(w)[0] for w in words)
        last = "".join(fine_keys(w)[-1] for w in words)
        return tuple(dict.fromkeys((first, last)))

    def _weight(self, word):
        """Rare words identify a mark; common ones (India, Foods) hardly do."""
        seen = max((self.key_count.get(k, 0) for k in fine_keys(word)), default=0)
        rarity = math.log((len(self.names) + 1) / (seen + 1)) / math.log(len(self.names) + 1)
        return max(0.1, rarity) * min(1.0, 0.4 + 0.15 * len(word))

    # -- scoring ---------------------------------------------------------------
    def _word_similarity(self, words):
        sim = sound_similarity([fine_keys(w) for w in words], self.vocab_keys,
                               self.coarse_share)
        if self.translate:
            for row, word in enumerate(words):
                for meaning, weight in concepts(word).items():
                    for col, other in self.meaning_index.get(meaning, ()):
                        sim[row, col] = max(sim[row, col], SAME_MEANING * weight * other)
        sim = np.clip((sim - SOFT_FLOOR) / (1 - SOFT_FLOOR), 0, 1)
        return np.hstack([sim, np.zeros((len(words), 1), dtype=np.float32)])

    def scores(self, clients, applications=None):
        """Clients x applications array; NaN where either side has no words to compare."""
        if applications is not None:
            self.fit(applications)
        split = [self._words(c) for c in clients]
        vocab = sorted({w for words in split for w in words})
        ids = {w: i for i, w in enumerate(vocab)}
        word_sim = self._word_similarity(vocab)
        out = np.clip((sound_similarity([self._joined(w) for w in split], self.joined,
                                        self.coarse_share) - SOFT_FLOOR)
                      / (1 - SOFT_FLOOR), 0, 1)
        total = self.slot_weights.sum(axis=1)
        for row, words in enumerate(split):
            pair = word_sim[[ids[w] for w in words]][:, self.slots]    # words x names x slots
            weight = np.array([self._weight(w) for w in words], dtype=np.float32)
            client_side = weight @ pair.max(axis=2) / weight.sum()
            other_side = (pair.max(axis=0) * self.slot_weights).sum(axis=1) / total
            best = np.maximum(client_side, other_side)
            worst = np.minimum(client_side, other_side)
            by_word = (1 - self.balance) * best + self.balance * worst
            np.maximum(out[row], by_word, out=out[row])
        out[:, self.nameless] = np.nan
        out[[words == [NO_NAME] for words in split]] = np.nan
        return out

    def search(self, query, k=100):
        row = self.scores([query])[0]
        best_first = np.argsort(-row, kind="stable")[:k]     # NaN sorts last
        return [(int(i), float(row[i])) for i in best_first if not np.isnan(row[i])]

    def score(self, a, b):
        """One pair on its own. Word rarity is unknown here, so use fit() for ranking."""
        return float(type(self)(self.translate, self.coarse_share, self.balance)
                     .fit([b]).scores([a])[0, 0])
