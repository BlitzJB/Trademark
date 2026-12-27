"""Each rule of evals.flag_filter, on the pair that led to it and on a real conflict it must leave alone."""
import csv
import json
import sys

import pytest

from evals import flag_filter
from evals.flag_filter import judge, may_compete


def trip(alarm, ours="ACME", theirs="ACMO", shared="", score="1.1", ours_from="typed", theirs_from="main"):
    return {"alarm": alarm, "score": score, "client_name": ours, "client_from": ours_from, "application_name": theirs,
            "application_from": theirs_from, "shared": shared}


def rule(*trips, ours=frozenset({3}), theirs=frozenset({3})):
    left, why = judge(list(trips), ours, theirs)
    assert bool(left) != bool(why)
    return why


def test_related_classes_work_both_ways_and_unknown_passes():
    assert may_compete({32}, {33}) and may_compete({33}, {32}) and may_compete({24}, {25})
    assert not may_compete({5}, {12})
    assert may_compete(set(), {12}) and may_compete({5}, set())


def test_unrelated_goods_need_two_kinds():
    far = {"ours": {5}, "theirs": {12}}
    lone = trip("safety net: trained on conflicts", "ENERZAL", "EN")
    assert rule(lone, **far) == "unrelated goods"
    assert rule(lone) == ""
    assert rule(lone, ours=set(), theirs={12}) == ""
    assert rule(lone, trip("spelling: letters"), **far) == ""


def test_one_model_or_a_looser_cut_off_is_not_a_second_kind():
    far = {"ours": {5}, "theirs": {12}}
    assert rule(trip("meaning"), trip("safety net: tuned embeddings"), **far) == "unrelated goods"
    assert rule(trip("meaning: dictionary"), trip("same goods, meaning: gloss"), **far) == "unrelated goods"
    assert rule(trip("main word: covered"), trip("same goods, main word: covered"), **far) == "unrelated goods"
    assert rule(trip("logo: picture idea in words"), trip("logo: same thing, same goods"), **far) == "unrelated goods"


@pytest.mark.parametrize("alarm, score", [("logo: same picture", "0.1"), ("logo: shared piece of a picture", "0.1"), ("short code", "950000")])
def test_a_copy_is_enough_on_any_goods(alarm, score):
    assert rule(trip(alarm, score=score), ours={5}, theirs={12}) == ""


def test_visual_trips_have_no_names():
    assert rule({"alarm": "logo: same picture", "score": "0.4"}, ours={5}, theirs={12}) == ""
    assert rule({"alarm": "logo: typed names, drawn", "score": "0.4"}, ours={5}, theirs={12}) == "unrelated goods"
    assert rule({"alarm": "logo: typed names, drawn", "score": "0.4"}) == ""


def test_common_words():
    india = trip("sound: shared word", "HELPAGE INDIA", "EVENTS INDIA", "india / india")
    assert rule(india) == "common word"
    assert rule(india, trip("spelling: letters")) == ""
    assert rule(trip("meaning: dictionary", "G-STAR DENIM", "HASH JEANS", "denim: DENIM = JEANS")) == "common word"
    assert rule(trip("meaning: dictionary", "SUN", "PRABHAT", "sun: SUN = PRABHAT")) == ""
    assert rule(trip("sound: shared word", "BLUE STAR", "STAR INDIA", "star / star")) == ""
    assert rule(trip("sound: shared word", "INDIA", "INDIYA", "india / india")) == ""          # the whole brand
    royal = trip("sound: shared word", "ROYAL ENFIELD", "ROYAL MOTORS", "royal / royal")
    assert rule(royal) == ""
    assert rule(royal, ours={12}, theirs={37}) == "common word"
    assert rule(trip("meaning: Indian words", "HELPAGE INDIA", "भारतीय", "भारतीय")) == "common word"


def test_well_known_clients_skip_the_goods_rule():
    assert judge([trip("sound: English", "MCDONALD'S", "MACCOFFEE")], {30}, {12}) == ([], "unrelated goods")
    assert judge([trip("sound: English", "MCDONALD'S", "MACCOFFEE")], {30}, {12}, well_known=True)[0]


def test_faint_likeness_on_other_goods_needs_a_second_kind():
    related = {"ours": {32}, "theirs": {33}}
    shapes = trip("lookalike: capitals", "KYRON", "KYBUN")
    assert rule(shapes, **related) == "faint likeness"
    assert rule(shapes) == rule(shapes, theirs=set()) == rule(shapes, trip("sound: English"), **related) == ""
    assert judge([shapes], {32}, {33}, well_known=True)[1] == "faint likeness"
    assert rule(trip("main word: rare run", "Liv.52", "Delivering", shared="liv"), **related) == "faint likeness"
    assert rule(trip("main word: other way round", "TCS", "EUPHORICS", shared="euphorics"), **related) == "faint likeness"
    assert rule(trip("main word: other way round", "MANKIND", "V-KIND HEALTHCARE", shared="kind"), **related) == ""


