import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from logo_reading.alarm import judge, name_sets
from logo_reading.combine import combine
from logo_reading.indic import INDIC


def vision(name, *other, latin=""):
    return {"name": name, "latin": latin or name, "all_text": list(other), "looks_like": []}


def typed(text):
    return name_sets({"text": text}, None)


def drawn(*answers):
    return name_sets({"text": None}, combine(list(answers)))


def test_two_models_agreeing_raises_confidence_and_a_name_beats_a_tagline():
    both = combine([vision("PATIO", "bar"), vision("Patio"), "पाटियो"])
    assert both["agree"] and both["names"][0] == "PATIO" and both["confidence"][0] == 0.95
    assert dict(zip(both["names"], both["role"])) == {"PATIO": "main", "पाटियो": "indic", "bar": "other"}
    split = combine([vision("PATIO", "BAR"), vision("Bar")])
    assert not split["agree"] and split["role"] == ["main", "main"]


def test_a_failed_read_is_not_a_logo_without_text():
    assert combine([None, None])["status"] == "failed"
    assert combine([vision(""), None])["status"] == "no_text"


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
