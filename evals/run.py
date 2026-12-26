"""Score matchers on evaluation suites. Run from the repository root:

    python -m evals.run SUITES_DIR OUT_DIR [--suites cmad ttab]
        [--week india-2291 india-2292] [--probe synthetic] [--no-images] [--existing]

Thresholds and calibration come from each suite's dev split; every number
reported is from its test split. --week also applies the first suite's
thresholds to two real journal issues, the first standing in for the clients'
marks and the second for the week's applications, to see how much a person
would have to review. --probe reports a synthetic suite by category only,
since how many pairs of each kind it holds is arbitrary. Writes results.json and report.md to OUT_DIR.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from . import metrics
from .matchers import AnyOf, image_baselines, text_baselines
from .suite import Suite


class Remember:
    """Keeps a matcher's score matrices, which several steps reuse."""

    def __init__(self, matcher):
        self.matcher, self.name, self.kept = matcher, matcher.name, {}

    def scores(self, clients, applications):
        key = tuple(m.id for m in clients), tuple(m.id for m in applications)
        if key not in self.kept:
            self.kept[key] = self.matcher.scores(clients, applications)
        return self.kept[key].copy()


def positions(suite, clients, applications):
    row = {m.id: i for i, m in enumerate(clients)}
    col = {m.id: i for i, m in enumerate(applications)}
    return (np.array([row[p.client_id] for p in suite.pairs]),
            np.array([col[p.application_id] for p in suite.pairs]),
            np.array([p.label for p in suite.pairs]))


def class_relation(suite, pair):
    a, b = suite.marks[pair.client_id].classes, suite.marks[pair.application_id].classes
    if not a or not b:
        return "class unknown"
    return "same class" if set(a) & set(b) else "different class"


def evaluate(matcher, dev, test):
    """Returns (results, {target: threshold})."""
    dev_clients, dev_apps = dev.clients, dev.applications
    if hasattr(matcher, "calibrate"):
        matcher.calibrate(dev_clients, dev_apps)
    rows, cols, labels = positions(dev, dev_clients, dev_apps)
    dev_conflicts = matcher.scores(dev_clients, dev_apps)[rows, cols][labels == 1]
    thresholds = {t: metrics.threshold_for(dev_conflicts, t) for t in metrics.TARGETS}

    clients, applications = test.clients, test.applications
    started = time.time()
    scores = matcher.scores(clients, applications)
    seconds = time.time() - started
    rows, cols, labels = positions(test, clients, applications)
    pair_scores = scores[rows, cols]
    conflict = labels == 1
    pairs = [p for p in test.pairs if p.label == 1]
    group_of = test.groups()
    groups = np.array([group_of[p.client_id] for p in pairs])
    found = metrics.found_within(scores, rows[conflict], cols[conflict])

    result = {
        "clients": len(clients), "applications": len(applications), "conflicts": len(pairs),
        "seconds": round(seconds, 1),
        "scorable_applications": int((~np.isnan(scores)).any(axis=0).sum()),
        "scorable": float(np.mean(~np.isnan(pair_scores[conflict]))),
        "recall_at_depth": {k: float(found[:, i].mean()) for i, k in enumerate(metrics.DEPTHS)},
        "recall_at_depth_ci": {k: metrics.interval(found[:, i], groups) for i, k in enumerate(metrics.DEPTHS)},
        "recall_at_depth_when_scorable": None,
        "at_target": {},
        "recall_at_100_by": {},
    }
    can_score = ~np.isnan(pair_scores[conflict])
    if can_score.any():
        result["recall_at_depth_when_scorable"] = {
            k: float(found[can_score, i].mean()) for i, k in enumerate(metrics.DEPTHS)}
    for target, threshold in thresholds.items():
        if threshold is None:
            result["at_target"][target] = None
            continue
        hits = pair_scores[conflict] >= threshold
        result["at_target"][target] = {
            "threshold": threshold, "recall": float(hits.mean()), "recall_ci": metrics.interval(hits, groups),
            "load": metrics.load_at(scores, threshold)}
    at_100 = found[:, metrics.DEPTHS.index(100)]
    for label_of in (lambda p: p.category, lambda p: class_relation(test, p)):
        names = np.array([label_of(p) for p in pairs])
        for name in sorted(set(names)):
            chosen = names == name
            result["recall_at_100_by"][name] = {"conflicts": int(chosen.sum()), "recall": float(at_100[chosen].mean())}
    result["against_negatives"] = metrics.confusion_with_negatives(pair_scores, labels, thresholds[0.95])
    return result, thresholds


