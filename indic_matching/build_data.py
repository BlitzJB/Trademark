"""Build data/ from public downloads.

    python -m indic_matching.build_data KAIKKI_DIR CMUDICT_FILE

KAIKKI_DIR holds <Language>.jsonl files from https://kaikki.org/dictionary/
(Wiktionary, CC BY-SA). CMUDICT_FILE is cmudict.dict (BSD licence).
"""
import gzip
import json
import re
import sys
from pathlib import Path

from indic_matching.sounds import ARPA, DATA, INDIC, tidy

SKIP_TAGS = {"form-of", "alt-of", "no-gloss", "romanization", "abbreviation"}
SKIP_POS = {"suffix", "prefix", "character", "letter", "symbol", "punct", "infix", "particle",
            "det", "pron", "prep", "postp", "conj", "article"}
STOP = set("a an the to of in on for by with and or any one some other thing kind type sort "
           "something someone etc it is be used name given male female surname village city "
           "very more most this that from as at who which not".split())


def meanings(gloss):
    gloss = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", gloss.lower())
    gloss = gloss.split(":")[0]
    if re.search(r"\b(given name|surname|spelling of|form of|plural of|singular of)\b", gloss):
        return
    for part in re.split(r"[,;/]", gloss):
        words = [w for w in re.findall(r"[a-z]+", part)]
        while words and words[0] in ("a", "an", "the", "to", "be"):
            words = words[1:]
        if 1 <= len(words) <= 2 and not (len(words) == 1 and words[0] in STOP):
            yield " ".join(words)


def lexicon(folder):
    entries = {}
    for path in sorted(folder.glob("*.jsonl")):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                word = row["word"]
                if not INDIC.search(word) or " " in word or row.get("pos") in SKIP_POS:
                    continue
                known = entries.setdefault(word, [])
                for sense in row.get("senses", []):
                    if SKIP_TAGS & set(sense.get("tags", [])):
                        continue
                    for gloss in sense.get("glosses", [])[-1:]:
                        for meaning in meanings(gloss):
                            if meaning not in known:
                                known.append(meaning)
    return {w: m[:12] for w, m in entries.items() if m}


def main():
    folder, cmu = map(Path, sys.argv[1:3])
    DATA.mkdir(exist_ok=True)
    entries = lexicon(folder)
    with gzip.open(DATA / "lexicon.tsv.gz", "wt", encoding="utf-8") as fh:
        for word in sorted(entries):
            fh.write(word + "\t" + "|".join(entries[word]) + "\n")
    sounds = {}
    for line in open(cmu, encoding="utf-8"):
        word, *phones = line.split("#")[0].split()
        if word.isalpha() and word not in sounds:
            sounds[word] = tidy("".join(ARPA[re.sub(r"\d", "", p)] for p in phones))
    with gzip.open(DATA / "english_sounds.tsv.gz", "wt") as fh:
        for word in sorted(sounds):
            fh.write(f"{word}\t{sounds[word]}\n")
    print(len(entries), "words with meanings;", len(sounds), "English pronunciations")


if __name__ == "__main__":
    main()
