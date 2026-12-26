"""How related two marks' goods and services are, on a 0-1 scale.

The score ranks matches. It must not be used to drop them: real conflicts
exist between goods that look unrelated.
"""
import json
from pathlib import Path

import numpy as np

from .text import goods_items, split_by_class, valid_classes

DATA = Path(__file__).parent / "data"
MODEL = "minishlab/potion-base-32M"
NO_EVIDENCE = 0.5


def load_class_matrix(path=DATA / "class_relations.json"):
    """Return a 46 x 46 matrix of class relatedness, indexed by class number.

    Same class is 1. Different classes score up to 0.9, averaging three
    sources: the UK cross-search list, the US coordinated classes, and how
    often Indian applicants file in both classes (counted twice, as it is the
    only graded source and the only Indian one).
    """
    data = json.loads(Path(path).read_text())
    listed = {name: np.zeros((46, 46)) for name in ("uk", "us")}
    for name, matrix in listed.items():
        for source, targets in data[name].items():
            for target in targets:
                # Either office's list may name the pair from one side only.
                matrix[int(source), target] = matrix[target, int(source)] = 1
    matrix = listed["uk"] + listed["us"] + 2 * np.array(data["india_cofiling"])
    matrix *= 0.9 / 4
    np.fill_diagonal(matrix, 1)
    return matrix


def _load_encoder(model):
    from model2vec import StaticModel

    return StaticModel.from_pretrained(model).encode


class GoodsRelatedness:
    """Scores client marks against applications.

    A mark is any object with `classes` (Nice class numbers) and `goods`
    (text). Both are optional. `encode` turns a list of strings into an array
    of vectors, and defaults to a small model downloaded on first use.
    """

    def __init__(self, model=MODEL, encode=None, calibration=None):
        self._encode = encode or _load_encoder(model)
        self._class_matrix = load_class_matrix()
        if calibration is None:
            calibration = json.loads((DATA / "calibration.json").read_text())
        self._calibration = calibration

    def scores(self, clients, applications):
        """Return a clients x applications array; higher is more related.

        Where neither goods nor classes can be compared the score is 0.5,
        so a gap in the data never pushes a match down the list.
        """
        class_scores = self.class_scores(clients, applications)
        goods_scores = self.goods_scores(clients, applications)
        has_class, has_goods = ~np.isnan(class_scores), ~np.isnan(goods_scores)

        result = np.full(class_scores.shape, NO_EVIDENCE)
        for name, where in (
            ("class", has_class & ~has_goods),
            ("goods", has_goods & ~has_class),
            ("both", has_class & has_goods),
        ):
            fit = self._calibration[name]
            logit = (
                fit["intercept"]
                + fit.get("class", 0) * np.nan_to_num(class_scores)
                + fit.get("goods", 0) * np.nan_to_num(goods_scores)
            )
            result[where] = (1 / (1 + np.exp(-logit)))[where]
        return result

    def class_scores(self, clients, applications):
        """Best class relation for each pair; NaN if either has no Nice class."""
        rows = [valid_classes(mark.classes) for mark in clients]
        columns = [valid_classes(mark.classes) for mark in applications]
        # Few distinct class sets exist, so score each combination once.
        row_sets, column_sets = list(dict.fromkeys(rows)), list(dict.fromkeys(columns))
        table = np.full((len(row_sets), len(column_sets)), np.nan)
        for i, a in enumerate(row_sets):
            for j, b in enumerate(column_sets):
                if a and b:
                    table[i, j] = self._class_matrix[np.ix_(sorted(a), sorted(b))].max()
        row_index = {classes: i for i, classes in enumerate(row_sets)}
        column_index = {classes: j for j, classes in enumerate(column_sets)}
        return table[
            np.ix_([row_index[c] for c in rows], [column_index[c] for c in columns])
        ]

    def goods_scores(self, clients, applications):
        """Cosine similarity of goods text; NaN if either has none.

        A multi-class filing is compared class by class and the best pair
        counts, so one related class is not diluted by the others.
        """
        row_vectors, row_starts, row_has = self._embed(clients)
        column_vectors, column_starts, column_has = self._embed(applications)
        result = np.full((len(clients), len(applications)), np.nan)
        if row_has.any() and column_has.any():
            similarity = row_vectors @ column_vectors.T
            similarity = np.maximum.reduceat(similarity, row_starts, axis=0)
            similarity = np.maximum.reduceat(similarity, column_starts, axis=1)
            result[np.ix_(row_has, column_has)] = similarity
        return result

    def _embed(self, marks):
        """Return (part vectors, first part of each mark, which marks have goods)."""
        parts, starts, has_goods = [], [], []
        for mark in marks:
            own = [items for text in split_by_class(mark.goods) if (items := goods_items(text))]
            has_goods.append(bool(own))
            if own:
                starts.append(len(parts))
                parts.extend(own)
        has_goods = np.array(has_goods, dtype=bool)
        if not parts:
            return np.empty((0, 0)), starts, has_goods

        index = {item: i for i, item in enumerate(dict.fromkeys(i for p in parts for i in p))}
        items = _unit(np.asarray(self._encode(list(index)), dtype=np.float32))
        vectors = np.stack([items[[index[item] for item in part]].mean(axis=0) for part in parts])
        return _unit(vectors), starts, has_goods


def combine(mark_scores, relatedness, weight=0.5):
    """Add goods relatedness to a name or logo score (0-1) for ranking.

    It is added, not multiplied, so a pair one signal misses can still rank on
    the other. A pair the name or logo matcher could not score (NaN) stays NaN.
    """
    return np.asarray(mark_scores) + weight * np.asarray(relatedness)


def _unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