def test_indian_words_stay_whole():
    assert flag_filter.words("सूर्यफूल भारत") == ["सूर्यफूल", "भारत"]
    assert flag_filter.words("പുലി தாமரை ক্\u200cষ") == ["പുലി", "தாமரை", "ক্\u200cষ"]
    assert rule(trip("Indian scripts", "सूर्यफूल", "SUNFLOWER", ours_from="main")) == ""


def test_weak_signs_must_come_together():
    weak = "same goods, weak signs together"
    assert rule(trip(weak, shared="spelling 9")) == "one weak sign"
    assert rule(trip(weak, shared="main word 14, spelling 3")) == ""


def test_small_print_and_pack_text():
    slogan = trip("spelling: letters", theirs="TASTE OF INDIA", theirs_from="second")
    assert rule(slogan) == "small print"
    assert rule(trip("spelling: letters", theirs="PREMIUM QUALITY", theirs_from="second")) == "small print"
    assert rule(slogan, trip("sound: English", theirs="TASTE OF INDIA", theirs_from="second")) == ""
    assert rule(slogan, trip("spelling: letters")) == ""
    assert rule(trip("spelling: letters", theirs="GREEN MIRACLE", theirs_from="second")) == ""       # a second brand
    pack = "TATA SALT ROCK SALT WITH NATURAL TRACE MINERALS"
    assert rule(trip("spelling: runs", pack, "MINERALS", ours_from="main")) == "pack text"
    assert rule(trip("spelling: runs", pack, "MINERALS", ours_from="typed")) == ""
    assert rule(trip("spelling: runs", "TATA SALT", "TATTA", ours_from="main")) == ""


def test_files(tmp_path, monkeypatch, capsys):
    def write(path, *rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    mark = lambda i, c, **more: {"id": i, "text": i, "classes": c, **more}
    write(tmp_path / "c/open/marks.jsonl", mark("a", [5]), mark("b", [12]), mark("d", [5]))
    write(tmp_path / "c/open/pairs.jsonl", {"pair_id": "far", "client_id": "a", "application_id": "b"},
          {"pair_id": "near", "client_id": "a", "application_id": "d"})
    write(tmp_path / "c/background/clients-open.jsonl", mark("k1", [5], brand="K"), mark("k2", [], brand="K"))
    write(tmp_path / "w/marks.jsonl", mark("x", [12]), mark("y", [5]))
    names = tmp_path / "in/names"
    names.mkdir(parents=True)
    names.joinpath("pairs.csv").write_text("pair_id,alarm,tripped,score,reason\nfar,sound: English,1,1.2,\nnear,sound: English,1,1.2,\n"
                                           "near,meaning,na,,no name\n")
    names.joinpath("week.csv").write_text("client_id,application_id,alarm,score\nk1,x,sound: English,1.2\nk1,y,sound: English,1.2\n")
    pictures = tmp_path / "in/logos"
    pictures.mkdir()
    # k2 is another mark of the same client: its trip backs up nothing for x, but does for y.
    pictures.joinpath("week.csv").write_text("client_id,application_id,alarm,score\nk2,y,logo: typed names,0.3\n")
    monkeypatch.setattr(sys, "argv", ["flag_filter", *map(str, (tmp_path / "in", tmp_path / "out", "--corpus", tmp_path / "c", "--week", tmp_path / "w"))])
    flag_filter.main()
    assert "2 flags, 1 left in 1 items" in capsys.readouterr().out
    rows = lambda p: list(csv.DictReader(open(tmp_path / "out" / p, encoding="utf-8")))
    assert [(r["pair_id"], r["tripped"]) for r in rows("names/pairs.csv")] == [("far", "0"), ("near", "1"), ("near", "na")]
    assert [r["application_id"] for r in rows("names/week.csv")] == ["y"]
    assert len(rows("logos/week.csv")) == 1
    assert (tmp_path / "out/items.tsv").read_text().splitlines()[1:] == ["K\ty\t2"]
    assert "K\tx\tunrelated goods\tsound: English" in (tmp_path / "out/dropped.tsv").read_text()

    # On the Registry's list the client may object on any goods, unless its record says otherwise.
    monkeypatch.setattr(flag_filter, "registry", lambda: [("1", "K", ["k"])])
    flag_filter.main()
    assert "2 flags, 2 left in 2 items" in (printed := capsys.readouterr().out) and "1 of 1 clients well known" in printed
    write(tmp_path / "c/background/clients-open.jsonl", mark("k1", [5], brand="K", well_known=False), mark("k2", [], brand="K"))
    flag_filter.main()
    assert "2 flags, 1 left in 1 items" in capsys.readouterr().out


def test_filings_of_one_mark_are_one_item():
    key = flag_filter.same_mark
    read = {"1": {"names": ["ENRZO", "Powering Progress"]}, "2": {"names": ["powering progress", "Enrzo"]}, "3": {"names": []}}
    assert key({"id": "1", "text": None}, read) == key({"id": "2", "text": None}, read)
    assert key({"id": "3", "text": None}, read) != key({"id": "4", "text": None}, read)
    assert key({"id": "5", "text": "Pole-Volt"}, read) == key({"id": "6", "text": "POLEVOLT"}, read) != key({"id": "7", "text": "VOLT"}, read)
