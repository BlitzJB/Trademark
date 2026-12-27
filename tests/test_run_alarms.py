"""One small run from start to finish, with every trip it should give written out."""
import csv
import gzip
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

pytest.importorskip("numba")
pytest.importorskip("panphon")
pytest.importorskip("espeakng_loader")

from evals import run_alarms
from evals.alarms import PLANTS, ShortCode, name_alarms
from evals.name_matchers import SavedVectors

DATA = ROOT / "evals" / "alarm_data"
ALARMS = "spelling: letters,short code,moved part,family stem"
MARKS = [
    ("c1", "GLUCOVITA", False), ("a1", "GLUVITA", False),                         # letters, above the cut-off but under twice it
    ("a2", "ZEBRA KITCHENS", False),                                              # nothing
    ("c3", None, True), ("a3", None, True),                                       # names only in the pictures
    ("c4", "MANKIND", False), ("a4", "KINDPAN", False),
    ("a5", None, True),                                                           # a picture without words
    ("c6", "THE TIMES OF INDIA", False), ("a6", "TOI", False),
    ("a7", "ROSE GARDEN", True),                                                  # the conflict is in the smaller line only
]
PAIRS = {"p1": ("c1", "a1"), "p2": ("c1", "a2"), "p3": ("c3", "a3"), "p4": ("c4", "a4"), "p5": ("c1", "a5"), "p6": ("c6", "a6"), "p7": ("c1", "a7"), "p8": ("c4", "a7")}
READINGS = {"c3": (["PATANJALI 555"], ["main"]), "a3": (["PAANCH SAU PACHPAN"], ["second"]), "a5": ([], []), "a7": (["ROSE GARDEN", "GLUCOVITTA", "KINDPAN"], ["main", "other", "other"]),
            "w2": (["MCSLEEP"], ["main"])}


def lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def mark(id, text, image, **more):
    return {"id": id, "text": text, "image": f"{id}.png" if image else None, **more}


