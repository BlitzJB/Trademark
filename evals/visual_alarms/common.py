"""Places and small helpers. Everything is read from and written to one work folder:

    WORK/store/img/<key>.png    every picture, at most 512 px     WORK/store/index.json
    WORK/store/lettering.json   where the words are in each picture
    WORK/vec/*.npz              vectors made on the GPU           WORK/sc/*.pkl   normalised scores
"""
import functools
import hashlib
import json
import os
from pathlib import Path

WORK = Path(os.environ.get("VISUAL_WORK", "visual-work"))
CORPUS = Path(os.environ.get("FAILURE_CORPUS", "/mnt/project-files/eval/failure-corpus"))
SUITES = Path(os.environ.get("EVAL_SUITES", "/mnt/project-files/eval/suites"))
SOURCES = {"open": CORPUS / "open", "held": CORPUS / "heldout", "w1": SUITES / "india-2291",
           "w2": SUITES / "india-2292", "cmad": SUITES / "cmad"}
SCRIPTS = [(0x900, 0x97F, "Devanagari"), (0x980, 0x9FF, "Bengali"), (0xA00, 0xA7F, "Gurmukhi"), (0xA80, 0xAFF, "Gujarati"),
           (0xB00, 0xB7F, "Oriya"), (0xB80, 0xBFF, "Tamil"), (0xC00, 0xC7F, "Telugu"), (0xC80, 0xCFF, "Kannada"), (0xD00, 0xD7F, "Malayalam")]


def jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load(name):
    return json.loads((WORK / name).read_text(encoding="utf-8"))


def save(name, value):
    path = WORK / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def key(source, mark_id):
    return f"{source}__{mark_id}".replace("/", "_")


def old(name, empty):
    """What an earlier run saved, so that new marks can be added without redoing the rest."""
    return load(name) if (WORK / name).exists() else empty


@functools.lru_cache(None)
def fingerprint(*paths):
    """A short hash of what these files hold, so a saved result is only reused for the very same input."""
    h = hashlib.blake2b(digest_size=8)
    for path in paths:
        h.update(Path(path).name.encode())
        with open(path, "rb") as f:
            while block := f.read(1 << 22):
                h.update(block)
    return h.hexdigest()


def model_files(model):
    """Everything saved for one model: its vectors for each kind of look, and for typed names."""
    return sorted(p for kind in ("", "_plain", "_figures", "_windows", "_text") if (p := WORK / f"vec/{model}{kind}.npz").exists())
