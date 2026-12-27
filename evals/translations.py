"""Two alarms for names that translate each other, in place of the dictionary alarm of evals.filing_alarms.

  meaning: dictionary   the same word list, but a reading counts by how likely a shopper is to see it, and the score rises when a
                        multilingual model also finds the two names unusually close
  meaning: gloss        a short English meaning of each name, written once by a language model that never sees a pair, compared as words

    python -m evals.translations --dictionary foreign-words.tsv --glosses FILE... --today RESULTS --models DIR --corpus DIR
        --week SUITE_DIR --out OUT --classes FILE... [--readings FILE...] [--clients FILE...] [--part open]
    python -m evals.translations ... --list-missing DIR            writes the names that have no gloss yet, and stops
    python -m evals.translations ... --no-glosses                  the dictionary alarm alone: no language model, and not today's alarm
    python -m evals.translations ... --indian-words indian-words.tsv    adds the words of evals.build_indian_words (8 GB of memory)

OUT gets pairs.csv and week.csv in the format of the corpus's score.py. They replace the rows of "meaning: dictionary" and
"same goods, meaning: dictionary" in RESULTS, the folder written by evals.filing_alarms and evals.same_goods (today's alarm).

Glosses: lines of name TAB gloss, where a gloss is "blue lotus|water lily" and "-" means the name says nothing. To make them, give the
model alarm_data/gloss_prompt.txt and DIR/journal-names.txt, then pass --glosses DIR/journal-names.txt=ANSWERS.txt. An answer that does
not repeat its name is thrown away. DIR/client-names.txt holds the names that only the clients have: they show who the clients are, so
don't send them to an outside provider. Write those glosses at intake.

Missing glosses must never hide a conflict: where any name of a client or an application has none, today's dictionary alarm still counts
for that pair, beside the new one.

Cut-offs are fixed. Unlike evals.run_alarms, no client gets a lower one for having no close names in past journals: that rule
made a client's twelve least bad translations trip every week.
"""
import argparse
import csv
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from .alarms import indian_sound
from .build_dictionary import plain
from .filing_alarms import ARABIC, FILLER, INDIAN, bare, tamil_voiced, written
from .flag_filter import COMMON
from .matchers import normalise
from .run_alarms import embed_missing, load_readings, names_of, read
from .same_goods import alike

DICTIONARY, GLOSS, SAME_GOODS = "meaning: dictionary", "meaning: gloss", "same goods, "
ANYWHERE, ON_SAME_GOODS, GLOSS_CUT = 0.67, 0.50, 0.45
LEARNED = 1.2         # a match that only the learned Indian words show needs this much more
MODEL = "embeddinggemma-2"
PLANTED = "ELEPHANT", "HAATHI"             # a known translation that both alarms must catch in every run

CODES = {"Portuguese": "pt", "Spanish": "es", "Italian": "it", "Catalan": "ca", "Dutch": "nl", "French": "fr", "German": "de"}
SKIPPED = FILLER - {"new", "house"}         # NOVO TEMPO is NEW TIME
# Ideas too thin to carry a likeness by themselves: "that", "give", "one", "good".
VAGUE = set("""
a an the that this these those there here it its he she they them we us you your yours his her hers him our ours me my mine i one ones
some any all each every such same other another both which who whom whose what when where why how is be am are was were been being do
does did done have has had having can could may might must shall should will would not no nor yes and or but if then than so as at by
for from in into of off on onto out over to too up upon with within without about above across after again against along also among
around away back before behind below beneath beside besides between beyond down during ever except few first just last least less like
many more most much near never next now once only own per quite rather since still through thus till together toward towards under
until very via well while yet get got give given go gone come came make made take taken put let set say said see seen know known use
used keep want need become happen thing things stuff matter way kind sort type form manner someone something anyone person people man
bad good big small act state place time part piece side end lot""".split())


@lru_cache(maxsize=None)
def frequency(word, language="en"):
    from wordfreq import zipf_frequency
    return zipf_frequency(word, language)


