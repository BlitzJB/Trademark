"""Build evaluation suites from public data. Run from the repository root:

    python -m evals.build_suites cmad  DATA_DIR SUITES_DIR
    python -m evals.build_suites ttab  DATA_DIR SUITES_DIR
    python -m evals.build_suites india ISSUE_DIR SUITES_DIR

cmad and ttab are downloaded to DATA_DIR if missing, and checked against the
hashes the published results were made with. india reads one journal issue saved
by journal_export.py, in the layout publication_layout.py reads.

cmad   Brazil's trademark office (INPI): applications refused in Aug-Oct 2023
       under article 124 XIX, each with the registered marks the examiner cited
       as conflicting. CC BY 4.0, https://doi.org/10.5281/zenodo.10608109
ttab   US Trademark Trial and Appeal Board: was a likelihood of confusion found?
       CC0, https://huggingface.co/datasets/kevintheo-ai/ttab-2d-confusion
india  Unlabelled. Measures how much a matcher would flag in a real week.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from .suite import Mark, Pair, Suite

ZENODO = "https://zenodo.org/api/records/10608109/files/{}/content"
HF = "https://huggingface.co/datasets/kevintheo-ai/ttab-2d-confusion/resolve/main/items/{}"
DOWNLOADS = {
    "cmad": {
        "data.csv": (ZENODO, "8ae3aee425e9c260dabadc00c7035b215a5e792e59d19ea85750e5215ccb5ade"),
        "imgs.rar": (ZENODO, "c8d620c8b0692de64de31b10a4519b8db190862fac92901fba3e6a7d513f6bf8"),
    },
    "ttab": {
        "train.jsonl": (HF, "2dc5600b6b782f342dbef6a034ce4f60374baa91f6f7b729ab747aa2942deae9"),
        "dev.jsonl": (HF, "92a890559e82c0ba726e0d642c612ef87b6b5fd252c1a72e8b05b7d88cfee339"),
        "test.jsonl": (HF, "30a6064c390da6e01139455b8163a3669c0f00ccea0ad919d7f3d81ffca3caa7"),
    },
}


def fetch(source, data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in DOWNLOADS[source].items():
        path = data_dir / name
        if not path.exists():
            print("downloading", name, flush=True)
            part = path.with_suffix(path.suffix + ".part")
            with urllib.request.urlopen(url.format(name)) as response, open(part, "wb") as out:
                shutil.copyfileobj(response, out)
            part.rename(path)
        with open(path, "rb") as data:
            actual = hashlib.file_digest(data, "sha256").hexdigest()
        if actual != expected:
            raise SystemExit(f"{path} is not the version these suites were built from (sha256 {actual})")


def build_cmad(data_dir, out):
    fetch("cmad", data_dir)
    images = out / "images"
    if not images.exists():
        # bsdtar (libarchive-tools on Debian/Ubuntu) reads RAR.
        unpacked = out / "unpacked"
        unpacked.mkdir(parents=True, exist_ok=True)
        subprocess.run(["bsdtar", "-xf", data_dir / "imgs.rar", "-C", unpacked], check=True)
        (unpacked / "imgs").rename(images)
        unpacked.rmdir()
    # Most images in the published archive are cut to the left 68 of their 220
    # pixels. A cut logo would make any image matcher look worse than it is.
    available = set()
    for path in images.iterdir():
        with Image.open(path) as image:
            if image.size == (220, 220):
                available.add(path.stem)
    print(f"{len(available)} logos are whole; the others are left out")

    def mark(row, side):
        number = row[f"Process number {side}"]
        nice = re.search(r"\)\s*(\d+)", row[f"Nice classification {side}"])
        return Mark(
            id=("app-" if side == "RM" else "reg-") + number,
            text=row[f"Name {side}"].strip() or None,
            image=f"images/{number}.png" if number in available else None,
            classes=[int(nice.group(1))] if nice else [],
            source="cmad", source_ref=number)

    marks, pairs, seen = {}, [], set()
    with open(data_dir / "data.csv", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file, delimiter=";"):
            app, reg = mark(row, "RM"), mark(row, "TM")
            if (reg.id, app.id) in seen:
                continue
            seen.add((reg.id, app.id))
            marks[app.id], marks[reg.id] = app, reg
            kinds = ["word" if row[f"Presentation {s}"] == "Nominativa" else "logo" for s in ("TM", "RM")]
            pairs.append(Pair(reg.id, app.id, 1, " vs ".join(kinds)))
    return Suite("cmad", marks, pairs)


# TTAB marks come as free text: "NAME" (stylised) and design [goods] ...
GOODS_RE = re.compile(r"\[[^\]]*(\]|$)")
QUOTED_RE = re.compile(r'^[^"“”]{0,40}["“]([^"“”]+)["”]')
NOISE_RE = re.compile(
    r"\([^)]*(disclaim|styli[sz]ed|design|standard character|typed|block letter|form)[^)]*\)?"
    r"|\s+(and|&|with|plus)\s+(\w+\s+)?(design|logo)\b.*|\s+for(\s+[a-z].*|\s*$)|\s+in styli[sz]ed.*", re.I | re.S)
SEVERAL_RE = re.compile(r"\b(\d+|two|three|four|five|several|multiple)\s+(\w+\s+){0,2}(registrations|marks)\b"
                        r"|\bboth for\b|\bother marks\b", re.I)
UNNAMED_RE = re.compile(r"^\W*configuration of\b|^configuration\b|\bdesign$")


def ttab_name(text):
    """The mark's name, or None if the entry names several marks or none."""
    # Goods are bracketed; the mark comes before them.
    head = GOODS_RE.sub("\n", text).strip()
    if SEVERAL_RE.search(text):
        return None
    quoted = QUOTED_RE.match(head)
    name = quoted.group(1) if quoted else NOISE_RE.sub("", head.split("\n")[0])
    name = re.sub(r"\s+", " ", name).strip(" .,;:\"“”")
    # What is left of "Rabbit head design" describes a picture.
    return name if 0 < len(name) <= 80 and not UNNAMED_RE.search(name) else None


