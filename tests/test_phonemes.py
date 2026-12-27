import pytest

pytest.importorskip("espeakng_loader")
from evals.phonemes import Phonemes, confirmed


def trip(alarm, ours, theirs, shared=""):
    return {"alarm": alarm, "client_name": ours, "application_name": theirs, "shared": shared}


@pytest.mark.parametrize("a, b", [("PHOOLWATI", "FULVATI"), ("KWIKFLOW", "QUICKFLOE"), ("JESUS", "GZUS"), ("GLOBE", "ગ્લોબ"), ("AROKYA", "AAROGYA")])
def test_names_said_alike_score_high(a, b):
    assert Phonemes().alike(a, b) > 0.85


@pytest.mark.parametrize("a, b", [("HELPAGE INDIA", "HINDUSTAN"), ("BE KIND", "JERKY-MNT"), ("LENS", "NIRIXENSE")])
def test_names_said_differently_score_low(a, b):
    assert Phonemes().alike(a, b) < 0.5


def test_second_look():
    assert confirmed(trip("sound: shared word", "COLA GUARANÁ JESUS", "GZUS", "jesus / gzus"))
    assert not confirmed(trip("same goods, sound: shared word, S for Z", "FECONTIN-F", "BIGAMIN", "fecontin / bigamin"))
    assert confirmed(trip("sound: Indian respelling", "KFC", "FBC"))              # too short for a second look
    assert confirmed(trip("spelling: letters", "TULASI", "ULKAS"))                 # not a sound alarm