@lru_cache(maxsize=None)
def ideas_of(word):
    """{idea: strength} of an English word: itself, its synonyms (the first sense counts most) and the parts of a compound."""
    from nltk.corpus import wordnet
    base = wordnet.morphy(word) or word
    out = {}
    for sense, strength in zip(wordnet.synsets(base)[:3], (0.8, 0.65, 0.5)):
        out.setdefault(base, 1.0)
        for lemma in sense.lemmas():
            for name in [lemma.name()] + [p.name() for p in lemma.pertainyms()]:
                if name.isalpha():
                    out[name.lower()] = max(out.get(name.lower(), 0), strength)
    for idea in list(out):
        for i in range(3, len(idea) - 2) if len(idea) > 5 else ():          # SUNRISE is SUN + RISE
            left, right = idea[:i], idea[i:]
            if min(frequency(left), frequency(right)) > 3.5 and wordnet.morphy(left) == left and wordnet.synsets(right):
                out.setdefault(left, 0.85 * out[idea])
    return out


def is_english(word):
    return word.isascii() and frequency(word) >= 3.3 and bool(ideas_of(word))


class Readings:
    """What a word may mean in another language, and how likely a shopper is to read it so."""

    def __init__(self, *paths):
        self.latin, self.said, self.urdu = {}, {}, {}
        languages = defaultdict(set)
        for path in paths:
            for line in open(path, encoding="utf-8"):
                language, word, listed = line.rstrip("\n").split("\t")
                meanings = [(meaning, max(0.45, 1 - 0.12 * n)) for n, meaning in enumerate(listed.split("|"))]
                if language not in INDIAN:
                    self.latin.setdefault(word, {}).setdefault(language, []).extend(meanings)
                    continue
                # Scholars write the sound CH as C.
                spoken = {word} | (tamil_voiced(word) if language == "Tamil" else set())
                for key in {indian_sound(re.sub("c(?!h)", "ch", w)) for w in spoken}:
                    self._note(self.said, key, meanings)
                    for meaning, _ in meanings:
                        languages[key, meaning].add(language)
                if language == "Urdu" and len(written(word)) > 1:
                    self._note(self.urdu, written(word), meanings)
        for key, found in self.said.items():                                  # a meaning only one Indian language has is less known
            for meaning in found:
                found[meaning] *= 0.85 if len(languages[key, meaning]) == 1 else 1
        self.bare = {}
        for key, found in self.said.items():
            self.bare.setdefault(bare(key), []).append(found)

    @staticmethod
    def _note(table, key, meanings):
        found = table.setdefault(key, {})
        for meaning, weight in meanings:
            found[meaning] = max(found.get(meaning, 0), weight)

    def meanings(self, word):
        """[(meaning, belief)] for a word as written, or as an Indian word is said."""
        if ARABIC.search(word):
            return [(m, 0.8 * w) for m, w in self.urdu.get(written(word), {}).items()]
        if word.isascii():
            # Tamil spellings double a sound in full: VETRTRI is VETRI, PANGKU is PANGU.
            single = word.replace("trtr", "tr").replace("ngk", "ng")
            keys = list(dict.fromkeys([indian_sound(word), indian_sound(single)])) if len(word) > 2 else []
        else:
            from indic_matching.sounds import fine_keys, script_of
            keys = list(fine_keys(word)) if script_of(word) != "latn" else []
        out, english = [], is_english(word)                                   # few read STAR as the Dutch for starling
        for language, listed in self.latin.get(word, {}).items():
            belief = 0.55 if english else 1.0
            if language in CODES and frequency(word, CODES[language]) < 2:
                belief *= 0.75
            if language in ("Latin", "Afrikaans", "Dutch", "Catalan"):
                belief *= 0.9
            out += [(m, w * belief) for m, w in listed]
        belief = (0.75 if english else 1.0) * (0.85 if word.isascii() and len(word) < 4 else 1.0)
        out += [(m, w * belief) for key in keys for m, w in self.said.get(key, {}).items()]
        if not ideas_of(word):
            out += [(m, w * 0.75) for key in keys for found in self.bare.get(bare(key), []) for m, w in found.items()]
        return out

    @staticmethod
    def _ideas(meanings):
        out = {}
        for meaning, belief in meanings:
            for idea, strength in (ideas_of(meaning) or {meaning: 1.0}).items():
                out[idea] = max(out.get(idea, 0), strength * belief)
        return out

    @lru_cache(maxsize=None)
    def of(self, word):
        """[(ideas in English, ideas by translation)], one item for each piece of a run-together word."""
        whole = ideas_of(word), self._ideas(self.meanings(word))
        if any(whole) or len(word) < 6:
            return [whole] if any(whole) else []
        cuts = []
        weaker = lambda piece, ideas: {idea: s * (0.75 if len(piece) > 3 else 0.525) for idea, s in ideas.items()}
        for i in range(3, len(word) - 2):
            pieces = word[:i], word[i:]
            shared = set(self.latin.get(pieces[0], {})) & set(self.latin.get(pieces[1], {}))
            if shared or all(indian_sound(p) in self.said for p in pieces) or all(map(ideas_of, pieces)):
                known = min(max([frequency(p)] + [frequency(p, CODES[l]) for l in self.latin.get(p, {}) if l in CODES]) for p in pieces)
                cuts.append((min(i, len(word) - i) + 0.3 * min(known, 4),
                             [(weaker(p, ideas_of(p)), weaker(p, self._ideas(self.meanings(p)))) for p in pieces]))
        said = indian_sound(word)
        for i in range(3, len(said) - 2):                                     # FALAXAR is PHAL + KSHAR: a joining A is dropped
            left, right = said[:i] if said[:i] in self.said else said[:i].rstrip("a"), said[i:]
            if len(left) > 2 and left in self.said and right in self.said:
                cuts.append((min(i, len(said) - i) - 0.5, [({}, weaker(p, self._ideas(self.said[p].items()))) for p in (left, right)]))
        return max(cuts, key=lambda c: c[0])[1] if cuts else []


