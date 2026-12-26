"""Fit the calibration, or measure the scorer on public conflict decisions.

    python -m goods_relatedness.evaluate fit --ttab SUITE_DIR
    python -m goods_relatedness.evaluate report --ttab SUITE_DIR \
        --cmad data.csv --india SUITE_DIR

SUITE_DIR holds the eval harness's marks.jsonl and pairs.jsonl. US board cases
are split in half by case number: `fit` uses one half, `report` the other.
"""
import argparse
import csv
import json
import re
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .scorer import DATA, GoodsRelatedness, combine
from .text import valid_classes

SHARES = (0.05, 0.1, 0.2, 0.4)
DEPTHS = (1, 10, 50, 100, 300)


def read_jsonl(path):
    with path.open() as lines:
        return [json.loads(line) for line in lines]


def load_ttab(folder, fitting):
    """Return (clients, applications, position of each client's application).

    Only conflicts the board upheld become clients. Applications from every
    case in the same half are the pool.
    """
    marks = {m["id"]: SimpleNamespace(**m) for m in read_jsonl(folder / "marks.jsonl")}
    clients, pool, partner = [], [], []
    for pair in read_jsonl(folder / "pairs.jsonl"):
        case = pair["client_id"].split("-")[1]
        if (zlib.crc32(case.encode()) % 2 == 0) != fitting:
            continue
        if pair["label"] == 1:
            clients.append(marks[pair["client_id"]])
            partner.append(len(pool))
        pool.append(marks[pair["application_id"]])
    return clients, pool, np.array(partner)


def ranks(scores, partner):
    """How many applications rank above each client's true conflict.

    Ties count as ranking above it, so a scorer gains nothing from them.
    """
    own = scores[np.arange(len(partner)), partner][:, None]
    return (scores >= own).sum(axis=1) - 1


def fit(ttab):
    clients, pool, partner = load_ttab(ttab, fitting=True)
    scorer = GoodsRelatedness(calibration={})
    class_scores = scorer.class_scores(clients, pool)
    goods_scores = scorer.goods_scores(clients, pool)
    is_conflict = np.zeros(class_scores.shape, dtype=bool)
    is_conflict[np.arange(len(partner)), partner] = True

    calibration = {}
    for name, features in (
        ("class", {"class": class_scores}),
        ("goods", {"goods": goods_scores}),
        ("both", {"class": class_scores, "goods": goods_scores}),
    ):
        known = ~np.any([np.isnan(f) for f in features.values()], axis=0)
        x = np.stack([f[known] for f in features.values()], axis=1)
        weights = _logistic(x, is_conflict[known])
        calibration[name] = dict(zip(["intercept", *features], weights.round(3).tolist()))
    (DATA / "calibration.json").write_text(json.dumps(calibration, indent=2) + "\n")
    print(json.dumps(calibration, indent=2))


def _logistic(x, y):
    """Logistic regression with conflicts and other pairs weighted equally."""
    x = np.column_stack([np.ones(len(x)), x])
    sample = np.where(y, 0.5 / y.sum(), 0.5 / (~y).sum())
    weights = np.zeros(x.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-x @ weights))
        gradient = x.T @ (sample * (y - p)) - 1e-4 * weights
        hessian = (x * (sample * p * (1 - p))[:, None]).T @ x + 1e-4 * np.eye(len(weights))
        step = np.linalg.solve(hessian, gradient)
        weights += step
        if np.abs(step).max() < 1e-6:
            break
    return weights