def week_load(matcher, thresholds, portfolio, week):
    """What a threshold chosen on labelled data flags in a real journal issue.

    Unlabelled: some of what is flagged will be real conflicts.
    """
    clients, applications = list(portfolio.marks.values()), list(week.marks.values())
    scores = matcher.scores(clients, applications)
    can_score = ~np.isnan(scores)
    clients_covered = can_score.any(axis=1)
    result = {"clients": len(clients), "applications": len(applications),
              "clients_covered": float(clients_covered.mean()),
              "applications_covered": float(can_score.any(axis=0).mean()), "flags_per_client": {}}
    for target, threshold in thresholds.items():
        if threshold is not None:
            result["flags_per_client"][target] = float((scores[clients_covered] >= threshold).sum(axis=1).mean())
    return result


def probe(matcher, suite, depth=10):
    """Recall in the top few per category, ignoring a client's other planted conflicts."""
    clients, applications = suite.clients, suite.applications
    scores = matcher.scores(clients, applications)
    rows, cols, labels = positions(suite, clients, applications)
    conflict = labels == 1
    planted = scores[rows, cols].copy()
    scores[rows[conflict], cols[conflict]] = np.nan
    by_category = {}
    for pair, row, col, score in zip(suite.pairs, rows, cols, planted):
        if pair.label == 1:
            hidden, scores[row, col] = scores[row, col], score
            hit = metrics.found_within(scores, [row], [col], (depth,))[0, 0]
            scores[row, col] = hidden
            by_category.setdefault(pair.category, []).append(hit)
    return {c: {"conflicts": len(h), "recall": float(np.mean(h))} for c, h in sorted(by_category.items())}


def existing_scorer(dev, test, seed=0, sample=20_000):
    """The app's own name scorer, at the cut-off the app uses.

    Too slow for every pair, so load is estimated from random pairs.
    """
    from text_similarity import EnhancedTrademarkAnalyzer
    score = EnhancedTrademarkAnalyzer().calculate_text_similarity
    clients, applications = test.clients, test.applications
    flagged = lambda a, b: bool(a.text and b.text) and score(a.text, b.text)[0] >= 40
    conflicts = [p for p in test.pairs if p.label == 1]
    started = time.time()
    hits = np.array([flagged(test.marks[p.client_id], test.marks[p.application_id]) for p in conflicts])
    rng = np.random.default_rng(seed)
    random_pairs = zip(rng.integers(0, len(clients), sample), rng.integers(0, len(applications), sample))
    load = np.mean([flagged(clients[i], applications[j]) for i, j in random_pairs])
    group_of = test.groups()
    return {"conflicts": len(conflicts), "recall": float(hits.mean()),
            "recall_ci": metrics.interval(hits, np.array([group_of[p.client_id] for p in conflicts])),
            "load": float(load), "pairs_per_second": round((len(conflicts) + sample) / (time.time() - started))}


def percent(value, digits=1):
    return "n/a" if value is None else f"{100 * value:.{digits}f}%"