class Translated:
    """How much of both names is the same idea in different languages. English against English is left to other alarms."""

    def __init__(self, readings, past_names):
        self.readings, self.total = readings, len(past_names)
        self.seen = Counter()
        for name in past_names:
            self.seen.update({idea for same, foreign, _, _ in self.pieces(name) for idea in (*same, *foreign)})

    @lru_cache(maxsize=None)
    def pieces(self, name):
        """[(own ideas, foreign ideas, number of its word, weight)]. Trade words weigh little."""
        words = [w for w in normalise(name).split() if w not in SKIPPED and len(w) > 2] or normalise(name).split()
        light = COMMON | {"new"} if any(w not in COMMON and w != "new" for w in words) else set()
        out = []
        for n, word in enumerate(words):
            found = self.readings.of(plain(word)) or [({}, {})]
            weight = (0.3 if word in light else 1.0) * (1 if len(found) == 1 else 0.6)
            out += [(same, foreign, n, weight) for same, foreign in found]
        return out

    @lru_cache(maxsize=None)
    def telling(self, idea):
        rare = math.log(self.total / max(1, self.seen.get(idea, 1))) / math.log(self.total)
        return (0.4 + 0.6 * rare) * (0.35 if idea in VAGUE else 1)

    def index(self, names):
        having = {}
        for i, name in enumerate(names):
            for a, (same, foreign, _, _) in enumerate(self.pieces(name)):
                for kind, ideas in enumerate((same, foreign)):
                    for idea, strength in ideas.items():
                        if strength > 0.25:
                            having.setdefault((idea, kind), []).append((i, a, strength))
        return having

    def _meetings(self, client, having):
        """{name: {(client piece, its piece): (score, score before rarity, idea)}}"""
        hits = {}
        for c, (same, foreign, _, _) in enumerate(self.pieces(client)):
            for kind, ideas in enumerate((same, foreign)):
                for idea, strength in ideas.items():
                    if strength <= 0.25:
                        continue
                    for other in (1,) if kind == 0 else (0, 1):
                        for i, a, theirs in having.get((idea, other), ()):
                            plainly = strength * theirs * (1 if kind != other else 0.85)
                            pairs, score = hits.setdefault(i, {}), plainly * self.telling(idea)
                            if score > pairs.get((c, a), (0,))[0]:
                                pairs[c, a] = score, plainly, idea
        return hits

    def compare(self, client, names, having=None):
        """{place in names: (score, "sun: SUN = PRABHAT")} for the names that share an idea."""
        out, mine = {}, self.pieces(client)
        for i, pairs in self._meetings(client, having if having is not None else self.index(names)).items():
            out[i] = self._join(client, names[i], mine, self.pieces(names[i]), pairs)
        return out

    def _join(self, client, name, mine, theirs, pairs):
        used_c, used_a, taken = set(), set(), []
        for (c, a), found in sorted(pairs.items(), key=lambda p: -p[1][0]):
            if c not in used_c and a not in used_a:
                used_c.add(c), used_a.add(a)
                taken.append((c, a, *found))
        covered = all(p[3] <= 0.3 or k in used for pieces, used in ((mine, used_c), (theirs, used_a)) for k, p in enumerate(pieces))
        left_c, left_a = ({p[2] for k, p in enumerate(pieces) if k not in used} for pieces, used in ((mine, used_c), (theirs, used_a)))
        total = best = 0
        for c, a, score, plainly, _ in taken:
            # NEW TIME says NOVO TEMPO in full, so it does not matter that its words are common.
            score = max(score, 0.85 * plainly) if covered else score
            score *= 0.55 if mine[c][2] in left_c or theirs[a][2] in left_a else 1       # the GATE in COLGATE alone says little
            best = max(best, score * max(mine[c][3], theirs[a][3]))
            total += score * (mine[c][3] + theirs[a][3])
        words = [[w for w in normalise(n).split() if w not in SKIPPED and len(w) > 2] or normalise(n).split() for n in (client, name)]
        why = "; ".join(f"{idea}: {words[0][mine[c][2]].upper()} = {words[1][theirs[a][2]].upper()}" for c, a, *_, idea in taken[:3])
        return 0.35 * best + 0.65 * total / sum(p[3] for p in mine + theirs), why


