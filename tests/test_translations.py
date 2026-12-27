"""The two translation alarms, on a small word list. No model is needed: closeness and glosses are given."""
import csv
from types import SimpleNamespace

import pytest

pytest.importorskip("wordfreq")
wordnet = pytest.importorskip("nltk.corpus").wordnet
try:
    wordnet.ensure_loaded()
except LookupError:
    pytest.skip("needs the WordNet data", allow_module_level=True)

from evals.translations import (ALARMS, DICTIONARY, GLOSS, LEAST, SAME_GOODS, Glosses, Pairs, Readings, Translated, read_glosses, row_of,
                                check_planted, settle, todays_trips, with_closeness, write_missing)

WORDS = """Hindi\thāthī\telephant
Hindi\tprabhāt\tmorning|dawn
Marathi\thattī\telephant
Portuguese\tcoruja\towl
Portuguese\tnovo\tnew
Portuguese\ttempo\ttime|weather
"""
PAST = ["ACME", "KING STAR", "BLUE LINE", "SILVER ROAD", "CORAL", "ZENITH", "ORBIT", "MARIGOLD"] * 20
CLOSE, FAR = SimpleNamespace(share=lambda a, b: 0.001), SimpleNamespace(share=lambda a, b: 1.0)
TEXTS = {"SUN": "sun", "SOORYAN": "sun|solar", "XYLOR": "-", "ACME": "-", "GOLDEN SUN": "golden sun", "SUN DROP": "sun drop"}


@pytest.fixture(scope="module")
def translated(tmp_path_factory):
    path = tmp_path_factory.mktemp("words") / "words.tsv"
    path.write_text(WORDS, encoding="utf-8")
    return Translated(Readings(path), PAST)


def judged(translated, ours, theirs, same=True, closeness=CLOSE, texts=TEXTS):
    pairs = Pairs(translated, closeness, Glosses(texts, [[n] for n in PAST]))
    pairs.prepare([theirs, "ACME"])
    return {alarm: found for alarm, found in pairs.best([ours], [theirs], same).items() if found[0] >= 1}


@pytest.mark.parametrize("ours, theirs", [("ELEPHANT", "HAATHI"), ("OWL", "CORUJA"), ("NEW TIME", "NOVO TEMPO")])
def test_dictionary_catches_a_translation(translated, ours, theirs):
    assert DICTIONARY in judged(translated, ours, theirs)
    assert DICTIONARY in judged(translated, ours, theirs, same=False)


def test_the_shared_word_is_reported_as_the_filter_reads_it(translated):
    assert judged(translated, "ELEPHANT", "HAATHI")[DICTIONARY][3] == "elephant: ELEPHANT = HAATHI"


def test_the_model_never_trips_the_dictionary_alarm_alone(translated):
    assert with_closeness(LEAST - 0.01, 1e-9) == 0
    assert not judged(translated, "ELEPHANT", "ZENITH")
    assert not judged(translated, "KING STAR", "ORBIT")


def test_far_apart_in_the_model_lowers_the_score():
    assert with_closeness(0.55, 1.0) < 0.55 < with_closeness(0.55, 0.001)


def test_gloss_catches_a_word_the_dictionary_lacks_on_the_same_goods_only(translated):
    assert set(judged(translated, "SUN", "SOORYAN")) == {SAME_GOODS + GLOSS}
    assert judged(translated, "SUN", "SOORYAN")[SAME_GOODS + GLOSS][3] == "sun / sun|solar"
    assert not judged(translated, "SUN", "SOORYAN", same=False)


def test_a_word_both_names_already_share_is_left_to_other_alarms(translated):
    assert not judged(translated, "GOLDEN SUN", "SUN DROP")


def test_two_names_that_say_nothing_do_not_match(translated):
    assert not judged(translated, "XYLOR", "ACME")


def test_no_meaning_is_an_answer_and_no_line_is_not():
    glosses = Glosses({"XYLOR": "-", "EMPTY": "", "TWO  SPACES": "gap"}, [["XYLOR"]])
    assert "XYLOR" in glosses and "TWO SPACES" in glosses
    assert "EMPTY" not in glosses and "OTHER" not in glosses


def test_an_answer_for_another_name_is_thrown_away(tmp_path):
    """The model skipped HAATHI and went on counting."""
    (tmp_path / "names").write_text("0\tCORUJA\n1\tHAATHI\n2\tSUN\n3\tMOON\n", encoding="utf-8")
    (tmp_path / "answers").write_text("0\tCORUJA\towl\n1\tSUN\tsun\n2\tMOON\tmoon\n3\tmoon\n", encoding="utf-8")
    assert read_glosses([f"{tmp_path / 'names'}={tmp_path / 'answers'}"]) == {"CORUJA": "owl"}


