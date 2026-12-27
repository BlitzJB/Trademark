from evals.well_known import entries, naming

TABLES = [
    [["S No.", None, "Trademark"], ["1", "ACORN for\nshoes", "Acorn Ltd", "1998 PTC 1"], ["", "", "Delhi"]],
    [["", "3.", "BLUE HERON FOODS", "The Registrar observed that the “Kes-\ntrel” is well known. 12 Acorn Road"]],
    [["1999", "not an entry"], ["4", "L’ORIOLE S.A.", "the mark L' ORIOLE"]],
]


def test_entries_run_over_rows_and_skip_unreadable_numbers():
    listed = entries(TABLES)
    assert [n for n, _ in listed] == [1, 3, 4]
    assert listed[0][1] == "1 ACORN for shoes Acorn Ltd 1998 PTC 1 Delhi"
    assert "not an entry" in listed[1][1]


def test_naming_offers_every_mention_for_a_person_to_read():
    listed = entries(TABLES)
    found = lambda brand: [n for n, _ in naming(brand, listed)]
    assert found("ACORN") == [1, 3]          # 3 is only an address
    assert found("Blueheron") == [3]
    assert found("KESTREL") == [3]           # split over two lines in the PDF
    assert found("L'ORIOLE") == [4]
    assert found("ACORNS A") == [] and found("KESTREL K") == [3]
    assert found("3") == []                  # the entry's own number
    assert found("CORN") == found("ORN") == found("™") == []
