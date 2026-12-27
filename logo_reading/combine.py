"""Join the raw answers of several readers into one line per logo.

    python -m logo_reading.combine OUT_JSONL SET readers/q8vl.jsonl readers/q35_9b.jsonl [readers/bodhan.jsonl]

Each output line has: id, names (best first), confidence and role for each name,
agree (both vision models read the same main name) and status. Roles:

    main   the brand name as a vision model read it, or its spelling in English letters
    indic  a line read by the Indian-script reader (only used where the logo has such script)
    other  any other words on the logo: taglines, company names, pack text
"""

import json
import sys

from logo_reading.reader import key

RANK = {"main": 0, "indic": 1, "other": 2}


def combine(answers: list) -> dict:
    """answers: one item per reader; a dict from a vision model, a string from a text reader, None if it failed."""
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

    mains = [{key(a["name"]), key(a["latin"])} - {""} for a in answers if isinstance(a, dict)]
    agree = len(mains) > 1 and bool(set.intersection(*mains))
    for answer in answers:
        if isinstance(answer, dict):
            for text in (answer["name"], answer["latin"]):
                shared = sum(key(text) in m for m in mains)
                add(text, "main", 0.95 if shared > 1 else 0.6)
            for text in answer["all_text"]:
                add(text, "other", 0.4)
        elif isinstance(answer, str):
            for line in answer.splitlines():
                add(line, "indic", 0.6)
    names = sorted(found.values(), key=lambda n: (RANK[n["role"]], -n["confidence"]))
    read = any(a is not None for a in answers)
    return {
        "names": [n["text"] for n in names],
        "confidence": [n["confidence"] for n in names],
        "role": [n["role"] for n in names],
        "agree": agree,
        "status": "text" if names else "no_text" if read else "failed",
    }


def main(out: str, wanted: str, *files: str) -> None:
    answers: dict[str, list] = {}
    for file in files:
        for row in map(json.loads, open(file, encoding="utf-8")):
            if row["set"] == wanted:
                answers.setdefault(row["id"], []).append(row["out"])
    with open(out, "w", encoding="utf-8") as f:
        for mark, given in answers.items():
            f.write(json.dumps({"id": mark, **combine(given)}, ensure_ascii=False) + "\n")
    print(wanted, len(answers))


if __name__ == "__main__":
    main(*sys.argv[1:])
