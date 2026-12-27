"""Build indian-words.tsv: Indian words as people spell them in Latin letters, with their English meanings. An addition to foreign-words.tsv.

    python -m evals.build_indian_words align DIR LANGUAGE        learns word pairs from translated sentences (needs eflomal)
    python -m evals.build_indian_words join DIR OUT.tsv          adds dictionaries and spellings, and writes the list

DIR holds the downloads. Sources, all open to commercial use with credit:
  Hindi.sentences.tsv ...   English TAB Indian sentence: NLLB mined bitext (allenai/nllb), ODC-BY 1.0. The start of each file is enough:
                            2.2 million different lines, English under 140 characters
  hin.zip ...               Aksharantar spellings (ai4bharat/Aksharantar), CC0 and CC BY 4.0
  alar.yml                  Alar Kannada-English dictionary, V. Krishna, ODbL 1.0
  enml                      Olam English-Malayalam dictionary, ODbL 1.0

Needs about 6 GB of memory and 10 minutes a language to align. The result is a database made from ODbL sources, so credit them and
share the list itself under the same terms if it is ever given out.

Dictionaries list a word once; names use any form of it (GUSSE from GUSSA, VILAKKUGAL from VILAKKU), and sentences hold them all.
"""
import csv
import json
import re
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .alarms import indian_sound
from .build_dictionary import meanings
from .translations import VAGUE

LANGUAGES = {"Hindi": "hin", "Marathi": "mar", "Gujarati": "guj", "Punjabi": "pan", "Bengali": "ben", "Tamil": "tam", "Telugu": "tel",
             "Kannada": "kan", "Malayalam": "mal"}
SENTENCES, LONGEST = 2_200_000, 28
SEEN, SHARE = 3, 0.15           # a meaning needs this many aligned sentences, and this share of those of its word
MOST_MEANINGS, MOST_SPELLINGS = 4, 6
INDIC = re.compile(r"[\u0900-\u0d7f\u200c\u200d]+")


def aligned(folder, language):
    """{Indian word: [(English word, share)]} by aligning translated sentences in both directions and keeping what agrees."""
    english, indian, seen = [], [], set()
    with open(folder / f"{language}.sentences.tsv", encoding="utf-8", errors="ignore") as lines:
        for line in lines:
            first, _, second = line.rstrip("\n").partition("\t")
            ours = [sys.intern(w) for w in re.findall("[a-z]+", first.lower())]
            theirs = [sys.intern(w) for w in (found.strip("\u200c\u200d।॥") for found in INDIC.findall(second)) if w]
            if first in seen or not (2 <= len(ours) <= LONGEST and 2 <= len(theirs) <= LONGEST and 0.3 < len(theirs) / len(ours) < 2.5):
                continue
            seen.add(first), english.append(ours), indian.append(theirs)
            if len(english) == SENTENCES:
                break
    paths = {end: folder / f"{language}.{end}" for end in ("en", "in", "forward", "backward")}
    for end, side in (("en", english), ("in", indian)):
        paths[end].write_text("".join(" ".join(words) + "\n" for words in side), encoding="utf-8")
    subprocess.run(["eflomal-align", "-s", paths["en"], "-t", paths["in"], "-f", paths["forward"], "-r", paths["backward"]], check=True)
    pairs = Counter()
    for ours, theirs, one, other in zip(english, indian, open(paths["forward"]), open(paths["backward"])):
        links = [tuple(map(int, link.split("-"))) for link in set(one.split()) & set(other.split())]
        left, right = Counter(i for i, _ in links), Counter(j for _, j in links)
        pairs.update((theirs[j], ours[i]) for i, j in links if left[i] == right[j] == 1)
    return shares(pairs)


def shares(pairs):
    total, out = Counter(), defaultdict(list)
    for (indian, _), n in pairs.items():
        total[indian] += n
    for (indian, english), n in pairs.most_common():
        if n >= SEEN and n / total[indian] >= SHARE:
            out[indian].append((english, n / total[indian]))
    return out


def alar(path):
    """{Kannada word: [English meaning]}. Read line by line: the file is 40 MB of YAML."""
    out, word = defaultdict(list), None
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            if line.startswith("  entry: "):
                word = line[9:].strip()
            elif line.startswith("    entry: ") and word:
                out[word] += meanings({"senses": [{"glosses": [line[11:].strip()]}]})
    return out


def olam(path):
    """{Malayalam word: [English meaning]}. The file runs from English to Malayalam."""
    out = defaultdict(list)
    with open(path, encoding="utf-8") as lines:
        for row in csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) == 3 and INDIC.fullmatch(row[2].strip()):
                out[row[2].strip()] += meanings({"senses": [{"glosses": [row[0]]}]})
    return out