def build_ttab(data_dir, out):
    fetch("ttab", data_dir)
    marks, pairs, skipped = {}, [], Counter()
    for split in ("train", "dev", "test"):
        for line in open(data_dir / f"{split}.jsonl", encoding="utf-8"):
            row = json.loads(line)
            # In an appeal mark_a is the application and mark_b the cited
            # registration. Oppositions and cancellations do not say which
            # side is which, so mark_b is taken as the client throughout.
            app, reg = ttab_name(row["mark_a"]), ttab_name(row["mark_b"])
            if not app or not reg:
                skipped["no single name"] += 1
                continue
            for side, name, raw in (("app", app, row["mark_a"]), ("reg", reg, row["mark_b"])):
                goods = " ".join(re.findall(r"\[([^\]]*)", raw))
                classes = sorted({int(c) for c in re.findall(r"\bCl(?:ass(?:es)?|s?\.)\s*(\d{1,2})\b", raw)
                                  if 1 <= int(c) <= 45})
                marks[f"{side}-{row['id']}"] = Mark(f"{side}-{row['id']}", name, None, classes, goods or None,
                                                  "ttab", row["document"])
            pairs.append(Pair(f"reg-{row['id']}", f"app-{row['id']}", int(row["label"] == "YES"),
                              {"EXA": "appeal", "OPP": "opposition", "CAN": "cancellation"}[row["proceeding"]]))
    print("skipped", dict(skipped))
    return Suite("ttab", marks, pairs)


def _read_journal(task):
    import pymupdf
    from publication_layout import find_mark_image, iter_applications
    path, images = task
    marks = []
    with pymupdf.open(path) as doc:
        for record, pages in iter_applications(doc):
            number = record["application_number"]
            image, xref = None, find_mark_image(pages)
            if xref:
                pixmap = pymupdf.Pixmap(doc, xref)
                if pixmap.colorspace is None or pixmap.colorspace.n != 3:
                    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap)
                image = f"images/{number}.png"
                pixmap.save(images / f"{number}.png")
            classes = [int(c) for c in record["class"].split(",") if c.isdigit() and 1 <= int(c) <= 45]
            # The last application of an issue runs into the corrigenda.
            name = (record["mark_text"] or "").split("CORRIGENDA")[0].strip() or None
            marks.append(Mark(number, name, image, classes, record["goods_services"],
                              "india-journal", number))
    return marks


def build_india(issue_dir, out):
    images = out / "images"
    images.mkdir(parents=True, exist_ok=True)
    marks = {}
    paths = sorted(issue_dir.glob("*.pdf"))
    with ProcessPoolExecutor() as pool:
        for path, found in zip(paths, pool.map(_read_journal, [(p, images) for p in paths])):
            print(f"{path.name}: {len(found)} applications", flush=True)
            marks.update((m.id, m) for m in found)
    return Suite(out.name, marks, [])


def main():
    parser = argparse.ArgumentParser(description="Build evaluation suites from public data.")
    parser.add_argument("source", choices=["cmad", "ttab", "india"])
    parser.add_argument("data", type=Path)
    parser.add_argument("suites", type=Path)
    args = parser.parse_args()
    name = f"india-{args.data.resolve().name}" if args.source == "india" else args.source
    out = args.suites / name
    suite = {"cmad": build_cmad, "ttab": build_ttab, "india": build_india}[args.source](args.data, out)
    suite.validate().save(out)
    print(f"{name}: {len(suite.marks)} marks, {len(suite.pairs)} pairs")


if __name__ == "__main__":
    main()
