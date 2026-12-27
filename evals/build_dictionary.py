"""Build foreign-words.tsv, the word list behind the dictionary alarm, from the free Wiktionary extracts at kaikki.org.

    python -m evals.build_dictionary OUT.tsv [Language ...]      downloads about 3.5 GB, keeps about 20 MB

One line per spelling: language, word in plain Latin letters, the short English meanings joined by "|".
Inflected forms carry the meanings of their dictionary form (VOE has those of VOAR, to fly). Indian words
appear under their romanised spelling. Wiktionary text is CC BY-SA 4.0: credit it wherever the list ships.
"""
import json
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from urllib.request import urlopen

LANGUAGES = ("Portuguese Spanish Italian Catalan Dutch Afrikaans French German Latin "
             "Hindi Marathi Gujarati Bengali Punjabi Tamil Telugu Kannada Malayalam Sanskrit Urdu").split()
SKIP = {"suffix", "prefix", "affix", "letter", "symbol", "punct", "character", "infix", "interfix"}
NOT_A_MEANING = {"male given name", "female given name", "surname", "unisex given name", "abbreviation", "initialism", "from sanskrit"}


def plain(text):
    """Lower case, no accents: prabhāt is prabhat."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()


def meanings(entry):
    """Meanings of up to two words. Notes in brackets, "to" and articles are dropped."""
    out = []
    for sense in entry.get("senses", [])[:6]:
        if sense.get("form_of") or sense.get("alt_of"):
            continue
        for gloss in (sense.get("glosses") or [])[-1:]:
            for part in re.split(r"[,;/]", re.sub(r"\([^)]*\)", "", gloss)):
                part = re.sub(r"^(to|a|an|the)\s+", "", part.strip().lower()).strip(" .:")
                if re.fullmatch(r"[a-z]+( [a-z]+)?", part) and len(part) > 2 and part not in NOT_A_MEANING:
                    out.append(part)
    return list(dict.fromkeys(out))


def spellings(entry):
    romanised = [f["form"] for f in entry.get("forms", []) if "romanization" in f.get("tags", [])][:2]
    return [s for s in map(plain, romanised or [entry.get("word", "")]) if re.fullmatch(r"[a-z]{2,24}", s)]


def read(language):
    own, inflected = {}, {}
    with urlopen(f"https://kaikki.org/dictionary/{language}/kaikki.org-dictionary-{language}.jsonl") as lines:
        for line in lines:
            entry = json.loads(line)
            if entry.get("pos") in SKIP:
                continue
            found = meanings(entry)
            for word in spellings(entry):
                if found:
                    own.setdefault(word, []).extend(found)
                for sense in entry.get("senses", [])[:6]:
                    for base in (sense.get("form_of") or []) + (sense.get("alt_of") or []):
                        inflected.setdefault(word, set()).add(plain(base["word"]))
    out = {word: list(dict.fromkeys(m)) for word, m in own.items()}
    for word, bases in inflected.items():
        borrowed = [m for base in sorted(bases) for m in own.get(base, [])[:4]]
        if borrowed:
            out[word] = list(dict.fromkeys(out.get(word, []) + borrowed))
    return [(language, word, "|".join(m[:10])) for word, m in sorted(out.items())]


def main():
    path, languages = sys.argv[1], sys.argv[2:] or LANGUAGES
    with ProcessPoolExecutor(5) as pool, open(path, "w", encoding="utf-8") as f:
        for rows in pool.map(read, languages):
            print(rows[0][0], len(rows), flush=True)
            f.writelines("\t".join(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
