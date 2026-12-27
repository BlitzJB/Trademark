import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from logo_reading.alarm import judge, name_sets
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
    assert dict(zip(both["names"], both["role"])) == {"PATIO": "main", "पाटियो": "indic", "Patiyo": "indic", "bar": "other"}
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


def test_the_line_beside_initials_is_a_second_name():
    found = roles(vision("K G K", "DIAMATRIX"), vision("KGK", "DIAMATRIX"))
    assert found["DIAMATRIX"] == "second"
    assert roles(vision("AR", "AMORRO", "RAZZI"), vision("AR"))["AMORRO RAZZI"] == "second"
    assert roles(vision("AR", "Pvt Ltd"), vision("AR"))["Pvt Ltd"] == "other"
    assert roles(vision("MACAWBER", "GREEN COAL"))["GREEN COAL"] == "other"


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
