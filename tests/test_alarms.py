import csv
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("numba")
pytest.importorskip("panphon")
pytest.importorskip("espeakng_loader")

from evals.alarms import SplitWords, TwoWordIdea, indian_sound, latin, name_alarms, pieces, spoken_numbers
from evals.name_matchers import Indic
from evals.run_alarms import cannot_judge, cut_offs, in_latin, load_readings, names_of, tails_of, telling, write_coverage
from evals.suite import Mark

CROWD = ["ROSE GARDEN FOODS", "SILVERLINE", "KAVERI TEXTILES", "ZENMARK", "BLUE ORBIT", "PQXX", "HARVEST MOON", "NEXORA", "OMEGA 7000",
         "కావేరి", "RED HOUSE"]
ALARMS = {m.name: m for _, m in name_alarms()}


@pytest.mark.parametrize("alarm, client, conflict", [
    ("sound: Indian respelling", "PHOOLWATI", "FULVATI"),
    ("sound: shared word, S for Z", "SIVA TOOLS", "ZIVA"),
    ("lookalike: capitals", "NOVA", "И0VA"),
    ("main word: rare run", "IVYCAP", "THE IVYLEAF"),
    ("main word: moved part", "MANKIND", "KINDPAN"),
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
    ("meaning: Indian words", "SONA", "BANGARAM BRAND"),
    ("short code", "DELHI PUBLIC SCHOOL", "DPS INTERNATIONAL"),
    ("sound: Indian accent", "VIVO", "BHIBHO"),
    ("sound: Indian accent", "VIVO", "ভিভো"),
    ("sound: shared word, Indian accent", "HORLICKS FOODS", "FURLEKS"),
    ("sound: digit read aloud", "EKTA", "1TA"),
    ("main word: moved syllables", "VOLINI", "LIVONI"),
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
    assert "555" in spoken_numbers("PAANCH SAU PACHPAN") and {"710", "17"} <= spoken_numbers("SEVEN TEN")
    words = SplitWords("", None, "best")
    words.fit(["KIDS SHOP", "PARK INN"] * 5)
    assert words.parted("KIDSPARK CARS") == "kids park cars"
    assert indian_sound("PHOTO") == indian_sound("FOTTO") and latin("СОСА") == "COCA"


def test_very_short_names_are_left_to_the_exact_rules():
    assert cannot_judge("main word: inside", "AB") and not cannot_judge("main word: inside", "TAJ")
    assert cannot_judge("main word: inside", "M") and not cannot_judge("short code", "M")
    assert cannot_judge("lookalike: drawn name", "టాటా") and not cannot_judge("Indian scripts", "టాటా")


def test_any_indian_letter_means_not_latin():
    assert not in_latin("श्रीराम सुपर 303") and not in_latin("P.D. मीला पान")
    assert in_latin("CAFÉ 303") and in_latin("СОСА") and in_latin("303")


def test_a_client_picture_takes_the_reading_of_the_corpus_picture():
    mark = {"id": "bg-1", "text": None, "image": "../open/images/0303-c1.png"}
    assert names_of(mark, {"0303-c1": {"names": ["G-STAR", "G-STAR", "!"]}}) == ["G-STAR"]
    assert names_of({"id": "x", "text": "ALEN + ALEN PINOL", "image": None}, {}) == ["ALEN", "ALEN PINOL"]


def test_smaller_lines_are_kept_apart_and_tags_dropped(tmp_path):
    row = {"id": 1, "names": ["KGK", "DIAMATRIX", "<table>", "Mati", "India"], "role": ["main", "other", "other", "other", "other"], "status": "text"}
    (tmp_path / "r.jsonl").write_text(json.dumps(row))
    entry = load_readings([tmp_path / "r.jsonl"])["1"]
    assert entry["names"] == ["KGK"] and "DIAMATRIX" in entry["lines"] and "<table>" not in entry["lines"]
    assert telling("DIAMATRIX", {"health", "care"}) and not telling("Health Care", {"health", "care"})
    assert telling("GREEN MIRACLE", {"green", "miracle"}) and not telling("PREMIUM QUALITY TEA", {"premium", "quality", "tea"})
    assert not telling("www.stanes.com", set())


def test_a_picture_nobody_read_counts_as_failed(tmp_path):
    marks = [{"id": "a", "text": None, "image": "a.png"}, {"id": "b", "text": None, "image": "b.png"}, {"id": "c", "text": "TATA", "image": None},
             {"id": "d", "text": None, "image": "d.png"}]
    readings = {"b": {"names": [], "lines": [], "status": "no_text"}, "d": {"names": [], "lines": [], "status": "failed"}}
    assert write_coverage(tmp_path / "c.csv", [ALARMS["short code"]], {"week": marks}, readings) == {"a", "d"}
    states = [r["state"] for r in csv.DictReader(open(tmp_path / "c.csv"))]
    assert states == ["failed", "cannot judge", "judged", "failed"]


def test_a_lone_indian_sign_stops_no_alarm():
    pytest.importorskip("indic_matching")
    signs = [Mark(str(c), chr(c)) for c in range(0x0900, 0x0D80)] + [Mark("t", "\u0bc7 TATA")]
    for alarm in [*ALARMS.values(), TwoWordIdea("x"), Indic("y")]:
        alarm.scores([Mark("c", "TATA"), Mark("d", "\u0bcd")], signs)


def test_broken_indian_text_does_not_stop_the_indian_script_alarm():
    pytest.importorskip("indic_matching")
    broken = ["்", "a்", "ி TATA", "\u200d", "\u0bba", "ॐ", "ௐ", "टाटा"]
    scores = Indic("x").scores([Mark("c", "TATA")], [Mark(str(i), n) for i, n in enumerate(broken)])
    assert scores[0, 7] > 0.8


# (alarm, client, application): each has to trip at the cut-offs that ship, among all the past journal names.
LIVE = [
    ("spelling: letters", "GLUCOVITA", "GLUVITA"),
    ("sound: Indian respelling", "PHOOLWATI", "FULVATI"),
    ("lookalike: capitals", "NOVA", "И0VA"),
    ("main word: moved part", "MANKIND", "KINDPAN"),
    ("main word: moved part", "WINTECH", "TECHWIN"),
    ("main word: same start", "IVYCAP VENTURES", "IVY GROWTH"),
    ("main word: inside, respelt", "CONTA LINX", "LYNXBET"),
    ("short code", "ZERO TO SIXTY", "0-60"),
    ("short code", "555", "PAANCH SAU PACHPAN"),
    ("short code", "501", "FIVE NOT ONE"),
    ("short code", "PATANJALI 108", "EK SAU AATH"),
    ("short code", "SF SPORT FITNESS", "SERENO FASHION"),
    ("Indian scripts: said aloud", "GLOBE", "ગ્લોબ"),
    ("meaning: Indian words", "NEELKAMAL", "BLUE LOTUS"),
    ("meaning: two-word ideas", "FULL MOON", "POORNIMA"),
]


@pytest.fixture(scope="module")
def shipped():
    folder = Path(__file__).resolve().parent.parent / "evals" / "alarm_data"
    return json.loads(gzip.decompress((folder / "journal-names.json.gz").read_bytes())), json.loads((folder / "cutoffs.json").read_text())


@pytest.mark.parametrize("alarm", sorted({a for a, _, _ in LIVE}))
def test_examples_trip_at_the_shipped_cut_offs(alarm, shipped):
    if alarm == "meaning: two-word ideas":
        pytest.importorskip("indic_matching")
    journal, shared = shipped
    cases = [(c, a) for name, c, a in LIVE if name == alarm]
    clients = [c for c, _ in cases]
    right = [Mark(str(i), n) for i, n in enumerate(journal + [a for _, a in cases])]
    matcher, seen = ALARMS.get(alarm) or TwoWordIdea(alarm), []
    tails = tails_of(matcher, clients, right, len(journal), lambda start, block: seen.append(block[:, len(journal):].copy()))
    cut = cut_offs(alarm, clients, tails, 0.2, len(journal), shared)
    missed = [(case, float(seen[0][i, i] / cut[i])) for i, case in enumerate(cases) if seen[0][i, i] < cut[i]]
    assert not missed
