import unittest
from types import SimpleNamespace

import numpy as np

from goods_relatedness import GoodsRelatedness, combine
from goods_relatedness.build_class_relations import cofiling, parse_uk, parse_us
from goods_relatedness.scorer import load_class_matrix
from goods_relatedness.text import goods_items, split_by_class, valid_classes

VOCABULARY = ["shirts", "footwear", "beer", "software"]


def encode(items):
    """Stand-in model: one dimension per known word, plus one for the rest."""
    vectors = [[float(word in item) for word in VOCABULARY] for item in items]
    return np.array([v + [float(not any(v))] for v in vectors])


def mark(goods="", classes=()):
    return SimpleNamespace(goods=goods, classes=classes)


class TextTest(unittest.TestCase):
    def test_items_drop_class_wording_and_repeats(self):
        goods = "Class 25: Shirts; shirts, FOOTWEAR included in class 25."
        self.assertEqual(goods_items(goods), ["shirts", "footwear"])

    def test_multi_class_goods_split_at_headings(self):
        self.assertEqual(
            [part.strip() for part in split_by_class("Class 9: software Class 32: beer")],
            ["software", "beer"],
        )
        self.assertEqual(split_by_class("beer"), ["beer"])
        self.assertEqual(split_by_class(None), [])

    def test_only_nice_classes_count(self):
        self.assertEqual(valid_classes(["9", 42, 99, 0, None, "x"]), {9, 42})


class ClassMatrixTest(unittest.TestCase):
    def test_same_class_beats_related_beats_unrelated(self):
        matrix = load_class_matrix()
        np.testing.assert_allclose(matrix, matrix.T)
        self.assertTrue((np.diag(matrix) == 1).all())
        off_diagonal = matrix[~np.eye(46, dtype=bool)]
        self.assertLessEqual(off_diagonal.max(), 0.9)
        # Clothing is close to leather goods and far from chemicals.
        self.assertGreater(matrix[25, 18], matrix[25, 1])


class ScorerTest(unittest.TestCase):
    def setUp(self):
        self.scorer = GoodsRelatedness(encode=encode)

    def score(self, client, application):
        return self.scorer.scores([client], [application])[0, 0]

    def test_related_goods_rank_above_unrelated(self):
        client = mark("shirts", [25])
        row = self.scorer.scores([client], [mark("shirts", [25]), mark("beer", [32])])[0]
        self.assertGreater(row[0], row[1])

    def test_related_goods_count_across_classes(self):
        client = mark("shirts", [25])
        self.assertGreater(
            self.score(client, mark("retail of shirts", [35])),
            self.score(client, mark("beer", [25])),
        )

    def test_missing_data_is_neutral(self):
        self.assertEqual(self.score(mark(), mark("beer", [32])), 0.5)
        self.assertEqual(self.score(mark("beer"), mark("", [32])), 0.5)
        self.assertEqual(self.score(mark(None, None), mark("beer", [99])), 0.5)

    def test_either_signal_works_alone(self):
        self.assertGreater(self.score(mark("beer"), mark("beer")), 0.5)
        self.assertGreater(self.score(mark("", [25]), mark("beer", [25])), 0.5)

    def test_one_matching_class_is_not_diluted(self):
        multi = mark("Class 9: software Class 32: beer", [9, 32])
        goods = self.scorer.goods_scores([mark("beer")], [multi, mark("beer")])
        np.testing.assert_allclose(goods, [[1, 1]])

    def test_marks_keep_their_place_when_some_have_no_goods(self):
        goods = self.scorer.goods_scores(
            [mark(), mark("beer")], [mark("shirts"), mark(), mark("beer")]
        )
        np.testing.assert_allclose(goods, [[np.nan] * 3, [0, np.nan, 1]])

    def test_empty_inputs(self):
        self.assertEqual(self.scorer.scores([], []).shape, (0, 0))
        self.assertEqual(self.scorer.scores([mark("beer")], []).shape, (1, 0))

    def test_combine_keeps_a_strong_name_match_on_unrelated_goods(self):
        ranked = combine([[1.0, 0.3]], [[0.0, 1.0]])
        self.assertGreater(ranked[0, 0], ranked[0, 1])


class SourceParsingTest(unittest.TestCase):
    def test_uk_table(self):
        page = "<main><td>01</td><td>01, 03, 35</td><td>02</td><td>02, 35</td></main>"
        self.assertEqual(parse_uk(page), {1: [1, 3, 35], 2: [2, 35]})

    def test_us_list_ignores_us_only_classes(self):
        page = (
            "<main><p>List of coordinated classes001 Chemicals</p><p>International classes</p>"
            "<p>005 Pharmaceuticals 017 Rubber</p><p>U.S. classes</p><p>200 Collective</p></main>"
        )
        self.assertEqual(parse_us(page), {1: [1, 5, 17]})

    def test_cofiling_joins_one_applicants_filings(self):
        def filing(number, name, classes):
            return {"application_number": number, "proprietor_name": name,
                    "address": "Delhi 110001", "class": classes}

        matrix = cofiling([
            filing("1", "A Ltd.", "25"), filing("2", "A LTD", "35"), filing("3", "B", "32"),
        ])
        self.assertGreater(matrix[25, 35], 0)
        self.assertEqual(matrix[25, 32], 0)


if __name__ == "__main__":
    unittest.main()