def test_client_names_are_listed_apart_from_journal_names(tmp_path):
    write_missing(tmp_path, {"OUR CLIENT", "NEW  MARK"}, {"NEW  MARK", "OTHER"})
    assert (tmp_path / "client-names.txt").read_text() == "0\tOUR CLIENT\n"
    assert (tmp_path / "journal-names.txt").read_text() == "0\tELEPHANT\n1\tHAATHI\n2\tNEW MARK\n"


def test_a_run_stops_when_the_planted_pair_is_missed(translated):
    good = {"ELEPHANT": "elephant", "HAATHI": "elephant"}
    for texts, stops in ((good, False), ({"ELEPHANT": "-", "HAATHI": "elephant"}, True), ({}, True)):
        glosses = Glosses(texts, [[n] for n in PAST])
        pairs = Pairs(translated, CLOSE, glosses)
        pairs.prepare(["HAATHI"])
        check_planted(pairs, None)
        if stops:
            with pytest.raises(SystemExit, match="gloss missed"):
                check_planted(pairs, glosses)
        else:
            check_planted(pairs, glosses)


def test_todays_trips_reads_both_alarms_and_nothing_else(tmp_path):
    (tmp_path / "filing").mkdir()
    with open(tmp_path / "filing" / "pairs.csv", "w", newline="") as f:
        csv.writer(f).writerows([["pair_id", "alarm", "tripped"], ["1", DICTIONARY, "1"], ["2", SAME_GOODS + DICTIONARY, "1"],
                                 ["3", DICTIONARY, "0"], ["4", "meaning", "1"]])
    assert set(todays_trips(tmp_path, "pairs.csv", lambda r: r["pair_id"])) == {"1", "2"}
    assert ALARMS == (DICTIONARY, SAME_GOODS + DICTIONARY, SAME_GOODS + GLOSS)


def test_a_missing_gloss_falls_back_to_todays_alarm(translated):
    """A lost answer must never read as "no meaning"."""
    row = {"alarm": SAME_GOODS + DICTIONARY, "score": "1.2", "client_name": "XYLOR", "client_from": "typed", "application_name": "NEWCOMER",
           "application_from": "typed", "shared": "sun: XYLOR = NEWCOMER"}
    pairs = Pairs(translated, CLOSE, Glosses(TEXTS, [[n] for n in PAST]))
    pairs.prepare(["NEWCOMER", "ACME"])
    kept = settle(pairs, ["XYLOR"], ["NEWCOMER"], True, [row])
    assert kept == {SAME_GOODS + DICTIONARY: row}
    assert row_of(kept[SAME_GOODS + DICTIONARY]) == ["1.2", "XYLOR", "typed", "NEWCOMER", "typed", "sun: XYLOR = NEWCOMER"]
    assert settle(pairs, ["XYLOR"], ["ACME"], True, [{**row, "application_name": "ACME"}]) == {}          # both glossed: "-" is an answer


def test_a_new_trip_wins_over_todays_row(translated):
    pairs = Pairs(translated, CLOSE, Glosses({}, [[n] for n in PAST]))
    pairs.prepare(["HAATHI"])
    kept = settle(pairs, ["ELEPHANT"], ["HAATHI"], True, [{"alarm": DICTIONARY, "score": "9"}])
    assert row_of(kept[DICTIONARY])[1::2] == ["ELEPHANT", "HAATHI", "elephant: ELEPHANT = HAATHI"]


def test_learned_words_add_trips_and_take_none_away(translated, tmp_path):
    base, more = tmp_path / "base", tmp_path / "more"
    base.write_text(WORDS, encoding="utf-8")
    more.write_text("Tamil\tvilakkugal\tlights|lamps\n", encoding="utf-8")
    learned = Translated(Readings(base, more), PAST)
    pairs = Pairs(translated, CLOSE, Glosses({}, [[n] for n in PAST]), learned)
    pairs.prepare(["VILAKKUGAL", "HAATHI"])
    assert pairs.best(["LAMPS"], ["VILAKKUGAL"], True)[SAME_GOODS + DICTIONARY][0] >= 1
    assert pairs.best(["ELEPHANT"], ["HAATHI"], True)[DICTIONARY] == judged(translated, "ELEPHANT", "HAATHI")[DICTIONARY]
    assert not judged(translated, "LAMPS", "VILAKKUGAL")