def report_ttab(folder):
    clients, pool, partner = load_ttab(folder, fitting=False)
    scorer = GoodsRelatedness()
    related = scorer.scores(clients, pool)

    print(f"US board: {len(clients)} upheld conflicts, {len(pool)} applications in the pool")
    classed = np.array([
        bool(valid_classes(c.classes)) and bool(valid_classes(pool[i].classes))
        for c, i in zip(clients, partner)
    ])
    crossed = np.array([
        not valid_classes(c.classes) & valid_classes(pool[i].classes)
        for c, i in zip(clients, partner)
    ]) & classed
    print(f"Both classes known: {classed.sum()}, of which different: {crossed.sum()}")
    print("\nGoods and class only: share of conflicts found in the top x% of the pool")
    everyone = np.ones(len(clients), dtype=bool)
    with_class = np.array([bool(valid_classes(m.classes)) for m in pool])
    position = np.cumsum(with_class) - 1
    for label, rows in (("all", everyone), ("different class", crossed)):
        columns = np.ones(len(pool), dtype=bool) if label == "all" else with_class
        where = partner if label == "all" else position[partner]
        for name, scores in (
            ("goods", np.nan_to_num(scorer.goods_scores(clients, pool), nan=0.5)),
            ("combined", related),
        ):
            share = ranks(scores[rows][:, columns], where[rows]) / (columns.sum() - 1)
            _line(f"{label} / {name} (n={rows.sum()})", share, SHARES, "{:.0%}")

    print("\nRanking by a plain spelling score: share of conflicts in the top n")
    names = _spelling_scores(clients, pool)
    for weight in (0, 0.1, 0.25, 0.5, 0.75, 1):
        rank = ranks(combine(names, related, weight), partner)
        _line(f"spelling + {weight} x related", rank + 1, DEPTHS, "{}")


def report_cmad(path, india):
    """Class relations alone, on Brazilian refusals the scorer never saw."""
    matrix = GoodsRelatedness(encode=len, calibration={})._class_matrix
    share = np.zeros(46)
    for mark in read_jsonl(india / "marks.jsonl"):
        classes = valid_classes(mark["classes"])
        for number in classes:
            share[number] += 1 / len(classes)
    share /= share.sum()

    pairs = []
    with path.open(encoding="utf-8") as lines:
        for row in csv.DictReader(lines, delimiter=";"):
            found = [
                re.match(r"NCL\s*\(\d+\)\s*(\d+)", row[f"Nice classification {side}"])
                for side in ("TM", "RM")
            ]
            if all(found):
                pairs.append([int(match.group(1)) for match in found])
    earlier, refused = np.array(pairs).T
    different = earlier != refused
    print(f"\nBrazil: {len(pairs)} refusals with Nice classes, {different.mean():.1%} across classes")
    print("Share of refusals found by reviewing x% of a week's India applications, by class alone")
    needed = np.array([
        [share[matrix[a] >= matrix[a, b]].sum() for b in range(46)] for a in range(46)
    ])[earlier, refused]
    _line("all", needed, SHARES, "{:.0%}")
    _line("different class", needed[different], SHARES, "{:.0%}")


def _spelling_scores(clients, pool):
    """Cosine similarity of letter pairs and triples in the mark names."""
    def grams(mark):
        name = f" {re.sub(r'[^A-Z0-9]+', ' ', (mark.text or '').upper()).strip()} "
        return {name[i:i + n] for n in (2, 3) for i in range(len(name) - n + 1)}

    client_grams, pool_grams = [grams(m) for m in clients], [grams(m) for m in pool]
    index = {g: i for i, g in enumerate(sorted(set().union(*client_grams, *pool_grams)))}

    def vectors(gram_sets):
        out = np.zeros((len(gram_sets), len(index)), dtype=np.float32)
        for row, found in zip(out, gram_sets):
            row[[index[g] for g in found]] = 1 / np.sqrt(max(len(found), 1))
        return out

    return vectors(client_grams) @ vectors(pool_grams).T


def _line(label, values, cutoffs, form):
    cells = "  ".join(
        f"{form.format(cut)}: {np.mean(values <= cut):.1%}" for cut in cutoffs
    )
    print(f"  {label:34s} {cells}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("fit", "report"))
    parser.add_argument("--ttab", required=True, type=Path)
    parser.add_argument("--cmad", type=Path)
    parser.add_argument("--india", type=Path)
    args = parser.parse_args()
    if args.action == "fit":
        fit(args.ttab)
        return
    report_ttab(args.ttab)
    if args.cmad and args.india:
        report_cmad(args.cmad, args.india)


if __name__ == "__main__":
    main()
