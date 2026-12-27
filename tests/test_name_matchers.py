import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("numba")
pytest.importorskip("panphon")
pytest.importorskip("espeakng_loader")

from evals.name_matchers import name_matchers
from evals.suite import Mark

CROWD = ["ROSE GARDEN FOODS", "SILVERLINE", "KAVERI TEXTILES", "ZENMARK", "BLUE ORBIT", "PQXX", "HARVEST MOON", "NEXORA"]
MATCHERS = {m.name: m for m in name_matchers()}


def closest(matcher, client, conflict):
    applications = [Mark(str(i), n) for i, n in enumerate([*CROWD, conflict])]
    return int(np.nanargmax(MATCHERS[matcher].scores([Mark("c", client)], applications)[0])) == len(CROWD)


@pytest.mark.parametrize("matcher, client, conflict", [
    ("2-4 letter runs, no spaces", "RED BULL", "REDBULL"),
    ("English pronunciation runs", "FONE", "PHONE"),
    ("letter shapes, capitals", "WOW", "WQVV"),
    ("lookalike letters folded", "WOW", "WQVV"),
    ("rarest shared word", "IVYCAP VENTURES", "IVY GROWTH"),
    ("main word inside", "TAJ", "ROYALTAJ"),
    ("initials", "CABLE NEWS NETWORK", "CNN"),
])
def test_finds_its_kind(matcher, client, conflict):
    assert closest(matcher, client, conflict)


@pytest.mark.parametrize("name", list(MATCHERS))
def test_scores_shape_and_blanks(name):
    scores = MATCHERS[name].scores([Mark("a", "TATA"), Mark("b", None)], [Mark("x", "TATA SALT"), Mark("y", None), Mark("z", "NEXORA")])
    assert scores.shape == (2, 3)
    assert np.isnan(scores[1]).all() and np.isnan(scores[:, 1]).all()
    assert not np.isnan(scores[0, [0, 2]]).any()
