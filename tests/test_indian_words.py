"""The learned Indian word list: which meanings are kept, how words are spelled, and that it only adds trips."""
from collections import Counter

import pytest

pytest.importorskip("wordfreq")
pytest.importorskip("nltk")
from evals.build_indian_words import loan, shares, spelled, wanted


def test_a_meaning_needs_enough_sentences_and_a_fair_share():
    pairs = Counter({("घर", "house"): 80, ("घर", "home"): 18, ("घर", "door"): 2, ("नदी", "river"): 2})
    assert dict(shares(pairs)) == {"घर": [("house", 0.8), ("home", 0.18)]}


@pytest.mark.parametrize("word, language, spelling", [
    ("कमल", "Hindi", "kamal"), ("শিক্ষক", "Bengali", "sikkak"), ("আবরণ", "Bengali", "aboron"), ("வெற்றி", "Tamil", "vetri"),
    ("പുഴ", "Malayalam", "puzha")])
def test_spelled_as_people_say_it(word, language, spelling):
    assert spelling in spelled(word, language)


def test_a_borrowed_english_word_is_not_a_translation():
    assert loan("kampyutar", "computer")
    assert not loan("ganini", "computer")


def test_only_sentences_from_allowed_sources_are_kept():
    line = lambda one, other: "\t".join(["Good day", "शुभ दिन", "1.2", "1", "1", one, "url", other, "url"]) + "\n"
    assert wanted(line("crawl-data/CC-MAIN-2019", "paracrawl9_hieu")) == ("Good day", "शुभ दिन")
    assert wanted(line("crawl-data/CC-MAIN-2019", "paracrawl9_hieu"), english_first=False) == ("शुभ दिन", "Good day")
    for source in ("xlsum", "indic", "never heard of"):
        assert wanted(line("crawl-data/CC-MAIN-2019", source)) is None
        assert wanted(line(source, "crawl-data/CC-MAIN-2019")) is None