def spellings(path, wanted):
    """{Indian word: its spellings in Latin letters}, as people wrote them. Dakshina is left out: its spellings are in our test pairs."""
    out = defaultdict(Counter)
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.endswith(("train.json", "valid.json")):
                continue
            with archive.open(name) as lines:
                for line in lines:
                    row = json.loads(line)
                    if row["native word"] in wanted and row["source"] != "Dakshina" and row["english word"].isalpha():
                        out[row["native word"]][row["english word"].lower()] += 1
    return {word: [s for s, _ in found.most_common(MOST_SPELLINGS)] for word, found in out.items()}


def spelled(word, language):
    """Our own spellings, for words nobody has spelled for us: as said, and letter by letter."""
    from indic_matching.sounds import CONSONANTS, SIGNS, VOWELS, fine_keys
    if language == "Bengali":
        word = word.replace("\u0995\u09cd\u09b7", "\u0995\u09cd\u0996")                  # SIKSHAK is said SHIKKHAK
    word = word.replace("\u0bb1\u0bcd\u0bb1", "\u0b9f\u0bcd\u0bb0")                    # Tamil VERRI is said VETRI
    consonants = {**CONSONANTS, 0x1A: "ch", 0x1B: "ch", 0x34: "zh"}
    signs, vowels = {**SIGNS, 0x48: "ai", 0x4C: "au"}, {**VOWELS, 0x10: "ai", 0x14: "au"}
    block, last, out = ord(re.search("[\u0900-\u0d7f]", word)[0]) & ~0x7F, len(word) - 1, []
    ends_silent = language in ("Hindi", "Marathi", "Gujarati", "Punjabi", "Bengali")
    for i, letter in enumerate(word):
        place, after = ord(letter) - block, ord(word[i + 1]) - block if i < last else None
        if place in consonants:
            out.append(consonants[place])
            if after not in signs and after not in (0x4D, 0x3C) and not (i == last and ends_silent):
                out.append("A")
        elif place in (0x01, 0x02, 0x70):
            out.append("n")
        else:
            out.append(vowels.get(place) or signs.get(place, ""))
    ours = "".join(out)
    unwritten = "ao" if language == "Bengali" else "a"                                      # ABARAN is also spelled ABORON
    said = [key.replace("c", "ch") for key in fine_keys(word) if key.isascii()]
    return list(dict.fromkeys([ours.replace("A", vowel) for vowel in unwritten] + said))


def loan(spelling, english):
    """COMPUTER in Tamil letters is no translation of COMPUTER."""
    from rapidfuzz.distance import Levenshtein
    return Levenshtein.normalized_similarity(indian_sound(spelling), indian_sound(english)) >= 0.6


def join(folder, path):
    with open(path, "w", encoding="utf-8") as out:
        for language, code in LANGUAGES.items():
            learned = {}
            with open(folder / f"{language}.words.tsv", encoding="utf-8") as lines:
                for line in lines:
                    indian, english, share = line.rstrip("\n").split("\t")
                    if len(english) > 2 and english not in VAGUE and float(share) >= SHARE:
                        learned.setdefault(indian, []).append(english)
            listed_too = {"Kannada": lambda: alar(folder / "alar.yml"), "Malayalam": lambda: olam(folder / "enml")}.get(language, dict)()
            for word, listed in listed_too.items():
                learned[word] = learned.get(word, []) + listed
            known, rows = spellings(folder / f"{code}.zip", learned), 0
            for word, listed in sorted(learned.items()):
                if len(re.findall("[\u0900-\u0d7f]", word)) < 2:
                    continue
                for spelling in dict.fromkeys(known.get(word, []) + spelled(word, language)):
                    kept = [m for m in dict.fromkeys(listed) if m not in VAGUE and not loan(spelling, m)][:MOST_MEANINGS]
                    if kept and len(spelling) > 2:
                        out.write(f"{language}\t{spelling}\t{'|'.join(kept)}\n")
                        rows += 1
            print(language, len(learned), "words,", sum(w in known for w in learned), "with spellings,", rows, "lines", flush=True)


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("align", "join"):
        raise SystemExit(__doc__)
    folder = Path(sys.argv[2])
    if sys.argv[1] == "join":
        return join(folder, sys.argv[3])
    with open(folder / f"{sys.argv[3]}.words.tsv", "w", encoding="utf-8") as out:
        for word, found in sorted(aligned(folder, sys.argv[3]).items()):
            out.writelines(f"{word}\t{english}\t{share:.3f}\n" for english, share in found)


if __name__ == "__main__":
    main()
