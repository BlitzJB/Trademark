import numpy as np
import pytest

pytest.importorskip("cv2")
from PIL import Image, ImageDraw

from evals.visual_alarms.alarms import unjudged
from evals.visual_alarms.common import fingerprint
from evals.visual_alarms.describe import busy
from evals.visual_alarms.details import points, shared, turns
from evals.visual_alarms.figures import figure_views, read
from evals.visual_alarms.packs import CUTOFF as PACK_CUTOFF, PackLook, pack_scores, run as run_packs
from evals.visual_alarms.scores import Data, Mark, best, cutoff, normal, same_object, same_thing_check, spread
from evals.visual_alarms.views import pieces, plain, plain_views, square, views, windows


def logo(ink="black", paper="white"):
    """A disc on the left and a bar of "lettering" on the right."""
    image = Image.new("RGB", (300, 100), paper)
    draw = ImageDraw.Draw(image)
    draw.ellipse([10, 20, 70, 80], fill=ink)
    draw.rectangle([110, 40, 290, 60], fill=ink)
    return image


LETTERING = [[[108, 38], [292, 38], [292, 62], [108, 62]]]


def test_painting_out_the_words_leaves_only_the_symbol():
    drawing = np.asarray(views(logo(), LETTERING, ["art"])["art"])
    assert drawing.shape[1] < 80  # the bar is gone, so what is left is as wide as the disc


def test_words_only_logo_has_no_drawing():
    image = Image.new("RGB", (200, 60), "white")
    ImageDraw.Draw(image).rectangle([20, 20, 180, 40], fill="black")
    looks = views(image, [[[15, 15], [185, 15], [185, 45], [15, 45]]], ["full", "art", "sym0", "txt"])
    assert set(looks) == {"full", "txt"}


def test_plain_style_ignores_colour_and_light_on_dark():
    a, b = np.asarray(plain(logo()), float), np.asarray(plain(logo("yellow", "navy")), float)
    assert np.abs(a - b).mean() < 1


def test_symbol_read_as_letters_is_still_a_piece():
    boxes = LETTERING + [[[8, 18], [72, 18], [72, 82], [8, 82]]]  # the reader took the disc for an O
    found = pieces(logo(), boxes)
    assert "k0" in found and abs(found["k0"].width - found["k0"].height) <= 2
    assert {"b0", "b1"} <= set(found)


def test_blank_and_tiny_pictures_do_not_crash():
    for image in (Image.new("RGB", (40, 40), "white"), Image.new("RGB", (3, 2), "red")):
        assert "full" in views(image, [], ["full", "art", "sym0", "c0", "L"])
        assert "bfull" in plain_views(image, [])
        assert square(image).width == square(image).height


def test_best_takes_the_highest_look_and_marks_without_looks_are_unknown():
    a, b = np.eye(3, dtype=np.float32), np.eye(3, dtype=np.float32)
    s = best(a, np.array([0, 0, 2]), 3, b, np.array([0, 1, 1]), 2)
    assert s[0].tolist() == [1, 1] and s[2].tolist() == [0, 1] and np.isnan(s[1]).all()


def test_cutoff_gives_the_asked_number_of_neutral_trips():
    neutral = np.random.default_rng(0).normal(size=(50, 400))
    neutral[3, 5] = np.nan
    assert (neutral > cutoff(neutral, 2)).sum() == 100


def test_normalising_takes_out_marks_that_are_like_everything():
    rng = np.random.default_rng(1)
    s = rng.normal(size=(30, 500)) * 0.01
    s[0] += 0.5  # a very plain client mark
    z = normal(s, spread(s, 50), spread(s.T, 20))
    assert (s[0] > s[1:].max()).all()  # raw, it beats every other mark on everything
    assert abs(z[0].mean() - z[1:].mean()) < 4  # normalised, the lead is gone from its own side


def test_a_figure_touching_other_ink_is_cut_out_by_colour():
    image = Image.new("RGB", (300, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 80, 280, 120], fill="black")
    draw.ellipse([110, 40, 190, 160], fill="red")
    alone = [np.asarray(v) for k, v in figure_views(image).items() if k.startswith("f")]
    assert any(1.3 < a.shape[0] / a.shape[1] < 1.7 for a in alone)  # the red oval without the bar


