import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from logo_reading import alarm
from logo_reading.alarm import check_read, judge, name_sets
from logo_reading.combine import combine
from logo_reading.indic import INDIC
from logo_reading.spelling import in_english


def vision(name, *other, latin=""):
    return {"name": name, "latin": latin or name, "all_text": list(other), "looks_like": []}


def typed(text):
    return name_sets({"text": text}, None)


def drawn(*answers):
    return name_sets({"text": None}, combine(list(answers)))


def test_two_models_agreeing_raises_confidence_and_a_name_beats_a_tagline():
    both = combine([vision("PATIO", "bar"), vision("Patio"), "पाटियो"])
    assert both["agree"] and both["names"][0] == "PATIO" and both["confidence"][0] == 0.95
    assert dict(zip(both["names"], both["role"])) == {"PATIO": "main", "पाटियो": "indic", "Patiyo": "indic", "bar": "second"}
    split = combine([vision("PATIO", "BAR"), vision("Bar")])
    assert not split["agree"] and split["role"] == ["main", "main"]


def test_a_failed_read_is_not_a_logo_without_text():
    assert combine([None, None])["status"] == "failed"
    assert combine([vision(""), None])["status"] == "failed"
    assert combine([vision(""), vision("")])["status"] == "no_text"
    assert combine([vision("PATIO"), None])["status"] == "text"


def roles(*answers):
    joined = combine(list(answers))
    return dict(zip(joined["names"], joined["role"]))


def test_the_first_brandlike_line_is_a_second_name():
    found = roles(vision("K G K", "DIAMATRIX"), vision("KGK", "DIAMATRIX"))
    assert found["DIAMATRIX"] == "second"
    assert roles(vision("AR", "AMORRO", "RAZZI"), vision("AR"))["AMORRO RAZZI"] == "second"
    assert roles(vision("AR", "Pvt Ltd"), vision("AR"))["Pvt Ltd"] == "other"
    assert roles(vision("Stanes", "GREEN MIRACLE", "since 1861"))["GREEN MIRACLE"] == "second"
    assert roles(vision("Stanes", "GREEN MIRACLE", "Bio Boost"))["Bio Boost"] == "other"


def test_a_second_name_counts_for_an_application_but_not_for_a_client():
    reading = combine([vision("Stanes", "GREEN MIRACLE")])
    assert name_sets({"text": None}, reading) == ({"stanes", "greenmiracle"}, set())
    assert name_sets({"text": None}, reading, client=True) == ({"stanes"}, {"greenmiracle"})


def test_spare_readers_count_only_when_the_main_ones_disagree():
    spare = [vision("Sreemati"), None]
    assert "Sreemati" in combine([vision("Subidha"), vision("Priya")], spare)["names"]
    assert "Sreemati" not in combine([vision("Subidha"), vision("Subidha")], spare)["names"]


def test_the_indian_script_reader_leads_outside_devanagari():
    guess = vision("ঘন্টা", latin="Ghanta")
    joined = combine([guess, vision("ইজার", latin="Ijar"), "ସିଦ୍ଧାର୍ଥ\nଉତ୍ସବ"])
    assert joined["names"][0] == "ସିଦ୍ଧାର୍ଥ ଉତ୍ସବ" and "Siddharth Utsab" in joined["names"]
    assert joined["confidence"][joined["names"].index("Ghanta")] < 0.5
    assert combine([vision("सोहन", latin="Sohan"), "सोहन बीड़ी"])["role"][0] == "main"


def test_markup_and_pack_text_are_not_indian_names():
    found = roles(vision("Sohan"), "<table>\n<td>SMOKING KILLS</td>\n<td>सोहन बीड़ी</td>\n<td")
    assert found["SMOKING KILLS"] == "other" and found["सोहन बीड़ी"] == "indic"
    assert not any("td" in name for name in found)
    assert "फर एक" not in " ".join(roles("एक फर एक फर एक फर"))


def test_spelling_in_english_letters():
    assert in_english("सोहन बीड़ी") == "Sohan Bidi"
    assert in_english("महामाया कंपनी 2024") == "Mahamaya Kampani 2024"
    assert in_english("\u0bcd") == ""


def test_alarms():
    assert "logoread-same" in judge(typed("Patio"), drawn(vision("PATIO", "Criativo")))
    assert "logoread-near" in judge(typed("INPLAASS"), drawn(vision("INPLASS")))
    assert "logoread-glance" in judge(typed("WOW"), drawn(vision("WQVV")))
    assert judge(typed("BLUE WHALE"), drawn(vision("RED FOX", "since 1951"))) == {}


def test_two_logos_sharing_only_a_tagline_do_not_trip():
    assert judge(drawn(vision("ALPHA", "private limited")), drawn(vision("ZEBRA", "private limited"))) == {}


def test_a_logo_with_nothing_read_never_trips():
    assert judge(drawn(vision("")), drawn(vision(""))) == {}


def test_indian_letters_are_recognised():
    assert INDIC.search("માં") and not INDIC.search("Café 半邊雞")


def test_an_unread_picture_stops_the_run():
    good = {"a": combine([vision("PATIO")]), "b": combine([vision("")])}
    check_read(["a", "b"], good, set())
    for bad in ({}, {"a": combine([None])}, {"a": {"status": "text", "names": []}}):
        with pytest.raises(SystemExit):
            check_read(["a"], bad, set())
        check_read(["a"], bad, {"a"})


def test_whole_run_writes_the_expected_trips(tmp_path, monkeypatch):
    def write(name, rows):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def mark(name, text=None, image=None):
        return {"id": name, "text": text, "image": image}

    def pair(client, application):
        return {"pair_id": client + application, "client_id": client, "application_id": application}

    write("open/marks.jsonl", [mark("c1", "PATIO"), mark("c2", "WOW"), mark("a1", None, "images/a1.png"), mark("a2", "PATIO")])
    write("open/pairs.jsonl", [pair("c1", "a1"), pair("c2", "a1"), pair("c1", "a2")])
    write("background/clients-open.jsonl", [mark("k1", "WOW"), mark("k2", None, "../open/images/a1.png")])
    write("week.jsonl", [mark("w1", None, "images/w1.png"), mark("w2", "PATIO")])
    write("names-open.jsonl", [{"id": "a1", **combine([vision("Patio")])}])
    write("names-week.jsonl", [{"id": "w1", **combine([vision("WQVV")])}])
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["alarm", str(tmp_path), str(tmp_path), str(tmp_path / "week.jsonl"), str(out)])
    alarm.main()

    pairs = list(csv.DictReader(open(out / "open-pairs.csv", encoding="utf-8")))
    assert len(pairs) == 6  # two pairs with a picture, three alarms; the typed pair is not judged
    assert [(r["pair_id"], r["alarm"]) for r in pairs if r["tripped"] == "1"] == [("c1a1", "logoread-same")]
    week = list(csv.reader(open(out / "open-week.csv", encoding="utf-8")))[1:]
    assert week == [["k1", "w1", "logoread-glance", "1.0"], ["k2", "w2", "logoread-same", "1.0"]]

    write("names-open.jsonl", [])
    with pytest.raises(SystemExit):
        alarm.main()
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--allow-unread", "a1"])
    alarm.main()
    pairs = list(csv.DictReader(open(out / "open-pairs.csv", encoding="utf-8")))
    assert {(r["tripped"], r["reason"]) for r in pairs} == {("na", "picture not read: a1")}
