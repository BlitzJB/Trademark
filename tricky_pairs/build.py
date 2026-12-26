"""Build a test set of generated lookalikes hidden among real applications.

    python -m tricky_pairs.build CLIENTS_DIR POOL_DIR OUT_DIR

CLIENTS_DIR and POOL_DIR each hold a marks.jsonl, and usually images/, of real
journal marks. Clients are picked from the first; every mark in the second is
kept as an ordinary application the lookalikes have to be found among. See
README.md for the output format and what the labels mean.
"""
import argparse
import csv
import json
import random
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

from tricky_pairs.logos import (LOGO_CHANGES, change_logo, load, name_logo, on_square, one_colour_of,
                                usable_seed)
from tricky_pairs.names import GENERIC, NAME_CHANGES, change_name, core, key, words

HANDWRITTEN = Path(__file__).parent / "data" / "handwritten_names.tsv"
HANDWRITTEN_DIFFICULTY = {"name/script": 3, "name/meaning": 3}


def read_marks(folder):
    with open(folder / "marks.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def pair_rng(seed, *parts):
    """A generator that depends only on the pair, so sets grow without reshuffling."""
    return random.Random("|".join(map(str, (seed, *parts))))


class Builder:
    def __init__(self, clients_dir, pool_dir, out_dir, seed, per_category):
        self.clients_dir, self.pool_dir, self.out = clients_dir, pool_dir, out_dir
        self.seed, self.per_category = seed, per_category
        self.marks, self.pairs, self.used = {}, [], Counter()
        (out_dir / "images").mkdir(parents=True, exist_ok=True)

    def add_client(self, mark):
        if mark["id"] not in self.marks:
            self.marks[mark["id"]] = dict(mark)
            if mark["image"]:
                self.copy_image(self.clients_dir, mark)

    def copy_image(self, folder, mark):
        shutil.copyfile(folder / mark["image"], self.out / "images" / Path(mark["image"]).name)
        self.marks[mark["id"]]["image"] = f"images/{Path(mark['image']).name}"

    def add_pair(self, client, category, difficulty, text=None, image=None, label=1, steps=None,
                 application=None):
        """Record a pair, with a new synthetic application unless a real one is given."""
        self.add_client(client)
        if application is None:
            application = f"syn-{client['id']}-{category.replace('/', '-')}"
            if application in self.marks:
                application += f"-{sum(p['client_id'] == client['id'] for p in self.pairs)}"
            path = None
            if image is not None:
                path = f"images/{application}.jpg"
                image.save(self.out / path, quality=88)
            self.marks[application] = {
                "id": application, "text": text, "image": path, "classes": client["classes"],
                "goods": client["goods"], "source": "synthetic", "source_ref": client["id"]}
        self.pairs.append({
            "client_id": client["id"], "application_id": application, "label": label,
            "category": category, "difficulty": difficulty, "synthetic": True,
            "transform": {"seed": self.seed, **(steps or {})}})
        self.used[client["id"]] += 1

    def least_used(self, candidates, category):
        """Candidates in an order that spreads the pairs over as many clients as possible."""
        rng = pair_rng(self.seed, category)
        return sorted(candidates, key=lambda m: (self.used[m["id"]], rng.random()))

    def names(self, clients):
        for category, (_, difficulty) in NAME_CHANGES.items():
            made = 0
            for client in self.least_used(clients, category):
                new = change_name(category, client["text"], pair_rng(self.seed, category, client["id"]))
                if new:
                    self.add_pair(client, category, difficulty, text=new,
                                  steps={"from": client["text"], "to": new})
                    made += 1
                if made == self.per_category:
                    break

    def handwritten(self, marks):
        by_number = {m["source_ref"]: m for m in marks}
        with open(HANDWRITTEN, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                client = by_number.get(row["application"])
                if not client or client["text"] != row["mark"]:
                    print(f"skipped handwritten pair, seed not found: {row['application']} {row['mark']}")
                    continue
                self.add_pair(client, row["category"], HANDWRITTEN_DIFFICULTY[row["category"]],
                              text=row["lookalike"], steps={"from": row["mark"], "to": row["lookalike"]})

    def names_inside_logos(self, clients):
        """Applications filed as a picture, with no name text, that show the client's name."""
        clients = [c for c in clients if len(c["text"]) <= 24 and c["text"].isascii()]
        for category, difficulty, change in (("cross/same-name-in-logo", 2, None),
                                             ("cross/similar-name-in-logo", 3, "name/same-sound")):
            made = 0
            for client in self.least_used(clients, category):
                rng = pair_rng(self.seed, category, client["id"])
                text = change_name(change, client["text"], rng) if change else client["text"]
                if text:
                    self.add_pair(client, category, difficulty, image=name_logo(text, rng),
                                  steps={"from": client["text"], "to": text})
                    made += 1
                if made == self.per_category:
                    break

    def logos(self, clients, other_names):
        for category, (_, difficulty) in LOGO_CHANGES.items():
            made = 0
            for client in self.least_used(clients, category):
                rng = pair_rng(self.seed, category, client["id"])
                options = {"name": rng.choice(other_names)} if category == "logo/other-name" else {}
                image = change_logo(category, load(self.clients_dir / client["image"]), rng, **options)
                if image:
                    self.add_pair(client, category, difficulty, image=image, steps=options)
                    made += 1
                if made == self.per_category:
                    break

    def hard_negatives(self, name_clients, logo_clients, pool, pool_logos):
        """Pairs that look alike for a reason that should not count."""
        category = "negative/shared-generic-word"
        made = 0
        by_word = {}
        for mark in pool:
            for word in {w.lower() for w in words(mark["text"] or "")} & GENERIC - {"and", "of", "on", "the", "for", "with"}:
                by_word.setdefault(word, []).append(mark)
        for client in self.least_used(name_clients, category):
            rng = pair_rng(self.seed, category, client["id"])
            shared = [w.lower() for w in words(client["text"]) if w.lower() in by_word]
            options = [m for w in shared for m in by_word[w] if core(m["text"]) and SequenceMatcher(
                None, key(core(m["text"])), key(core(client["text"]))).ratio() < 0.35]
            if options:
                self.add_pair(client, category, 2, application=rng.choice(options)["id"], label=0)
                made += 1
            if made == self.per_category:
                break

        category = "negative/other-logo-same-colour"
        for client in self.least_used(logo_clients, category)[:self.per_category]:
            rng = pair_rng(self.seed, category, client["id"])
            other = rng.choice(pool_logos)
            image = one_colour_of(load(self.pool_dir / other["image"]), load(self.clients_dir / client["image"]))
            self.add_pair(client, category, 1, image=image, label=0, steps={"artwork_of": other["id"]})

    def write(self):
        for name, rows in (("marks", self.marks.values()), ("pairs", self.pairs)):
            with open(self.out / f"{name}.jsonl", "w", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")


def name_seeds(marks):
    """Short Latin-letter names with a distinctive word, each name once."""
    seeds = {}
    for mark in marks:
        text = mark["text"]
        if (text and not mark["image"] and mark["classes"] and text.isascii() and len(text) <= 30
                and len(words(text)) <= 3 and len(core(text) or "") >= 5):
            seeds.setdefault(key(text), mark)
    return list(seeds.values())


def _fingerprint(image):
    small = on_square(image, 9).convert("L").resize((9, 8))
    pixels = small.tobytes()
    return tuple(pixels[r * 9 + c] < pixels[r * 9 + c + 1] for r in range(8) for c in range(8))


def logo_seeds(marks, folder, wanted, rng):
    """Clear logos filed without name text, each logo once."""
    marks = [m for m in marks if m["image"] and not m["text"] and m["classes"]]
    rng.shuffle(marks)
    seeds = {}
    for mark in marks:
        image = load(folder / mark["image"])
        if usable_seed(image):
            seeds.setdefault(_fingerprint(image), mark)
        if len(seeds) == wanted:
            break
    return list(seeds.values())


def build(clients_dir, pool_dir, out_dir, seed=1, per_category=150, name_clients=500, logo_clients=400):
    clients, pool = read_marks(clients_dir), read_marks(pool_dir)
    clients_ids = {m["id"] for m in clients}
    pool = [m for m in pool if m["id"] not in clients_ids]
    names = name_seeds(clients)
    pair_rng(seed, "names").shuffle(names)
    # Keep the marks that rarer changes need, then fill up with the rest.
    rare = [m for m in names if any(change_name(c, m["text"], pair_rng(seed, c, m["id"])) for c in
                                    ("name/indic-spelling", "name/shared-core"))][:name_clients // 2]
    rare_ids = {m["id"] for m in rare}
    names = (rare + [m for m in names if m["id"] not in rare_ids])[:name_clients]
    logos = logo_seeds(clients, clients_dir, logo_clients, pair_rng(seed, "logos"))
    pool_logos = logo_seeds(pool, pool_dir, 200, pair_rng(seed, "pool logos"))

    builder = Builder(clients_dir, pool_dir, out_dir, seed, per_category)
    for mark in pool:
        builder.marks[mark["id"]] = dict(mark)
    with ThreadPoolExecutor(16) as threads:
        list(threads.map(lambda m: builder.copy_image(pool_dir, m), [m for m in pool if m["image"]]))
    builder.names(names)
    builder.handwritten(clients)
    builder.names_inside_logos(names)
    builder.logos(logos, [m["text"] for m in names if len(m["text"]) <= 14])
    builder.hard_negatives(names, logos, pool, pool_logos)
    builder.write()
    return builder


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("clients", type=Path)
    parser.add_argument("pool", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--per-category", type=int, default=150)
    args = parser.parse_args()
    built = build(args.clients, args.pool, args.out, args.seed, args.per_category)
    for category, count in Counter(p["category"] for p in built.pairs).items():
        print(f"{count:5} {category}")
    print(f"{len(built.pairs)} pairs, {len({p['client_id'] for p in built.pairs})} clients, "
          f"{len(built.marks)} marks")


if __name__ == "__main__":
    main()