class Closeness:
    """How unusual it is, among past journal names, to be as close to a name as this in the multilingual model."""

    def __init__(self, folder, past_names):
        from .name_matchers import SavedVectors, embedding_key
        import json
        SavedVectors(folder, MODEL)                                           # refuses a folder whose two files disagree
        self.key = embedding_key
        self.place = {name: i for i, name in enumerate(json.loads((folder / "names.json").read_text(encoding="utf-8")))}
        self.vectors = np.load(folder / f"{MODEL}.npy").astype(np.float32)
        self.past = self.vectors[[self.place[embedding_key(n)] for n in past_names if embedding_key(n) in self.place]]

    @lru_cache(maxsize=None)
    def _usual(self, name):
        return np.sort(self.past @ self.vectors[self.place[self.key(name)]])

    def share(self, a, b):
        """The part of past names at least as close, seen from both sides. 1 when a name has no vector."""
        if self.key(a) not in self.place or self.key(b) not in self.place:
            return 1.0
        here = float(self.vectors[self.place[self.key(a)]] @ self.vectors[self.place[self.key(b)]])
        one, other = (1 - np.searchsorted(self._usual(n), here) / len(self.past) for n in (a, b))
        return math.sqrt(one * other)


LEAST = 0.15          # below this no dictionary link is worth a second opinion


def with_closeness(score, share):
    """The dictionary score, raised or lowered by the model. The model can never trip the alarm alone."""
    return 0.0 if score < LEAST else score + 0.1 * (min(3, -math.log10(max(share, 1e-6))) - 0.5)


