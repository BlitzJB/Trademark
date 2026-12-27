"""The alarms added after reading the filings, on the reasons the filings give. Uses a small dictionary, not the full list."""
import csv
import json
import sys

import pytest

from evals import same_goods
from evals.build_dictionary import plain
from evals.filing_alarms import PLANTS, Dictionary, JoinedCode, Pinyin, SamePattern, Translated, filing_alarms
from evals.filing_picture_alarms import same_code

pytest.importorskip("nltk")
try:
    from nltk.corpus import wordnet
    wordnet.synsets("sun")
except LookupError:
    pytest.skip("needs the WordNet data: python -m nltk.downloader wordnet", allow_module_level=True)

WORDS = """Portuguese	corcel	steed|horse
Portuguese	nova	new
Portuguese	era	era|age
Afrikaans	sonop	sunrise
Hindi	machli	fish
Hindi	hathi	elephant
Hindi	cad	moon
Portuguese	botinas	boots
Tamil	tankam	gold
Tamil	cinkam	lion
Hindi	sher	lion
Hindi	aam	mango
Urdu	aftab	sun"""
OTHERS = ["ACME FOODS", "BLUE LOTUS", "GREEN VALLEY", "TATA SALT", "RAPID", "ZENITH", "ORBIT TOOLS", "PRIME"] * 10


@pytest.fixture(scope="module")
def dictionary(tmp_path_factory):
    path = tmp_path_factory.mktemp("words") / "words.tsv"
    path.write_text(WORDS + "\n", encoding="utf-8")
    return Dictionary(path)


def score(alarm, client, application):
    alarm.fit([*OTHERS, application])
    scores = alarm.compare([client])[0]
    return scores[-1], scores[:-1].max()


@pytest.mark.parametrize("client, application", [("CORCEL", "STEED COMPANY"), ("SUNRISE", "SONOP"), ("MERCANTIL NOVA ERA", "New Age Shop"),
                                                 ("FISH", "मछली"), ("ELEPHANT", "HAATHI"), ("MOON", "CHAND"),
                                                 ("GOLD", "THANGAM"), ("SHER", "SINGAM"), ("MANGO", "AAM"), ("SUN", "آفتاب")])
def test_translations(dictionary, client, application):
    own, others = score(Translated("meaning: dictionary", dictionary), client, application)
    assert own > 0.4 > others


def test_a_name_does_not_translate_to_itself_in_english(dictionary):
    assert score(Translated("meaning: dictionary", dictionary), "STEED", "HORSE")[0] == 0


def test_loose_matches_count_for_less(tmp_path):
    path = tmp_path / "words.tsv"
    path.write_text("Portuguese\tcorcel\tsteed\nPortuguese\tbotinas\tboots\nPortuguese\trara\ta|b|c|d|e|sword\nPortuguese\tespada\tsword\n", encoding="utf-8")
    alarm = Translated("meaning: dictionary", Dictionary(path))
    assert score(alarm, "CORCELBOTINAS", "STEED BOOTS")[0] > score(alarm, "CORCELBOTINAS", "STEED RUST")[0] / 0.6
    assert score(alarm, "SWORD", "ESPADA")[0] > score(alarm, "SWORD", "RARA")[0] > 0


def test_joined_consonants_are_kept():
    assert plain("सूर्य") == "सूर्य" and plain("prabhāt") == "prabhat"


def test_a_lone_tamil_sign_does_not_stop_the_run(dictionary):
    assert score(Translated("meaning: dictionary", dictionary), "FISH", "\u0bcd")[0] == 0


def test_same_pattern():
    assert score(SamePattern("meaning: same pattern"), "RED BULL", "PINKCOW")[0] > 0.5
    assert score(SamePattern("meaning: same pattern"), "RED BULL", "BULL RED")[0] < 0.5


