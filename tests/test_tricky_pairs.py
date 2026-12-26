import json
import random

import pytest
from PIL import Image, ImageDraw

from tricky_pairs import names
from tricky_pairs.build import build
from tricky_pairs.logos import LOGO_CHANGES, change_logo

SEEDS = ["DHANLAXMI BANK", "Vivian Conveyors", "VERITASK", "SAUBHAGYE", "Fable & Fizz", "PHONIQ",
         "MANDAR SPICES", "TULSI RETAIL", "CRUZEON", "Quickmart Foods"]


def logo(second="crimson"):
    image = Image.new("RGB", (300, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.polygon([(40, 220), (40, 40), (200, 220)], fill="navy")
    draw.ellipse((170, 40, 250, 120), fill=second)
    return image


@pytest.mark.parametrize("category", names.NAME_CHANGES)
def test_name_changes_differ_from_the_seed_and_repeat_with_the_same_seed(category):
    changed = [names.change_name(category, text, random.Random(7)) for text in SEEDS]
    assert changed == [names.change_name(category, text, random.Random(7)) for text in SEEDS]
    assert any(changed)
    assert all(new is None or new.casefold() != text.casefold() for new, text in zip(changed, SEEDS))


def test_spacing_keeps_every_letter():
    changed = [(text, names.change_name("name/spacing", text, random.Random(2))) for text in SEEDS]
    assert all(names.key(new) == names.key(text) for text, new in changed if new)


def test_shared_core_keeps_the_distinctive_word():
    new = names.change_name("name/shared-core", "MANDAR SPICES", random.Random(1))
    assert new.split()[0] == "MANDAR" and "SPICES" not in new


@pytest.mark.parametrize("category", LOGO_CHANGES)
def test_logo_changes_give_a_new_picture(category):
    options = {"name": "VERITASK"} if category == "logo/other-name" else {}
    out = change_logo(category, logo(), random.Random(3), **options)
    assert out.mode == "RGB" and out.tobytes() != logo().tobytes()


def test_mirroring_a_symmetric_logo_is_refused():
    image = Image.new("RGB", (300, 300), "white")
    ImageDraw.Draw(image).ellipse((40, 40, 260, 260), fill="navy")
    assert change_logo("logo/mirror", image, random.Random(1)) is None


def write_marks(folder, prefix, texts, picture):
    (folder / "images").mkdir(parents=True)
    picture.save(folder / "images" / f"{prefix}.png")
    rows = [{"id": f"{prefix}{i}", "text": text, "image": None, "classes": [35], "goods": "Shops",
             "source": "india-journal", "source_ref": str(i)} for i, text in enumerate(texts)]
    rows.append({**rows[0], "id": f"{prefix}logo", "text": None, "image": f"images/{prefix}.png"})
    (folder / "marks.jsonl").write_text("\n".join(map(json.dumps, rows)))


def test_build_writes_consistent_records(tmp_path):
    write_marks(tmp_path / "clients", "c", SEEDS, logo())
    write_marks(tmp_path / "pool", "p", ["OTHER BANK", "NORTHWIND FOODS"], logo("green"))
    out = tmp_path / "out"
    build(tmp_path / "clients", tmp_path / "pool", out, per_category=3)

    marks, pairs = ([json.loads(line) for line in (out / name).read_text(encoding="utf-8").splitlines()]
                    for name in ("marks.jsonl", "pairs.jsonl"))
    ids = {m["id"] for m in marks}
    clients = {p["client_id"] for p in pairs}
    assert len(ids) == len(marks)
    assert {"p0", "p1", "plogo"} <= ids
    assert all((out / m["image"]).exists() for m in marks if m["image"])
    assert all(p["application_id"] in ids - clients for p in pairs)
    assert {p["category"].split("/")[0] for p in pairs} == {"name", "cross", "logo", "negative"}
    assert all(p["label"] == (not p["category"].startswith("negative")) for p in pairs)
