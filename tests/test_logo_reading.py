import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from logo_reading.reader import Line, LogoReader, at_a_glance, key, readings, split_by_size


def test_key_keeps_indian_vowel_signs_and_drops_punctuation():
    assert key("Dr. Organik's") == "drorganiks"
    assert key("कुंथु") != key("कथ")


def test_lookalike_lettering():
    assert at_a_glance("WQVV") == "wow"
    assert at_a_glance("VISHVA") is None
    assert at_a_glance("1951") is None


def test_largest_line_comes_first_and_lines_are_also_joined():
    view = [Line("SMART", 0.9, 0.1, "normal"), Line("ZORVEX", 0.9, 0.4, "normal")]
    assert readings([view])[:2] == ["ZORVEX", "SMART ZORVEX"]


def test_stray_strokes_are_dropped_unless_they_are_all_there_is():
    assert "G" not in readings([[Line("G", 0.9, 0.5, "normal"), Line("ULI", 0.9, 0.3, "normal")]])
    assert readings([[Line("S", 0.9, 0.5, "normal")]]) == ["S"]


def test_line_is_cut_where_letters_change_size():
    font = ImageFont.load_default(90)
    small = ImageFont.load_default(50)
    image = Image.new("RGB", (560, 110), "white")
    draw = ImageDraw.Draw(image)
    draw.text((10, 95), "O H B", font=font, fill="black", anchor="ls")
    middle = 10 + draw.textlength("O H B", font=font) + 12
    draw.text((middle, 95), "E R G", font=small, fill="black", anchor="ls")
    big, rest = split_by_size(np.asarray(image))
    assert abs(big.shape[1] - middle) < 20
    assert split_by_size(np.asarray(image)[:, : int(middle) - 5]) is None


def test_unreadable_file_is_reported_not_treated_as_blank(tmp_path):
    broken = tmp_path / "x.png"
    broken.write_bytes(b"not a picture")
    result = LogoReader.__new__(LogoReader).read(broken)
    assert result.status == "failed" and result.error