def test_boxes_from_the_model_survive_a_cut_off_answer():
    answer = '[{"what": "Leaping Cat", "bbox_2d": [100, 200, 500, 600]}, {"what": "sun", "bbox_2d": [10,'
    assert read(answer) == [("leaping cat", (100.0, 200.0, 500.0, 600.0))]
    assert {"g0", "m0"} <= set(figure_views(logo(), '[{"what": "disc", "bbox_2d": [20, 150, 260, 850]}]'))
    assert read(None) == read("[]") == []


def test_saved_scores_are_tied_to_their_input(tmp_path):
    (tmp_path / "a").write_text("week 1"), (tmp_path / "b").write_text("week 2")
    first, second = fingerprint(tmp_path / "a"), fingerprint(tmp_path / "b")
    assert first != second


def test_a_mark_without_a_vector_stops_the_run():
    data = Data.__new__(Data)
    data.every_mark = lambda: [Mark("1", "logo", None), Mark("2", None, "NAME")]
    data.require("model", {"logo"}, {"NAME"})
    for pictures, names in ((set(), {"NAME"}), ({"logo"}, set())):
        with pytest.raises(SystemExit):
            data.require("model", pictures, names)


def test_a_pair_no_check_could_score_is_reported_with_a_reason():
    data = Data.__new__(Data)
    data.marks = {"a": Mark("a", "x", None), "b": Mark("b", "y", None), "t": Mark("t", None, "ACME")}
    data.pairs = [{"pair_id": p, "client_id": c, "application_id": a} for p, c, a in (("scored", "a", "b"), ("not", "b", "a"), ("typed", "t", "t"))]
    found = unjudged(data, {("scored", "idea"): -1.0}, {"idea": {"some check": ["II"]}})
    assert [(p, alarm) for p, alarm, _ in found] == [("not", "idea")] and found[0][2]


