"""The harness's data format: a folder with marks.jsonl, pairs.jsonl and images.

marks.jsonl, one mark per line:
    id, text (or null), image (path relative to the folder, or null),
    classes ([int], empty if unknown), goods, source, source_ref
pairs.jsonl, one labelled pair per line:
    client_id, application_id, label (1 conflict, 0 not a conflict), category

Marks named as a client_id form the clients' portfolio. Every other mark is in
the pool of incoming applications. A suite with no pairs is a plain pool.

A pair that is not listed is unlabelled, not a known non-conflict.
"""
import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Mark:
    id: str
    text: str | None = None
    image: str | None = None
    classes: list[int] = field(default_factory=list)
    goods: str | None = None
    source: str = ""
    source_ref: str = ""
    # Set by Suite.load, and never saved.
    image_path: Path | None = None


@dataclass
class Pair:
    client_id: str
    application_id: str
    label: int = 1
    category: str = ""


@dataclass
class Suite:
    name: str
    marks: dict[str, Mark]
    pairs: list[Pair]
    root: Path | None = None

    @property
    def clients(self):
        return [self.marks[i] for i in dict.fromkeys(p.client_id for p in self.pairs)]

    @property
    def applications(self):
        clients = {p.client_id for p in self.pairs}
        return [m for m in self.marks.values() if m.id not in clients]

    def validate(self):
        clients = {p.client_id for p in self.pairs}
        seen = set()
        for pair in self.pairs:
            for mark_id in (pair.client_id, pair.application_id):
                if mark_id not in self.marks:
                    raise ValueError(f"{self.name}: pair names unknown mark {mark_id}")
            if pair.application_id in clients:
                raise ValueError(f"{self.name}: {pair.application_id} is both a client mark and an application")
            if pair.label not in (0, 1):
                raise ValueError(f"{self.name}: label must be 0 or 1, not {pair.label!r}")
            key = (pair.client_id, pair.application_id)
            if key in seen:
                raise ValueError(f"{self.name}: duplicate pair {key}")
            seen.add(key)
        return self

    def save(self, root):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        _write(root / "marks.jsonl", (_without_path(m) for m in self.marks.values()))
        _write(root / "pairs.jsonl", (asdict(p) for p in self.pairs))

    @classmethod
    def load(cls, root):
        root = Path(root)
        marks = [Mark(**_only(Mark, row)) for row in _read(root / "marks.jsonl")]
        for mark in marks:
            mark.image_path = root / mark.image if mark.image else None
        by_id = {m.id: m for m in marks}
        if len(by_id) != len(marks):
            raise ValueError(f"{root}: duplicate mark ids")
        pairs_file = root / "pairs.jsonl"
        pairs = [Pair(**_only(Pair, row)) for row in _read(pairs_file)] if pairs_file.exists() else []
        return cls(root.name, by_id, pairs, root).validate()

    def split(self, dev_share=0.3):
        """Split into (dev, test) so that no mark, or name, is on both sides.

        Marks joined by a labelled pair, or sharing a name, stay together.
        The side depends only on the group's content, so it is stable between
        runs. Marks in no pair go to a side on their own.
        """
        groups = self.groups()
        side = {mark_id: _hash(group) < dev_share for mark_id, group in groups.items()}
        parts = []
        for name, wanted in (("dev", True), ("test", False)):
            marks = {i: m for i, m in self.marks.items() if side[i] == wanted}
            pairs = [p for p in self.pairs if side[p.client_id] == wanted]
            parts.append(Suite(f"{self.name}/{name}", marks, pairs, self.root))
        return parts

    def groups(self):
        """Mark id -> an id shared by every mark connected to it."""
        parent = {i: i for i in self.marks}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def join(a, b):
            a, b = sorted((find(a), find(b)))
            parent[b] = a

        for pair in self.pairs:
            join(pair.client_id, pair.application_id)
        by_name = {}
        for mark in self.marks.values():
            name = "".join((mark.text or "").casefold().split())
            if name:
                join(mark.id, by_name.setdefault(name, mark.id))
        return {i: find(i) for i in self.marks}


def _hash(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) / 2**32


def _without_path(mark):
    row = asdict(mark)
    del row["image_path"]
    return row


def _only(cls, row):
    return {k: v for k, v in row.items() if k in cls.__dataclass_fields__}


def _read(path):
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def _write(path, rows):
    with open(path, "w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
