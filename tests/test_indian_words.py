"""The learned Indian word list: which meanings are kept, how words are spelled, and that it only adds trips."""
from collections import Counter

import pytest

pytest.importorskip("wordfreq")
pytest.importorskip("nltk")
from evals.build_indian_words import INDIC, loan, olam, shares, spelled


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


def test_olam_runs_from_english_to_malayalam(tmp_path):
    rows = "from_content\ttypes\tto_content\nriver\t{n}\tപുഴ\nriver bank\t{n}\tപുഴ യുടെ കര\n"
    (tmp_path / "enml").write_text(rows, encoding="utf-8")
    assert dict(olam(tmp_path / "enml")) == {"പുഴ": ["river"]}
    assert INDIC.fullmatch("പുഴ")
