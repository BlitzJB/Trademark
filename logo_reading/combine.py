"""Join the raw answers of several readers into one line per logo.

    python -m logo_reading.combine OUT_JSONL SET readers/q8vl.jsonl readers/q35_9b.jsonl [readers/indic.jsonl]
        [--if-unsure readers/q35_4b.jsonl readers/gemma4e4b.jsonl]

The --if-unsure readers count only for a logo where the main vision models read different names.

Each output line has: id, names (best first), confidence and role for each name,
agree (both vision models read the same main name) and status. Roles:

    main    the brand name as a vision model read it, or its spelling in English letters
    indic   a line in Indian letters from the Indian-script reader, or its spelling in
            English letters. Listed before main outside Devanagari, where the vision
            models often make a name up; their names stay, with a low confidence
    second  the first other line that looks like a brand, one per vision model: DIAMATRIX under
            KGK, GREEN MIRACLE under Stanes. Many are only taglines, so use it for new
            applications and never for a client's own logo
    other   any other words on the logo: taglines, company names, pack text

Main, indic and second are candidate names. Other is safe only for strict alarms.
Status is failed when nothing was read and any reader failed: that logo is unread, not wordless.
"""

import argparse
import json
import re

from logo_reading.reader import key
from logo_reading.spelling import in_english, script

RANK = {"main": 0, "indic": 1, "second": 2, "other": 3}
# A line made only of these is a tagline, a company ending or pack text, not a brand.
COMMON = set(
    "a all an and as at be beyond by every for from future in is it its life make new of on or our quality since taste "
    "the to trust we with you your est estd no net wt ml mg gm kg mfg mrp r tm "
    "co company corp corporation enterprise enterprises foundation group inc india indian industries industry "
    "international limited llp ltd private pvt services solution solutions store trading "
    "beauty care cosmetics fashion food foods gold hair health home house jewellers lubricant lubricants masala natural oil "
    "organic plus power premium product products professional pure purity serum skin smart tea water world".split()
)


def joined(lines: list[str]) -> list[str]:
    """Some readers return a line word by word. Put runs of single words back together."""
    out: list[list[str]] = []
    run = False
    for line in lines:
        single = len(line.split()) == 1 and len(key(line)) > 1
        if single and run:
            out[-1].append(line)
        elif line.strip():
            out.append([line])
        run = single
    return [" ".join(words) for words in out]


def is_brandlike(line: str) -> bool:
    words = re.findall(r"[^\W\d_]+", line.casefold())
    return len(key(line)) > 2 and any(len(w) > 1 and w not in COMMON for w in words) and "www" not in words


def second_lines(answers: list[dict]) -> list[str]:
    mains = {key(a[field]) for a in answers for field in ("name", "latin")}
    if mains <= {""}:
        return []
    return [n for a in answers for n in [n for n in joined(a["all_text"]) if key(n) not in mains and is_brandlike(n)][:1]]


def indian_lines(answer: str) -> tuple[list[str], list[str]]:
    """(lines in Indian letters, other lines) from the Indian-script reader, without its table markup."""
    lines = [re.sub(r"\b(\S.*?)( \1)+$", r"\1", " ".join(line.split())) for line in re.sub(r"<[^<>]*(>|$)", "\n", answer).splitlines()]
    # letters of two Indian scripts in one line mean the reader was guessing
    indian = [n for n in lines if script(n) and len({(ord(c) - 0x900) // 0x80 for c in n if 0x900 <= ord(c) < 0xD80} - {0}) < 2 and key(n)]
    return indian, [n for n in lines if key(n) and n not in indian]


def combine(answers: list, spare: list = ()) -> dict:
    """answers: one item per reader; a dict from a vision model, a string from a text reader, None if it failed.
    spare: answers from further vision models, used only when the main ones disagree."""
    found: dict[str, dict] = {}

    def add(text: str, role: str, confidence: float) -> None:
        k = key(text or "")
        if not k:
            return
        old = found.get(k)
        if old is None:
            found[k] = {"text": text.strip(), "role": role, "confidence": confidence}
        elif (RANK[role], -confidence) < (RANK[old["role"]], -old["confidence"]):
            old.update(role=role, confidence=confidence)

    seen = [a for a in answers if isinstance(a, dict)]
    mains = [{key(a["name"]), key(a["latin"])} - {""} for a in seen]
    agree = len(mains) > 1 and bool(set.intersection(*mains))
    indian, rest = [], []
    for answer in answers:
        if isinstance(answer, str):
            lines, others = indian_lines(answer)
            indian += lines
            rest += others
    if 1 < len(indian) <= 3:
        indian.insert(0, " ".join(indian))
    leads = script(" ".join(indian)) not in (None, "Devanagari")
    for answer in seen:
        for text in (answer["name"], answer["latin"]):
            shared = sum(key(text) in m for m in mains)
            add(text, "main", 0.95 if shared > 1 else 0.3 if leads and not agree else 0.6)
    if len(seen) > 1 and not agree:
        for answer in spare:
            for text in (answer["name"], answer["latin"]) if answer else ():
                add(text, "main", 0.3)
    for line in indian:
        add(line, "indic", 0.6)
        add(in_english(line), "indic", 0.5)
    for text in second_lines(seen):
        add(text, "second", 0.5)
    for answer in seen:
        for text in answer["all_text"] + joined(answer["all_text"]):
            add(text, "other", 0.4)
    for line in rest:
        add(line, "other", 0.4)

    rank = {**RANK, "indic": -1} if leads else RANK
    names = sorted(found.values(), key=lambda n: (rank[n["role"]], -n["confidence"]))
    return {
        "names": [n["text"] for n in names],
        "confidence": [n["confidence"] for n in names],
        "role": [n["role"] for n in names],
        "agree": agree,
        "status": "text" if names else "failed" if not answers or None in answers else "no_text",
    }


def by_mark(files: list[str], wanted: str) -> dict[str, list]:
    answers: dict[str, list] = {}
    for file in files:
        with open(file, encoding="utf-8") as f:
            for row in map(json.loads, f):
                if row["set"] == wanted:
                    answers.setdefault(row["id"], []).append(row["out"])
    return answers


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("set")
    parser.add_argument("readers", nargs="+")
    parser.add_argument("--if-unsure", nargs="+", default=[], metavar="READER")
    a = parser.parse_args()
    answers, spare = by_mark(a.readers, a.set), by_mark(a.if_unsure, a.set)
    with open(a.out, "w", encoding="utf-8") as f:
        for mark, given in answers.items():
            f.write(json.dumps({"id": mark, **combine(given, spare.get(mark, []))}, ensure_ascii=False) + "\n")
    print(a.set, len(answers))


if __name__ == "__main__":
    main()