def test_short_code_joined_to_a_word(dictionary):
    alarm = JoinedCode("short code: joined", dictionary)
    assert score(alarm, "MG SPORTS", "BOTINASMG")[0] > 0.6
    assert score(alarm, "MG SPORTS", "AMALGAM")[0] == 0


def test_every_alarm_catches_its_planted_conflict_and_says_why(dictionary):
    pytest.importorskip("pypinyin")
    alarms = filing_alarms(dictionary)
    assert {a.name for a in alarms} == set(PLANTS)
    whys = {}
    for alarm in alarms:
        assert score(alarm, *PLANTS[alarm.name])[0] > 0.4
        whys[alarm.name] = alarm.why(*PLANTS[alarm.name])
    assert whys["meaning: dictionary"] == "elephant: ELEPHANT = HAATHI"
    assert "BULL and COW" in whys["meaning: same pattern"]
    assert whys["short code: joined"] == "MG"
    assert whys["sound: Chinese"] == "ousilang"


def test_chinese_read_aloud():
    pytest.importorskip("pypinyin")
    assert score(Pinyin("sound: Chinese"), "欧司朗", "aosilang")[0] > 0.8
    assert score(Pinyin("sound: Chinese"), "OSRAM", "aosilang")[0] == 0


def test_same_code():
    share = {"2.9.8": 0.002, "26.1.1": 0.1}
    assert same_code(["2.9.8", "27.5.1"], ["2.9.8"], share) == 1
    assert same_code(["26.1.1"], ["26.1.1"], share) == 0
    assert same_code(["27.5.1"], ["27.5.1"], {}) == 0


def test_same_goods_keeps_only_the_same_class(tmp_path, monkeypatch):
    def lines(path, items):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")

    def table(path, header, *body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([header, *body]) + "\n", encoding="utf-8")
    lines(tmp_path / "corpus/open/marks.jsonl", [dict(id="c", classes=[5]), dict(id="a", classes=[5]), dict(id="b", classes=[9]), dict(id="d", classes=[])])
    lines(tmp_path / "corpus/open/pairs.jsonl", [dict(pair_id="ca", client_id="c", application_id="a"), dict(pair_id="cb", client_id="c", application_id="b"),
                                                dict(pair_id="cd", client_id="c", application_id="d")])
    lines(tmp_path / "corpus/background/clients-open.jsonl", [dict(id="w", brand="Tata", classes=[]), dict(id="v", brand="Tata", classes=[])])
    lines(tmp_path / "week/marks.jsonl", [dict(id=1, classes=["12"]), dict(id=2, classes=["30"])])
    lines(tmp_path / "classes.jsonl", [dict(id="w", classes=[12])])
    table(tmp_path / "loose/pairs.csv", "pair_id,alarm,tripped,score", "ca,sound: shared word,1,1.1", "cb,sound: shared word,1,1.2", "ca,meaning,1,1.3", "cd,sound: shared word,1,1.4", "cb,sound: shared word,na,")
    table(tmp_path / "loose/week.csv", "client_id,application_id,alarm,score", "w,1,sound: shared word,1.1", "w,2,sound: shared word,1.2", "v,1,sound: shared word,1.3", "v,2,sound: shared word,1.3")
    monkeypatch.setattr(sys, "argv", ["same_goods", str(tmp_path / "loose"), str(tmp_path / "out"), "--corpus", str(tmp_path / "corpus"),
                                      "--week", str(tmp_path / "week"), "--classes", str(tmp_path / "classes.jsonl")])
    same_goods.main()
    read = lambda name: list(csv.reader(open(tmp_path / "out" / name)))[1:]
    assert read("pairs.csv") == [["ca", "same goods, sound: shared word", "1", "1.1"], ["cb", "same goods, sound: shared word", "0", "1.2"], ["cd", "same goods, sound: shared word", "1", "1.4"], ["cb", "same goods, sound: shared word", "na", ""]]
    assert read("week.csv") == [["w", "1", "same goods, sound: shared word", "1.1"], ["v", "1", "same goods, sound: shared word", "1.3"]]