@pytest.fixture
def folder(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    shutil.copy(DATA / "cutoffs.json", models)
    (models / "journal-names.json").write_bytes(gzip.decompress((DATA / "journal-names.json.gz").read_bytes()))
    lines(tmp_path / "corpus/open/marks.jsonl", [mark(*m) for m in MARKS])
    lines(tmp_path / "corpus/open/pairs.jsonl", [{"pair_id": p, "client_id": c, "application_id": a} for p, (c, a) in PAIRS.items()])
    lines(tmp_path / "corpus/background/clients-open.jsonl", [mark("b1", "ZORVEXA", False), mark("b2", "MCDONALD'S", False, also=["MC-", "RONALD"])])
    lines(tmp_path / "week/marks.jsonl", [mark("w1", "ZORVEXO", False), mark("w2", None, True), mark("w3", "BLUE KETTLE HOUSE", False)])
    lines(tmp_path / "readings.jsonl", [{"id": i, "names": n, "role": r, "status": "text" if n else "no_text"} for i, (n, r) in READINGS.items()])
    return tmp_path


def run(folder, monkeypatch, *more, alarms=ALARMS, **options):
    monkeypatch.setattr(sys, "argv", ["run_alarms", "--models", str(folder / "models"), "--corpus", str(folder / "corpus"), "--week", str(folder / "week"),
                                      "--out", str(folder / "out"), "--readings", str(folder / "readings.jsonl"), "--alarms", alarms, *more])
    run_alarms.main(**options)


def rows(folder, name, budget="2-0.2"):
    with open(folder / "out" / budget / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_every_expected_trip_and_no_other(folder, monkeypatch):
    run(folder, monkeypatch)
    pairs = {(r["pair_id"], r["alarm"]): r for r in rows(folder, "pairs.csv")}
    assert {k for k, r in pairs.items() if r["tripped"] == "1"} == {
        ("p1", "spelling: letters"), ("p3", "short code"), ("p4", "main word: moved part"), ("p6", "short code"), ("p7", "spelling: letters")}
    assert {r["alarm"] for r in pairs.values()} == {"spelling: letters", "short code", "main word: moved part", "family stem"}
    assert 1 <= float(pairs["p1", "spelling: letters"]["score"]) < 2
    assert [pairs["p3", "short code"][k] for k in ("client_name", "client_from", "application_name", "application_from", "shared")] == [
        "PATANJALI 555", "main", "PAANCH SAU PACHPAN", "second", "token 555"]
    assert pairs["p4", "main word: moved part"]["shared"] == "kind"
    assert pairs["p7", "spelling: letters"]["application_from"] == "other"
    assert pairs["p5", "short code"]["tripped"] == "na" and "application" in pairs["p5", "short code"]["reason"]
    assert pairs["p8", "main word: moved part"]["tripped"] == "0"                 # smaller lines are for three alarms only
    assert all(pairs[p, "family stem"]["tripped"] == "na" for p in PAIRS)

    week = {(r["client_id"], r["application_id"], r["alarm"]): r for r in rows(folder, "week.csv")}
    assert set(week) == {("b1", "w1", "spelling: letters"), ("b2", "w2", "family stem")}
    assert week["b2", "w2", "family stem"]["client_from"] == "listed" and week["b2", "w2", "family stem"]["shared"] == "mcsleep"


def test_an_unread_picture_fails_unless_that_mark_is_accepted(folder, monkeypatch):
    kept = [json.loads(line) for line in open(folder / "readings.jsonl", encoding="utf-8")]
    lines(folder / "readings.jsonl", [r for r in kept if r["id"] != "w2"])
    with pytest.raises(SystemExit):
        run(folder, monkeypatch)
    assert not (folder / "out/2-0.2/pairs.csv").exists()
    accepted = folder / "accepted.txt"
    accepted.write_text("a5\n")
    with pytest.raises(SystemExit):
        run(folder, monkeypatch, "--accept-failed", str(accepted))
    accepted.write_text("w2\n")
    run(folder, monkeypatch, "--accept-failed", str(accepted))
    assert (folder / "out/2-0.2/pairs.csv").exists()


def test_a_reading_that_saw_text_but_gave_no_name_fails(folder, monkeypatch):
    kept = [json.loads(line) for line in open(folder / "readings.jsonl", encoding="utf-8")]
    lines(folder / "readings.jsonl", [{**r, "names": [], "role": []} if r["id"] == "a3" else r for r in kept])
    with pytest.raises(SystemExit):
        run(folder, monkeypatch)


def test_a_dead_alarm_fails_the_run(folder, monkeypatch, capsys):
    monkeypatch.setattr(ShortCode, "compare", lambda self, names: np.zeros((len(names), self.total)))
    with pytest.raises(SystemExit):
        run(folder, monkeypatch, alarms="short code")
    assert "the conflict planted for it" in capsys.readouterr().err


def test_every_alarm_has_a_planted_conflict():
    ours = {m.name for _, m in name_alarms()} | {"lookalike: drawn name", "Indian scripts", "meaning: two-word ideas", *run_alarms.EMBEDDED}
    assert ours | {run_alarms.WEAK_SIGNS} == set(PLANTS)


def test_the_shipped_cut_offs_cover_every_alarm_and_budget_in_use():
    shared = json.loads((DATA / "cutoffs.json").read_text())
    for nets, narrow in ((2, 0.2), (8, 8), (20, 8), (4, 1)):
        for alarm in set(PLANTS) - {run_alarms.WEAK_SIGNS}:
            assert f"{run_alarms.budget_for(alarm, (nets, narrow)):g}" in shared[alarm]


def test_a_client_with_few_close_names_gets_a_lower_cut_off_of_its_own():
    tails = np.tile(np.linspace(0.6, 0.3, run_alarms.KEPT, dtype=np.float32), (2, 1))
    cut = run_alarms.cut_offs("spelling: letters", ["ZORVEXA", "टाटा"], tails, 0.2, 33476, {"spelling: letters": {"0.2": 0.9}})
    assert cut[0] == tails[0, 2] and cut[1] == pytest.approx(0.9)                 # 0.2 a week is the second or third of 33,476


def test_weak_signs_add_up_over_kinds_of_alarm_not_over_alarms():
    signs = run_alarms.WeakSigns({a: [1, 2, 3] for a in ("spelling: a", "spelling: b", "sound: a", "family stem")})
    for alarm, score in (("spelling: a", 2.5), ("spelling: b", 1.5), ("sound: a", 9), ("family stem", 9)):
        signs.add(alarm, np.array([0, score]))
    assert list(signs.total(0)) == [0, 5] and signs.why(0, 1) == "sound 3, spelling 2"


def test_a_second_line_in_a_clients_own_logo_is_not_its_name():
    logo, readings = {"id": "x", "text": None, "image": "x.png"}, {"x": {"names": ["TAJ", "HOTELS RESORTS"], "roles": {"TAJ": "main", "HOTELS RESORTS": "second"}}}
    assert list(run_alarms.named(logo, readings, client=True)) == ["TAJ"] and len(run_alarms.named(logo, readings)) == 2


def test_a_run_stopped_while_saving_vectors_is_noticed(tmp_path):
    (tmp_path / "names.json").write_text('["A", "B"]')
    np.save(tmp_path / "m.npy", np.zeros((3, 4)))
    with pytest.raises(ValueError, match="stopped while saving"):
        SavedVectors(tmp_path, "m")
