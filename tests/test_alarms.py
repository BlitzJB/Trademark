import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("numba")
pytest.importorskip("panphon")
pytest.importorskip("espeakng_loader")

from evals.alarms import indian_sound, latin, name_alarms, pieces, SplitWords
from evals.run_alarms import can_judge, names_of
from evals.suite import Mark

CROWD = ["ROSE GARDEN FOODS", "SILVERLINE", "KAVERI TEXTILES", "ZENMARK", "BLUE ORBIT", "PQXX", "HARVEST MOON", "NEXORA", "OMEGA 7000",
         "కావేరి", "RED HOUSE"]
ALARMS = {m.name: m for _, m in name_alarms()}


@pytest.mark.parametrize("alarm, client, conflict", [
    ("sound: Indian respelling", "PHOOLWATI", "FULVATI"),
    ("sound: shared word, S for Z", "SIVA TOOLS", "ZIVA"),
    ("lookalike: capitals", "NOVA", "И0VA"),
    ("main word: rare run", "MANKIND", "KINDPAN"),
    ("main word: same start", "IVYCAP VENTURES", "IVY GROWTH"),
    ("main word: inside, respelt", "LINX COMMERCE", "LYNXBET"),
    ("main word: shared, parted", "RED DOOR", "DOORHOUSE"),
    ("short code", "ZERO TO SIXTY", "0-60"),
    ("short code", "D & D COSMETICS", "DD MAKE-UP"),
    ("short code", "SF SPORT FITNESS", "SERENO FASHION"),
    ("short code", "QUINZE", "15 COWORKING"),
    ("short code", "HAYWARDS 5000", "COX 5001"),
    ("Indian scripts: said aloud", "GLOBE", "குளோப்"),
    ("meaning: Indian words", "NEELKAMAL", "BLUE LOTUS"),
    ("meaning: Indian words", "SURYA", "BHASKAR"),
])
def test_each_alarm_finds_its_own_kind(alarm, client, conflict):
    applications = [Mark(str(i), n) for i, n in enumerate([*CROWD * 5, conflict, "RED ROSE", "DOOR", "RED", "DOOR", "DOOR", "DOOR", "DOOR"])]
    scores = ALARMS[alarm].scores([Mark("c", client)], applications)[0]
    others = np.delete(scores, len(CROWD) * 5)[:len(CROWD) * 5]
    assert scores[len(CROWD) * 5] > 0 and scores[len(CROWD) * 5] > np.nanmax(others)


def test_two_english_names_with_one_idea_are_not_a_matter_for_the_indian_words_alarm():
    assert ALARMS["meaning: Indian words"].scores([Mark("c", "SUN")], [Mark("a", "SUN")])[0, 0] == 0


def test_numbers_and_joined_words_are_parted():
    assert pieces("Onetwothree") == ["123"]
    assert pieces("4Pizzas") == ["4", "pizzas"]
    assert pieces("3M") == ["3m"]
    words = SplitWords("", None, "best")
    words.fit(["KIDS SHOP", "PARK INN"] * 5)
    assert words.parted("KIDSPARK CARS") == "kids park cars"
    assert indian_sound("PHOTO") == indian_sound("FOTTO") and latin("СОСА") == "COCA"


def test_very_short_names_are_left_to_the_exact_rules():
    assert not can_judge("main word: inside", "AB") and can_judge("main word: inside", "TAJ")
    assert not can_judge("main word: inside", "M") and can_judge("short code", "M")
    assert not can_judge("lookalike: drawn name", "టాటా") and can_judge("Indian scripts", "టాటా")


def test_a_client_picture_takes_the_reading_of_the_corpus_picture():
    mark = {"id": "bg-1", "text": None, "image": "../open/images/0303-c1.png"}
    assert names_of(mark, {"0303-c1": ["G-STAR", "G-STAR", "!"]}) == ["G-STAR"]
    assert names_of({"id": "x", "text": "ALEN + ALEN PINOL", "image": None}, {}) == ["ALEN", "ALEN PINOL"]