def test_a_device_is_found_on_a_busy_pack_by_its_details_and_not_without_it():
    rng = np.random.default_rng(0)

    def noise(size, shapes):
        image = Image.new("RGB", size, "white")
        for _ in range(shapes):
            x, y = (int(rng.integers(0, s)) for s in size)
            ImageDraw.Draw(image).polygon([(x + int(a), y + int(b)) for a, b in rng.integers(-30, 30, (4, 2))], fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
        return image
    device, pack = noise((200, 200), 40), noise((500, 400), 200)
    with_device = pack.copy()
    with_device.paste(device.resize((120, 120)), (300, 90))
    assert shared(points(device, 400), points(with_device, 2500)) > 10
    assert shared(points(device, 400), points(pack, 2500)) < 5


def test_windows_cover_a_pack_and_skip_blank_parts():
    image = Image.new("RGB", (400, 400), "white")
    ImageDraw.Draw(image).rectangle([300, 300, 390, 390], fill="red")
    found = windows(image)
    assert 0 < len(found) < 20 and all(v.width == v.height for v in found.values())


def test_same_object_only_speaks_about_logos_that_show_the_same_thing():
    marks = [Mark(k, k, None) for k in "abc"]
    f = same_object(lambda c, a: np.zeros((len(c), len(a))), {"a": {"lion"}, "b": {"lion", "crown"}})
    assert f.only(marks, marks).tolist() == [[True, True, False], [True, True, False], [False, False, False]]


def test_details_are_found_mirrored_and_in_negative():
    rng = np.random.default_rng(1)
    image = Image.new("RGB", (300, 300), "white")
    for _ in range(60):
        x, y = rng.integers(0, 300, 2)
        ImageDraw.Draw(image).polygon([(x + int(a), y + int(b)) for a, b in rng.integers(-30, 30, (4, 2))], fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    a, device = np.asarray(image), points(image, 400)
    for changed in (255 - a, a[:, ::-1]):
        pack = points(Image.fromarray(changed.copy()), 2500)
        assert max(shared(t, pack) for t in turns(device)) > 30 > 2 * shared(device, pack)


def test_a_picture_without_details_is_unknown_and_not_zero():
    blank = points(Image.new("RGB", (50, 50), "white"), 400)
    assert np.isnan(shared(blank, blank))


def test_an_answer_cut_off_before_the_type_counts_as_a_pack():
    assert busy('{"text": "NET WT 500 G INGREDIENTS', [])
    assert not busy('{"text": "", "type": "symbol only"}', [])


def test_the_same_rare_thing_on_the_same_goods_scores_and_on_other_goods_does_not(monkeypatch):
    monkeypatch.setattr("evals.visual_alarms.scores.objects", lambda data: {"a": {"lion"}, "b": {"lion", "leaf"}, "c": {"leaf"}})
    data = Data.__new__(Data)
    data.neutral = {"I": [Mark("n1", "a", None)] + [Mark(f"n{i}", "c", None) for i in range(2, 12)]}
    score = lambda x, y, one=(5,), two=(5,): same_thing_check(data)([Mark("x", x, None, frozenset(one))], [Mark("y", y, None, frozenset(two))])[0, 0]
    assert score("a", "b") > score("b", "c") >= 0
    assert score("a", "b", two=(25,)) == 0 and score("a", "b", two=()) == score("a", "b")
    assert np.isnan(score("a", "nothing listed"))


def test_two_packs_must_be_closer_to_each_other_than_to_other_packs():
    rng = np.random.default_rng(0)
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)
    usual = rng.normal(size=64) * 3  # what every pack has in common
    past, ours = unit(usual + rng.normal(size=(100, 64))), rng.normal(size=64)
    client, copy, other = unit(usual + ours)[None], unit(usual + ours + 0.3 * rng.normal(size=64))[None], unit(usual + rng.normal(size=64))[None]
    assert (client @ other.T).item() > 0.8  # alike in themselves
    assert pack_scores(client, copy, past).item() > PACK_CUTOFF > pack_scores(client, other, past).item()
    with pytest.raises(SystemExit):
        pack_scores(client, copy, past[:5])


def pack_look(monkeypatch, classes=(30,), declared=()):
    """The alarm on made-up marks: p1 and p2 are the same pack, l1 and l2 the same logo and nearly that pack, "word" has no picture."""
    pack, logo = '{"type": "pack or label"}', '{"type": "symbol and words"}'
    look = PackLook.__new__(PackLook)
    look.said, look.declared = {"p1": pack, "p2": pack, "l1": logo, "l2": logo}, set(declared)
    look.scores = lambda clients, applications: np.full((len(clients), len(applications)), PACK_CUTOFF + 1)
    monkeypatch.setattr("evals.visual_alarms.packs.PackLook", lambda data: look)
    data = Data.__new__(Data)
    data.marks = {k: Mark(k, k, None, frozenset(classes if k == "p2" else [30])) for k in ("p1", "p2", "l1", "l2")} | {"word": Mark("word", None, "ACME")}
    data.pairs = [{"pair_id": f"{c}/{a}", "client_id": c, "application_id": a} for c in ("p1", "l1", "word") for a in ("p2", "l2", "word")]
    data.watch, data.week = [data.marks[k] for k in ("p1", "l1", "word")], [data.marks[k] for k in ("p2", "l2", "word")]
    pairs, week = run_packs(data)
    return {p: (tripped, reason) for p, _, tripped, _, reason in pairs}, [(c, a) for c, a, _, _ in week]


def test_the_pack_alarm_speaks_when_either_picture_is_a_pack_and_says_why_not(monkeypatch):
    pairs, week = pack_look(monkeypatch)
    assert pairs["p1/p2"] == pairs["p1/l2"] == pairs["l1/p2"] == (1, "")
    assert pairs["l1/l2"] == ("na", "neither picture is a pack") and pairs["word/p2"][0] == pairs["p1/word"][0] == "na" and pairs["word/p2"][1]
    assert week == [("l1", "p2"), ("p1", "l2"), ("p1", "p2")]


def test_a_client_record_that_says_pack_wins_over_the_vision_model(monkeypatch):
    pairs, week = pack_look(monkeypatch, declared=["l1"])
    assert pairs["l1/l2"] == (1, "") and ("l1", "l2") in week


def test_the_pack_alarm_leaves_other_goods_alone_but_not_unknown_goods(monkeypatch):
    pairs, week = pack_look(monkeypatch, [7])
    assert pairs["p1/p2"] == (0, "other goods") and ("p1", "p2") not in week
    pairs, week = pack_look(monkeypatch, [])
    assert pairs["p1/p2"] == (1, "") and ("p1", "p2") in week
