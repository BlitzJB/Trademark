import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals import metrics
from evals.build_suites import ttab_name
from evals.matchers import AnyOf, SearchAdapter, normalise, text_baselines
from evals.run import evaluate, probe, report
from evals.suite import Mark, Pair, Suite


def make_suite(pairs, extra=()):
    marks, listed = {}, []
    for i, (client, application, label) in enumerate(pairs):
        marks[f"c{i}"], marks[f"a{i}"] = Mark(f"c{i}", client), Mark(f"a{i}", application)
        listed.append(Pair(f"c{i}", f"a{i}", label, "name"))
    marks.update((f"x{i}", Mark(f"x{i}", name)) for i, name in enumerate(extra))
    return Suite("toy", marks, listed).validate()


class Fixed:
    name = "fixed"

    def __init__(self, values):
        self.values = values

    def scores(self, clients, applications):
        return np.asarray(self.values, dtype=np.float32)


def test_suite_round_trip_and_pool(tmp_path):
    suite = make_suite([("RED BULL", "REDBULL", 1)], extra=["OTHER"])
    suite.marks["x0"].image = "images/x0.png"
    suite.save(tmp_path / "toy")
    loaded = Suite.load(tmp_path / "toy")
    assert [m.id for m in loaded.clients] == ["c0"]
    assert [m.id for m in loaded.applications] == ["a0", "x0"]
    assert loaded.marks["x0"].image_path == tmp_path / "toy" / "images" / "x0.png"
    assert "image_path" not in (tmp_path / "toy" / "marks.jsonl").read_text()


@pytest.mark.parametrize("pair", [Pair("c0", "nope"), Pair("c0", "a0"), Pair("a0", "c0"), Pair("c0", "x0", 2)])
def test_bad_pairs_are_refused(pair):
    suite = make_suite([("A", "B", 1)], extra=["C"])
    suite.pairs.append(pair)
    with pytest.raises(ValueError):
        suite.validate()


def test_split_never_shares_a_name_or_a_conflict():
    pairs = [(f"NAME{i % 40}", f"OTHER{i}", 1) for i in range(200)]
    suite = make_suite(pairs)
    dev, test = suite.split()
    assert dev.pairs and test.pairs and len(dev.pairs) + len(test.pairs) == 200
    names = [{m.text for m in part.marks.values()} for part in (dev, test)]
    assert not names[0] & names[1]
    assert [p.client_id for p in suite.split()[0].pairs] == [p.client_id for p in dev.pairs]


def test_recall_at_depth_with_ties_and_unscored():
    nan = np.nan
    scores = np.array([[3, 2, 1, 0], [1, 1, 1, 1], [nan, 5, 5, 5]], dtype=float)
    found = metrics.found_within(scores, [0, 1, 2], [1, 2, 0], depths=(1, 2, 4))
    assert found.tolist() == [[0, 1, 1], [0.25, 0.5, 1], [0, 0, 0]]


def test_random_scores_find_k_over_n():
    scores = np.random.default_rng(1).random((400, 1000))
    rows = np.arange(400)
    found = metrics.found_within(scores, rows, rows, depths=(100,))
    assert found.mean() == pytest.approx(0.1, abs=0.04)


def test_threshold_reaches_its_target():
    scores = np.array([0.9, 0.8, 0.7, 0.6, np.nan])
    assert metrics.threshold_for(scores, 0.6) == 0.7
    assert metrics.threshold_for(scores, 0.8) == 0.6
    assert metrics.threshold_for(scores, 0.9) is None


def test_load_counts_unscored_pairs_as_not_read():
    assert metrics.load_at(np.array([[1.0, 0.2], [np.nan, 0.9]]), 0.5) == 0.5


def test_negatives():
    result = metrics.confusion_with_negatives(np.array([3, 2, 2, np.nan]), np.array([1, 1, 0, 0]), threshold=2)
    assert result["auc"] == pytest.approx(0.875)
    assert result["non_conflicts_flagged"] == 0.5
    assert result["precision"] == pytest.approx(2 / 3)


def test_names_are_normalised():
    assert normalise("Açaí & Co.") == "acai and co"
    # Vowel signs are part of the word in Indian scripts.
    assert normalise("हिन्दी") == "हिन्दी"


def test_baselines_rank_a_lookalike_first():
    clients = [Mark("c", "KOSMOS"), Mark("blank")]
    applications = [Mark("1", "BARAO"), Mark("2", "COSMOS"), Mark("3")]
    for matcher in text_baselines():
        scores = matcher.scores(clients, applications)
        assert scores.shape == (2, 3)
        assert np.isnan(scores[1]).all() and np.isnan(scores[:, 2]).all()
        if matcher.name != "exact name":
            assert scores[0, 1] > scores[0, 0], matcher.name


def test_any_of_takes_the_rarer_signal():
    weak, strong = Fixed([[1.0, 2.0, 3.0, 4.0]]), Fixed([[0.0, 0.0, 9.0, np.nan]])
    strong.name = "strong"
    any_of = AnyOf("any", [weak, strong])
    with pytest.raises(RuntimeError):
        any_of.scores([None], [None] * 4)
    scores = any_of.calibrate([None], [None] * 4).scores([None], [None] * 4)[0]
    assert min(scores[2], scores[3]) > scores[1] > scores[0]


def test_search_adapter():
    class Index:
        def fit(self, names):
            self.names = names

        def search(self, query, k):
            return [(i, 1.0) for i, name in enumerate(self.names) if name == query][:k]

    scores = SearchAdapter("index", Index()).scores([Mark("c", "B")], [Mark("1"), Mark("2", "A"), Mark("3", "B")])
    assert np.isnan(scores[0, :2]).all() and scores[0, 2] == 1


def test_evaluate_and_report():
    suite = make_suite([(f"BRAND{i:03}", f"BRAND{i:03} PLUS", i % 5 > 0) for i in range(100)])
    dev, test = suite.split()
    result, thresholds = evaluate(text_baselines()[4], dev, test)
    assert result["recall_at_depth"][1] == 1
    assert result["at_target"][0.95]["recall"] == 1
    assert result["against_negatives"]["non_conflicts"] == sum(p.label == 0 for p in test.pairs)
    assert "shared words" in report({"suites": {"toy": {"matchers": {"shared words": result}}}})


@pytest.mark.parametrize("raw, name", [
    ('"ORANGE MICRO" and design [circuit boards]', "ORANGE MICRO"),
    ("SUNBURST [stylized] for writing paper", "SUNBURST"),
    ("LAUGHING BUDDHA RAMEN\n(RAMEN disclaimed)\n[Restaurant services, in Class 43]", "LAUGHING BUDDHA RAMEN"),
    ('2 cited registrations, both owned by the same entity:"THE CATALYST GROUP" [x]', None),
    ("Rabbit head design [clothing]", None),
])
def test_ttab_names(raw, name):
    assert ttab_name(raw) == name


def test_probe_ignores_a_clients_other_planted_conflicts():
    marks = {i: Mark(i, i) for i in ("c", "a1", "a2", "x")}
    suite = Suite("toy", marks, [Pair("c", "a1", 1, "one"), Pair("c", "a2", 1, "two")]).validate()
    found = probe(Fixed([[3, 2, 1]]), suite, depth=1)
    assert found["one"]["recall"] == found["two"]["recall"] == 1
    assert probe(Fixed([[3, 1, 2]]), suite, depth=1)["two"]["recall"] == 0