class Glosses:
    """Compares names by their glosses. Rarity of a word is counted over the glosses of the week's names."""

    def __init__(self, glosses, week_names):
        self.glosses = {" ".join(name.split()): gloss for name, gloss in glosses.items() if gloss.strip()}
        self.seen, self.total = Counter(), max(2, len(week_names))
        for names in week_names:
            self.seen.update({idea for n in names for words in self.words(n) for _, ideas in words for idea in ideas})

    def __contains__(self, name):
        return " ".join(name.split()) in self.glosses

    def text(self, name):
        return self.glosses.get(" ".join(name.split()), "-")

    @lru_cache(maxsize=None)
    def words(self, name):
        """[[(word, its ideas)]], one list for each way to read the name."""
        found = ([w for w in re.findall("[a-z]+", text.lower()) if w not in SKIPPED and len(w) > 2] for text in self.text(name).split("|"))
        return [[(w, ideas_of(w) or {w: 1.0}) for w in words] for words in found if words]

    def _telling(self, idea):
        return 0.4 + 0.6 * math.log(self.total / max(1, self.seen[idea])) / math.log(self.total)

    def index(self, names):
        having = defaultdict(set)
        for name in names:
            for words in self.words(name):
                for _, ideas in words:
                    for idea in ideas:
                        having[idea].add(name)
        return having

    def near(self, client, having):
        return {name for words in self.words(client) for _, ideas in words for idea in ideas for name in having.get(idea, ())}

    def score(self, client, name):
        own, best = [set(re.findall("[a-z]+", n.lower())) for n in (client, name)], 0.0
        weight = lambda w: 0.35 if w in COMMON or w in VAGUE else 1
        for mine in self.words(client):
            for theirs in self.words(name):
                used, met = set(), []
                for word, ideas in mine:
                    options = [(max(ideas[i] * other[i] * self._telling(i) for i in ideas.keys() & other.keys()), k, w)
                               for k, (w, other) in enumerate(theirs) if k not in used and ideas.keys() & other.keys()]
                    if not options:
                        continue
                    found, k, w = max(options)
                    if not (word in own[0] and w in own[1]):                  # both names say it in English: left to other alarms
                        used.add(k)
                        met.append((found, weight(word) + weight(w)))
                if met:
                    total = sum(weight(w) for w, _ in mine + theirs)
                    best = max(best, 0.35 * max(f * min(1, w / 2) for f, w in met) + 0.65 * sum(f * w for f, w in met) / total)
        return best


def read_glosses(paths):
    """{name: gloss}. NAMES=ANSWERS checks the model's lines (number, name, gloss) against the list it was given.

    An answer under another name's number stays out, so its name counts as missing: a model that skips a line and goes on counting
    would otherwise give every later name its neighbour's meaning."""
    def lines(path):
        with open(path, encoding="utf-8") as f:
            return [line.rstrip("\n").split("\t") for line in f if "\t" in line]

    out = {}
    for path in map(str, paths):
        if "=" not in path:
            out.update((row[0], row[1]) for row in lines(path))
            continue
        asked, answers = map(lines, path.split("=", 1))
        names, wrong = dict(row[:2] for row in asked), 0
        for number, *answer in answers:
            if len(answer) == 2 and number in names and " ".join(answer[0].split()) == names[number]:
                out[names[number]] = answer[1]
            else:
                wrong += 1
        print(f"{path}: {len(names)} names asked, {wrong} answers thrown away for a wrong name or shape", flush=True)
    return out


def write_missing(folder, missing, public):
    """Two numbered lists. The planted pair goes along, so that a model that answers nonsense is caught."""
    folder.mkdir(parents=True, exist_ok=True)
    for file, names in (("journal-names.txt", {n for n in missing if n in public} | set(PLANTED)),
                        ("client-names.txt", {n for n in missing if n not in public} - set(PLANTED))):
        listed = sorted({" ".join(n.split()) for n in names})
        (folder / file).write_text("".join(f"{i}\t{name}\n" for i, name in enumerate(listed)), encoding="utf-8")


COLUMNS = ["client_name", "client_from", "application_name", "application_from", "shared"]


class Pairs:
    """Scores marks against marks and says which alarms trip."""

    def __init__(self, translated, closeness, glosses, learned=None):
        """learned: a second Translated that also knows the words of evals.build_indian_words. It can add trips, never take one away."""
        self.lists = [(translated, 1.0)] + ([(learned, LEARNED)] if learned else [])
        self.closeness, self.glosses = closeness, glosses

    def prepare(self, names):
        self.names = list(dict.fromkeys(names))
        self.having, self.glossed = [words.index(self.names) for words, _ in self.lists], self.glosses.index(self.names)

    @lru_cache(maxsize=None)
    def against(self, client):
        """{name: [(alarm, score over its cut-off, why)]}, with the same-goods alarms marked as such."""
        out = defaultdict(list)
        for (words, bar), having in zip(self.lists, self.having):
            for i, (score, why) in words.compare(client, self.names, having).items():
                if score >= LEAST:
                    name, final = self.names[i], with_closeness(score, self.closeness.share(client, self.names[i])) / bar
                    out[name] += [(DICTIONARY, final / ANYWHERE, why), (SAME_GOODS + DICTIONARY, final / ON_SAME_GOODS, why)]
        for name in self.glosses.near(client, self.glossed):
            score = self.glosses.score(client, name) / GLOSS_CUT
            if score > 0:
                out[name].append((SAME_GOODS + GLOSS, score, f"{self.glosses.text(client)} / {self.glosses.text(name)}"))
        return out

    def best(self, clients, applications, same):
        """{alarm: (score, client name, application name, why)} for two marks, each with several names."""
        out = {}
        for c in clients:
            found = self.against(c)
            for a in applications:
                for alarm, score, why in found.get(a, ()):
                    if (same or not alarm.startswith(SAME_GOODS)) and score > out.get(alarm, (0,))[0]:
                        out[alarm] = score, c, a, why
        return out

    def complete(self, names):
        return all(n in self.glosses for n in names)


