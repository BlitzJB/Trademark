import unittest

import numpy as np

from indic_matching import IndicNameMatcher
from indic_matching.sounds import coarse_key, fine_keys, tokens

FILLER = ["SUPER GRIP", "MOLCIT", "ORGANIC WORLD", "DEKARBON", "KELVIN", "GRAVION",
          "HAMZ TOYS", "BRAINLOOP", "INDIA FOODS", "ZEMIROVA", "ECOSURE", "KROXIDE"]


class SoundTest(unittest.TestCase):
    def test_same_word_in_several_scripts_shares_a_key(self):
        for word in ("मयूर", "ಮಯೂರ್", "മയൂർ"):
            self.assertIn("mayur", fine_keys(word), word)

    def test_latin_spellings_of_one_word_agree(self):
        self.assertEqual(fine_keys("laxmi")[0], fine_keys("lakshmi")[0])
        self.assertEqual(fine_keys("samay")[0], fine_keys("समय")[0])

    def test_acronym_matches_its_letter_names(self):
        self.assertIn(coarse_key(fine_keys("टीसीएस")[0]),
                      [coarse_key(k) for k in fine_keys("tcs")])

    def test_words_are_split_by_script_and_case(self):
        self.assertEqual(tokens("VijayaMasala मसाला"), ["vijaya", "masala", "मसाला"])


class MatcherTest(unittest.TestCase):
    def rank(self, client, application):
        found = IndicNameMatcher().fit(FILLER + [application]).search(client, k=len(FILLER) + 1)
        return [i for i, _ in found].index(len(FILLER))

    def test_other_script(self):
        for application in ("धनलक्ष्मी बैंक", "தனலட்சுமி வங்கி"):
            self.assertEqual(self.rank("DHANLAXMI BANK", application), 0, application)

    def test_translations_from_indian_court_cases(self):
        for client, application in [("MAYUR", "PEACOCK"), ("RAJDHANI", "CAPITAL"),
                                    ("SUNLIGHT", "SURIAN"), ("WILKINSON SWORD", "ZORRIK TALVAR")]:
            self.assertEqual(self.rank(client, application), 0, (client, application))

    def test_scores_shape_and_agreement_with_search(self):
        matcher = IndicNameMatcher().fit(FILLER)
        scores = matcher.scores(["KELVIN", "केल्विन"])
        self.assertEqual(scores.shape, (2, len(FILLER)))
        index, score = matcher.search("KELVIN", k=1)[0]
        self.assertEqual(FILLER[index], "KELVIN")
        self.assertAlmostEqual(score, float(scores[0].max()), places=5)

    def test_names_without_words_are_not_scored(self):
        matcher = IndicNameMatcher().fit(["***", "", "365"])
        scores = matcher.scores(["", "365"])
        self.assertEqual(np.isnan(scores).tolist(), [[True, True, True], [True, True, False]])
        self.assertEqual([i for i, _ in matcher.search("365", k=10)], [2])
        self.assertEqual(matcher.search("", k=10), [])


if __name__ == "__main__":
    unittest.main()