def report(results):
    lines = ["# Matcher results", ""]
    for suite, body in results["suites"].items():
        any_result = next(iter(body["matchers"].values()))
        lines += [f"## {suite}", "",
                  f"{any_result['conflicts']:,} known conflicts between {any_result['clients']:,} client marks and "
                  f"{any_result['applications']:,} applications (test split).", "",
                  "Share of known conflicts in each client mark's top k applications:", "",
                  "| Matcher | " + " | ".join(f"top {k}" for k in metrics.DEPTHS) + " |",
                  "|---|" + "---:|" * len(metrics.DEPTHS)]
        for name, r in body["matchers"].items():
            lines.append(f"| {name} | " + " | ".join(percent(v) for v in r["recall_at_depth"].values()) + " |")
        partial = {n: r for n, r in body["matchers"].items()
                   if r["scorable"] < 0.99 and r["recall_at_depth_when_scorable"]}
        if partial:
            lines += ["", "The same, counting only conflicts the matcher can score (both marks have a usable logo). "
                      "The pool is smaller here too, so do not compare with the table above:", "",
                      "| Matcher | conflicts | pool | " + " | ".join(f"top {k}" for k in metrics.DEPTHS) + " |",
                      "|---|---:|---:|" + "---:|" * len(metrics.DEPTHS)]
            for name, r in partial.items():
                lines.append(f"| {name} | {round(r['scorable'] * r['conflicts']):,} | {r['scorable_applications']:,} | " +
                             " | ".join(percent(v) for v in r["recall_at_depth_when_scorable"].values()) + " |")
        lines += ["", "Threshold set on the dev split to find 90%, 95% or 99% of conflicts. "
                  "Each cell is recall on test / share of all pairs left to read:", "",
                  "| Matcher | aim 90% | aim 95% | aim 99% |", "|---|---:|---:|---:|"]
        for name, r in body["matchers"].items():
            cells = ["not reachable" if c is None else f"{percent(c['recall'])} / {percent(c['load'], 2)}"
                     for c in r["at_target"].values()]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        if body.get("existing"):
            e = body["existing"]
            lines += ["", f"The app's current name scorer at its cut-off of 40: {percent(e['recall'])} / {percent(e['load'], 2)}."]
        slices = any_result["recall_at_100_by"]
        lines += ["", "Recall in the top 100, by kind of conflict:", "",
                  "| Matcher | " + " | ".join(f"{s} ({v['conflicts']:,})" for s, v in slices.items()) + " |",
                  "|---|" + "---:|" * len(slices)]
        for name, r in body["matchers"].items():
            lines.append(f"| {name} | " + " | ".join(percent(v["recall"]) for v in r["recall_at_100_by"].values()) + " |")
        if any_result["against_negatives"]:
            n = any_result["against_negatives"]
            lines += ["", f"Telling {n['conflicts']:,} conflicts from {n['non_conflicts']:,} disputed pairs found not to conflict "
                      "(AUC 0.5 is guessing), and at the aim-95% threshold:", "",
                      "| Matcher | AUC | recall | non-conflicts flagged | precision |", "|---|---:|---:|---:|---:|"]
            for name, r in body["matchers"].items():
                n = r["against_negatives"]
                lines.append(f"| {name} | {n['auc']:.3f} | " +
                             " | ".join(percent(n.get(k)) for k in ("recall", "non_conflicts_flagged", "precision")) + " |")
        lines.append("")
    if results.get("probe"):
        body = results["probe"]
        names = list(body["matchers"])
        lines += [f"## {body['suite']} (made-up pairs)", "",
                  f"Recall in the top {body['depth']}, by kind of change. For finding blind spots, not for overall accuracy.", "",
                  "| Kind | pairs | " + " | ".join(names) + " |", "|---|---:|" + "---:|" * len(names)]
        for category, first in body["matchers"][names[0]].items():
            lines.append(f"| {category} | {first['conflicts']} | " +
                         " | ".join(percent(body["matchers"][n][category]["recall"], 0) for n in names) + " |")
        lines.append("")
    if results.get("week"):
        first = next(iter(results["week"]["matchers"].values()))
        lines += [f"## Review load in a real week ({results['week']['portfolio']} marks against {results['week']['applications']})", "",
                  f"Average applications flagged per client mark, out of {first['applications']:,}, "
                  f"at the {results['week']['thresholds_from']} thresholds. Unlabelled, so recall here is unknown.", "",
                  "| Matcher | applications it can read | aim 90% | aim 95% | aim 99% |", "|---|---:|---:|---:|---:|"]
        for name, r in results["week"]["matchers"].items():
            cells = [f"{r['flags_per_client'][t]:.1f}" if t in r["flags_per_client"] else "n/a" for t in metrics.TARGETS]
            lines.append(f"| {name} | {percent(r['applications_covered'], 0)} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Score matchers on evaluation suites.")
    parser.add_argument("suites_dir", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--suites", nargs="+", default=["cmad", "ttab"])
    parser.add_argument("--week", nargs=2, metavar=("PORTFOLIO", "APPLICATIONS"))
    parser.add_argument("--probe", metavar="SUITE")
    parser.add_argument("--no-images", action="store_true")
    parser.add_argument("--existing", action="store_true", help="also score the app's current name scorer")
    args = parser.parse_args()

    results = {"suites": {}}
    for number, name in enumerate(args.suites):
        suite = Suite.load(args.suites_dir / name)
        dev, test = suite.split()
        text = [Remember(m) for m in text_baselines()]
        matchers = [*text, AnyOf("any name method", text)]
        if not args.no_images and any(m.image for m in suite.marks.values()):
            images = [Remember(m) for m in image_baselines(args.suites_dir.parent / "cache")]
            matchers += [*images, AnyOf("any name method or CLIP", [*text, images[1]])]
        body = results["suites"][name] = {"matchers": {}}
        fitted = []
        for matcher in matchers:
            body["matchers"][matcher.name], thresholds = evaluate(matcher, dev, test)
            fitted.append((matcher, thresholds))
            print(name, matcher.name, percent(body["matchers"][matcher.name]["recall_at_depth"][100]), flush=True)
        if args.existing:
            body["existing"] = existing_scorer(dev, test)
        if args.week and number == 0:
            portfolio, week = (Suite.load(args.suites_dir / w) for w in args.week)
            results["week"] = {"portfolio": portfolio.name, "applications": week.name, "thresholds_from": name,
                               "matchers": {m.name: week_load(m, t, portfolio, week) for m, t in fitted}}
        if args.probe and number == 0:
            planted = Suite.load(args.suites_dir / args.probe)
            results["probe"] = {"suite": args.probe, "depth": 10,
                                "matchers": {m.name: probe(m, planted) for m, _ in fitted}}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(results, indent=1))
    (args.out / "report.md").write_text(report(results))
    print(report(results))


if __name__ == "__main__":
    main()
