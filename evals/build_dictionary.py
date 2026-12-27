"""Build foreign-words.tsv, the word list behind the dictionary alarm, from the free Wiktionary extracts at kaikki.org.

    python -m evals.build_dictionary OUT.tsv [Language ...]      downloads about 4 GB, keeps about 20 MB

One line per spelling: language, word in plain Latin letters, the short English meanings joined by "|".
Inflected forms carry the meanings of their dictionary form (VOE has those of VOAR, to fly). Indian words
appear under their romanised spelling. A second pass reads the translations listed under English words, which name many
Indian words that have no entry of their own (GOLD gives the words for gold in every language). Wiktionary text is CC BY-SA 4.0: credit it wherever the list ships.
"""
import gzip
import json
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from urllib.request import urlopen

LANGUAGES = ("Portuguese Spanish Italian Catalan Dutch Afrikaans French German Latin "
             "Hindi Marathi Gujarati Bengali Punjabi Tamil Telugu Kannada Malayalam Sanskrit Urdu").split()
INDIAN = {"Hindi", "Marathi", "Gujarati", "Bengali", "Punjabi", "Tamil", "Telugu", "Kannada", "Malayalam", "Sanskrit", "Urdu"}
SKIP = {"suffix", "prefix", "affix", "letter", "symbol", "punct", "character", "infix", "interfix"}
NOT_A_MEANING = {"male given name", "female given name", "surname", "unisex given name", "abbreviation", "initialism", "from sanskrit"}


def plain(text):
    """Lower case, no accents: prabhāt is prabhat. Indian scripts keep their signs: one of them joins consonants, as in सूर्य."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c) or "\u0900" <= c <= "\u0d7f").lower()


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


def translated(languages):
    """Words given as translations of English ones: only for Indian languages, whose own dictionaries are small."""
    out = {}
    wanted = set(languages) & INDIAN
    with gzip.open(urlopen("https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl.gz")) as lines:
        for line in lines:
            if b'"translations"' not in line:
                continue
            entry = json.loads(line)
            english = entry.get("word", "").lower()
            if entry.get("pos") in SKIP | {"name"} or not re.fullmatch(r"[a-z]{3,}( [a-z]+)?", english):
                continue
            for item in entry.get("translations", []) + [t for s in entry.get("senses", []) for t in s.get("translations", [])]:
                word = plain(item.get("roman") or "")
                if item.get("lang") in wanted and re.fullmatch(r"[a-z]{2,24}", word):
                    out.setdefault((item["lang"], word), []).append(english)
    return [(language, word, "|".join(list(dict.fromkeys(m))[:10])) for (language, word), m in sorted(out.items())]


def main():
    path, languages = sys.argv[1], sys.argv[2:] or LANGUAGES
    with ProcessPoolExecutor(5) as pool, open(path, "w", encoding="utf-8") as f:
        for rows in pool.map(read, languages):
            print(rows[0][0], len(rows), flush=True)
            f.writelines("\t".join(r) + "\n" for r in rows)
        rows = translated(languages)
        print("translations of English words", len(rows), flush=True)
        f.writelines("\t".join(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
