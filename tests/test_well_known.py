import pytest

from evals.well_known import listed, marks

KNOWN = marks()


def test_every_entry_of_the_registry_is_there():
    assert sorted({int(entry) for entry, _, _ in marks()} | PICTURES) == list(range(1, 346))


PICTURES = {29, 30, 100, 131, 134, 158, 213, 221, 228, 232, 258, 290, 307, 342, 343}


@pytest.mark.parametrize("brand, entry", [
    ("KFC", "265"), ("DR. REDDY'S", "11"), ("Nescafé Classic", "162"), ("TATA SALT", "46"), ("BRIDGESTONE B", "277"), ("घड़ी", "114"),
    ("BLUEDART", "263"), ("KitKat Chunky", "28"), ("L’Oréal", "208"), ("DOMINO'S", None), ("TATAMI", None), ("घडा", None), ("0", None), ("™", None),
])
def test_a_client_is_found_by_its_house_mark(brand, entry):
    found = [e for e, _ in listed(brand, KNOWN)]
    assert (entry in found) if entry else not found
