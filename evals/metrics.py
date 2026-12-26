"""Measurements on a (clients x applications) score matrix.

Recall is the share of labelled conflicts found. Load is the share of all
client-application pairs a person would have to look at; 1 - load is the
reading saved compared with checking every application against every mark.

Precision is not reported from these: a pair nobody labelled may still be a
real conflict. confusion_with_negatives() covers suites with labelled
non-conflicts.
"""
import numpy as np

DEPTHS = (1, 5, 10, 20, 50, 100, 200, 500)
TARGETS = (0.90, 0.95, 0.99)


def found_within(scores, rows, cols, depths=DEPTHS):
    """Chance that each pair is among its client's top k, one column per k.

    Tied applications are taken to be in random order, so a matcher gains
    nothing from giving many applications the same score. A pair that was not
    scored is never found.
    """
    result = np.zeros((len(rows), len(depths)))
    for i, (row, col) in enumerate(zip(rows, cols)):
        score = scores[row, col]
        if np.isnan(score):
            continue
        above = np.count_nonzero(scores[row] > score)
        tied = np.count_nonzero(scores[row] == score)
        result[i] = np.clip((np.asarray(depths) - above) / tied, 0, 1)
    return result


def threshold_for(pair_scores, target):
    """The highest threshold that finds the target share of these pairs.

    None if too few of them could be scored at all.
    """
    ranked = np.sort(np.where(np.isnan(pair_scores), -np.inf, pair_scores))[::-1]
    needed = int(np.ceil(target * len(ranked) - 1e-9))
    if not needed or np.isneginf(ranked[needed - 1]):
        return None
    return float(ranked[needed - 1])


def load_at(scores, threshold):
    return float(np.count_nonzero(scores >= threshold) / scores.size)


def interval(hits, groups, rounds=1000, seed=0):
    """95% bootstrap interval of the mean of hits, resampling whole groups.

    Conflicts that share a mark succeed or fail together, so treating them as
    independent would make the interval too narrow.
    """
    _, index = np.unique(groups, return_inverse=True)
    totals = np.bincount(index, weights=hits)
    sizes = np.bincount(index)
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(rounds):
        draw = rng.integers(0, len(totals), len(totals))
        means.append(totals[draw].sum() / sizes[draw].sum())
    return [float(x) for x in np.percentile(means, [2.5, 97.5])]


def confusion_with_negatives(pair_scores, labels, threshold=None):
    """How well scores separate labelled conflicts from labelled non-conflicts."""
    values = np.where(np.isnan(pair_scores), -np.inf, pair_scores)
    good, bad = values[labels == 1], values[labels == 0]
    if not len(good) or not len(bad):
        return None
    order = np.sort(bad)
    below = np.searchsorted(order, good, side="left")
    up_to = np.searchsorted(order, good, side="right")
    result = {"conflicts": len(good), "non_conflicts": len(bad),
              "auc": float(((below + up_to) / 2).mean() / len(bad))}
    if threshold is not None:
        flagged_good, flagged_bad = (good >= threshold).sum(), (bad >= threshold).sum()
        result["recall"] = float(flagged_good / len(good))
        result["non_conflicts_flagged"] = float(flagged_bad / len(bad))
        result["precision"] = float(flagged_good / max(flagged_good + flagged_bad, 1))
    return result