ALARMS = (DICTIONARY, SAME_GOODS + DICTIONARY, SAME_GOODS + GLOSS)


def todays_trips(folder, name, key):
    """Rows of today's dictionary alarms that tripped, by pair."""
    out = defaultdict(list)
    for path in sorted(folder.rglob(name)):
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["alarm"].removeprefix(SAME_GOODS) == DICTIONARY and row.get("tripped", "1") == "1":
                    out[key(row)].append(row)
    return out


def row_of(trip, source=lambda name: ""):
    """Score and COLUMNS of what settle found."""
    if isinstance(trip, dict):
        return [trip["score"], *(trip[c] for c in COLUMNS)]
    score, (client, application, why) = trip
    return [f"{score:.3f}", client, "", application, source(application), why]


def settle(judge, ours, theirs, same, todays):
    """{alarm: (score, [client name, application name, why])} or {alarm: today's row}, for the alarms that trip.

    Today's rows count only where a gloss is missing and the new alarm of that name does not trip by itself."""
    old = {} if judge.complete(ours + theirs) else {row["alarm"]: row for row in todays}
    found = {alarm: (score, names) for alarm, (score, *names) in judge.best(ours, theirs, same).items() if score >= 1}
    return {alarm: found.get(alarm) or old[alarm] for alarm in ALARMS if alarm in found or alarm in old}


