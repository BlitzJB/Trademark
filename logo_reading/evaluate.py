"""Score a logo reader on the checked logos.

    python -m logo_reading.evaluate CHECKED_CSV SUITES_FOLDER MODELS_FOLDER OUT_JSONL

A name counts as "exact" when some reading contains it, ignoring case, spaces
and punctuation, and as "close" when at least 80% of the letters agree. Close is
often enough for name matching, which tolerates small spelling differences.
"""

import csv
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from rapidfuzz.distance import Levenshtein

from logo_reading.reader import LogoReader, key

_reader = None


def closeness(name: str, readings: list[str]) -> float:
    """1.0 if a reading, or two neighbouring readings together, contain the name."""
    wanted, best = key(name), 0.0
    keys = [key(r) for r in readings]
    for text in keys + [a + b for a in keys for b in keys if a is not b]:
        if text and wanted in text:
            return 1.0
        best = max(best, Levenshtein.normalized_similarity(wanted, text))
    return best


def _start(models: str) -> None:
    global _reader
    _reader = LogoReader(models, threads=1)


def _read(path: str) -> dict:
    return _reader.read(path).as_dict()


def main(checked: str, suites: str, models: str, out: str) -> None:
    rows = list(csv.DictReader(open(checked, encoding="utf-8-sig")))
    paths = [str(Path(suites) / row["image"]) for row in rows]
    with ProcessPoolExecutor(4, initializer=_start, initargs=(models,)) as pool:
        results = list(pool.map(_read, paths))
    tally = defaultdict(list)
    with open(out, "w", encoding="utf-8") as f:
        for row, result in zip(rows, results):
            accepted = [n for n in row["name"].split(";") if n]
            score = max((closeness(n, result["names"]) for n in accepted), default=None)
            f.write(json.dumps({"application": row["application"], "closeness": score, **result}, ensure_ascii=False) + "\n")
            if result["status"] == "failed":
                tally[row["group"], "failed"].append(1)
            if score is not None:
                tally[row["group"], "name"].append(score)
    for (group, kind), scores in sorted(tally.items()):
        if kind == "failed":
            print(f"{group}: {len(scores)} logos could not be read at all")
        else:
            exact, close = sum(s >= 1 for s in scores), sum(s >= 0.8 for s in scores)
            print(f"{group}: {len(scores)} names, exact {exact / len(scores):.0%}, close {close / len(scores):.0%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