def check_planted(judge, glosses):
    """Stops the run when the known translation is missed: an empty word list or a bad gloss file must not look like a quiet week."""
    found = judge.best([PLANTED[0]], [PLANTED[1]], True)
    for alarm in [SAME_GOODS + DICTIONARY] + ([SAME_GOODS + GLOSS] if glosses else []):
        if found.get(alarm, (0,))[0] < 1:
            raise SystemExit(f"{alarm} missed the conflict planted for it: {' / '.join(PLANTED)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--dictionary", "--models", "--corpus", "--week"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--indian-words", type=Path, help="the list of evals.build_indian_words")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--today", type=Path, help="results of today's alarm, for names without a gloss")
    parser.add_argument("--glosses", nargs="*", default=[], help="files of name TAB gloss, or NAMES=ANSWERS")
    parser.add_argument("--no-glosses", action="store_true", help="the dictionary alarm alone, with no fallback to today's")
    parser.add_argument("--list-missing", type=Path)
    parser.add_argument("--part", choices=["open", "heldout"], default="open")
    parser.add_argument("--readings", type=Path, nargs="*", default=[])
    parser.add_argument("--classes", type=Path, nargs="*", default=[])
    parser.add_argument("--clients", type=Path, nargs="*", help="client marks to judge the week for; the corpus's own if left out")
    parser.add_argument("--embedder", default="google/embeddinggemma-2")
    args = parser.parse_args()
    if args.no_glosses and (args.glosses or args.list_missing):
        parser.error("--no-glosses goes with neither --glosses nor --list-missing")
    if not args.out and not args.list_missing:
        parser.error("--out is needed")
    if args.out and not args.no_glosses and not args.today:
        parser.error("--today is needed, unless --no-glosses")

    readings = load_readings(args.readings)
    given = {str(m["id"]): m["classes"] for path in args.classes for m in read(path)}
    classes = lambda m: set(map(int, given.get(str(m["id"])) or m["classes"] or []))
    marks = {str(m["id"]): m for m in read(args.corpus / args.part / "marks.jsonl")}
    pairs = read(args.corpus / args.part / "pairs.jsonl")
    week = [(str(m["id"]), names_of(m, readings), classes(m)) for m in read(args.week / "marks.jsonl")]
    portfolio = [m for path in args.clients or [args.corpus / "background" / f"clients-{args.part}.jsonl"] for m in read(path)]
    by_brand = defaultdict(set)
    for m in portfolio:
        by_brand[m["brand"]] |= classes(m)
    clients = [(str(m["id"]), names_of(m, readings, client=True), classes(m) or by_brand[m["brand"]]) for m in portfolio]
    sides = {p["pair_id"]: (names_of(marks[str(p["client_id"])], readings, client=True),
                            names_of(marks[str(p["application_id"])], readings)) for p in pairs}

    glosses = Glosses(read_glosses(args.glosses), [names for _, names, _ in week])
    every = {n for _, names, _ in week + clients for n in names} | {n for two in sides.values() for names in two for n in names}
    if args.no_glosses:
        glosses = Glosses(dict.fromkeys(every, "-"), [names for _, names, _ in week])
    else:
        missing = {n for n in every if n not in glosses}
        print(f"{len(missing)} of {len(every)} names have no gloss; today's dictionary still counts for them", flush=True)
        if args.list_missing:
            return write_missing(args.list_missing, missing, {n for _, names, _ in week for n in names})

    import json
    past = json.loads((args.models / "journal-names.json").read_text(encoding="utf-8"))
    embed_missing(sorted(every | set(past)), args.models, args.embedder)
    learned = Translated(Readings(args.dictionary, args.indian_words), past) if args.indian_words else None
    judge = Pairs(Translated(Readings(args.dictionary), past), Closeness(args.models / "vectors", past), glosses, learned)
    alarms = ALARMS[:2] if args.no_glosses else ALARMS
    judge.prepare([n for _, names, _ in week for n in names] + [n for _, names in sides.values() for n in names] + [PLANTED[1]])
    check_planted(judge, glosses if args.glosses else None)

    today_pairs, today_week = {}, {}
    if not args.no_glosses:
        today_pairs = todays_trips(args.today, "pairs.csv", lambda r: r["pair_id"])
        today_week = todays_trips(args.today, "week.csv", lambda r: (r["client_id"], r["application_id"]))
        if not today_pairs or not today_week:
            raise SystemExit(f"{args.today} has no trips of today's dictionary alarm, so a missing gloss would hide conflicts")
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "pairs.csv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["pair_id", "alarm", "tripped", "score", "reason", *COLUMNS])
        for p in pairs:
            ours, theirs = sides[p["pair_id"]]
            same = alike(*(classes(marks[str(p[side])]) for side in ("client_id", "application_id")))
            tripped, scores = settle(judge, ours, theirs, same, today_pairs.get(p["pair_id"], ())), judge.best(ours, theirs, same)
            for alarm in alarms:
                if not ours or not theirs:
                    row = ["na", "", "no name on the " + ("application" if ours else "client") + " side", *[""] * 5]
                elif alarm in tripped:
                    row = [1, *row_of(tripped[alarm])]
                    row.insert(2, "")
                else:
                    row = [0, f"{scores.get(alarm, (0,))[0]:.3f}", *[""] * 6]
                out.writerow([p["pair_id"], alarm, *row])
    with open(args.out / "week.csv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["client_id", "application_id", "alarm", "score", *COLUMNS])
        named = Named(week, readings, args.week)
        for client_id, ours, goods in clients:
            near = {a for c in ours for a in judge.against(c)}
            for application_id, theirs, their_goods in week:
                todays = today_week.get((client_id, application_id), ())
                if todays or near.intersection(theirs):
                    for alarm, trip in settle(judge, ours, theirs, alike(goods, their_goods), todays).items():
                        out.writerow([client_id, application_id, alarm, *row_of(trip, lambda name: named.source(application_id, name))])
    print("done", flush=True)


class Named:
    """Where each application name came from: evals.flag_filter treats a second line of a logo differently."""

    def __init__(self, week, readings, folder):
        from .run_alarms import named
        self.sources = {str(m["id"]): named(m, readings) for m in read(folder / "marks.jsonl")}

    def source(self, application_id, name):
        return self.sources[application_id].get(name, "")


if __name__ == "__main__":
    main()
