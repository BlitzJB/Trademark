import io
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import corpus_ingest
import journal_export
import journal_sources
import publication_layout

HEADER = """आवेदन सं/Application Number: 7085250
आवेदन/Date of Filing:
17-03-2025
Intellectual Property INDIA
जनल/Journal Number: 2291
जनल/Journal Publication Date:
14/12/2026
TRADE MARKS PUBLICATION DETAILS
आवेदन/Application Details:
व/ Proprietor/Applicant
ACME GMBH
व का पता/
Proprietor/Applicant Address
1 High Street
Berlin
आवेदक / Type of Applicant
Body Incorporate
वग/Class
"""
FOOTER = """तब से/ Used Since
Proposed to be Used
क्षे / Jurisdiction
IR DIVISION
शत / Condition And
Restriction
N/A
International Registration No.
1859847
Priority Details
Application No.: 30 2024
Country: DE
िव
ािपत/Advertised Trade Mark
"""


@pytest.fixture(autouse=True)
def in_empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_parses_an_application_that_spans_pages():
    first = HEADER + "99 (Multi-Class)\nव/ Description of\nGoods/Services\nClass 9: Radios\n341\n"
    second = "and clocks\nClass 42: Design\n" + FOOTER + "BLUE\n1969\n342\n"
    record = publication_layout.parse_application([first, second])
    assert record == {
        "application_number": "7085250",
        "application_date": "17/03/2025",
        "journal_no": "2291",
        "journal_date": "14/12/2026",
        "class": "9,42",
        "proprietor_name": "ACME GMBH",
        "address": "1 High Street Berlin",
        "entity_type": "Body Incorporate",
        "usage_details": "Proposed to be Used",
        "location_of_use": "IR DIVISION",
        "goods_services": "Class 9: Radios and clocks Class 42: Design",
        "additional_notes": "Priority: Application No.: 30 2024 Country: DE",
        "international_reg_no": "1859847",
        "mark_text": "BLUE 1969",
    }


def test_label_split_by_a_page_break():
    first = HEADER + "5\nव/ Description of\nClass 5: Pills\n12\n"
    second = "Goods/Services\nand creams\n" + FOOTER + "13\n"
    record = publication_layout.parse_application([first, second])
    assert record["goods_services"] == "Class 5: Pills and creams"


def test_goods_label_of_the_first_issue_in_this_layout():
    page = HEADER + "99 (Multi-Class)\nव/ Description of Goods\nClass 9: Radios\n" + FOOTER + "A\n1\n"
    record = publication_layout.parse_application([page])
    assert (record["class"], record["goods_services"]) == ("9", "Class 9: Radios")


class Page:
    def __init__(self, number, text):
        self.number, self.text = number, text

    def get_text(self, _):
        return self.text

    def search_for(self, _):
        return []

    def get_image_info(self, xrefs):
        return []


def test_notices_after_the_last_mark_are_not_part_of_it():
    body = HEADER + "5\nव/ Description of\nGoods/Services\nClass 5: Pills\n" + FOOTER
    texts = ["Trade Marks Journal No: 2291\nCLASS 5\n1\n",
             body + "2\n", "BLUE\n3\n",  # the mark did not fit on its page
             "CORRIGENDA\nAPPL NO\n882321\n4\n", body + "RED\n5\n", "NOTICE\n6\n"]
    pages = [Page(number, text) for number, text in enumerate(texts)]
    found = [(record["mark_text"], number)
             for record, number, _ in publication_layout.iter_applications(pages)]
    assert found == [("BLUE", 1), ("RED", 4)]


def test_image_only_mark_has_no_text():
    page = HEADER + "5\nव/ Description of\nGoods/Services\nClass 5: Pills\n" + FOOTER + "12\n"
    record = publication_layout.parse_application([page])
    assert record["class"] == "5"
    assert record["mark_text"] is None


def test_file_only_sees_its_own_applications():
    journal_sources.record_source_applications("new.pdf", ["2", "4"])
    journal_sources.record_source_applications("empty.pdf", [])
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (n TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [("1",), ("2",), ("3,4",), ("22",)])

    def rows(source, limit=100):
        return journal_sources.rows_from_source(conn.execute("SELECT n FROM t"), source, limit)

    assert rows("new.pdf") == [("2",), ("3,4",)]
    assert rows("new.pdf", limit=1) == [("2",)]
    assert rows("empty.pdf") == []


def make_corpus(root):
    for name, content in {"2292/Class 1-9.pdf": b"a", "2278/CLASS 17 - 32.pdf": b"b",
                          "2292/Notice.pdf": b"c", "2292/Class 10-18.pdf": b"d",
                          "wipo/export.csv": b"e", "manifest.json": b"{}"}.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def test_replay_is_ordered_resumable_and_reports_problems(tmp_path):
    make_corpus(tmp_path / "corpus")
    read = []
    broken = {"Class 10-18.pdf"}

    def reader(path):
        name = Path(path).name
        read.append(name)
        if name == "Notice.pdf":
            raise journal_sources.NoApplicationsFound("none")
        if name in broken:
            raise ValueError("bad file")
        journal_sources.record_source_applications(path, [name])

    def replay():
        read.clear()
        outcome = corpus_ingest.ingest(corpus_ingest.corpus_files(tmp_path / "corpus"),
                                       {".pdf": reader})
        return {status: [p.name for p in paths] for status, paths in outcome.items() if paths}

    assert replay() == {"done": ["CLASS 17 - 32.pdf", "Class 1-9.pdf"],
                        "empty": ["Notice.pdf"], "failed": ["Class 10-18.pdf"],
                        "unsupported": ["export.csv"]}
    assert read[0] == "CLASS 17 - 32.pdf"

    broken.clear()
    assert replay()["done"] == ["Class 10-18.pdf"]
    assert "Class 1-9.pdf" not in read


INDEX = r"""<tr><td>1</td> <td>2292</td> <td>21/12/2026</td> <td>21/12/2026</td>
<td><input type="hidden" name="FileName" value="docs\2292\Class 1-9.pdf" />
<input type="hidden" name="FileName" value="docs\2292\Notice.pdf" /></td></tr>
<tr><td>2</td> <td>2200</td> <td>17/03/2025</td> <td>17/03/2025</td>
<td><input type="hidden" name="FileName" value="docs\2200\old.pdf" /></td></tr>"""


class Response(io.BytesIO):
    def __init__(self, body):
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body))}


def serve(monkeypatch, files):
    """Replace the network; returns the list of file requests made."""
    requested = []

    def urlopen(request, timeout):
        if request.data is None:
            return Response(INDEX.encode())
        requested.append(request.data.decode())
        return Response(files.pop(0))
    monkeypatch.setattr(journal_export.urllib.request, "urlopen", urlopen)
    return requested


def test_export_never_fetches_a_file_twice(tmp_path, monkeypatch):
    since = journal_export.date(2026, 8, 26)
    requested = serve(monkeypatch, [b"%PDF-1.7 a", b"%PDF-1.7 b"])
    assert journal_export.export(tmp_path / "c", since, pause=0) == 2
    journal_export.export(tmp_path / "c", since, pause=0)
    assert len(requested) == 2
    assert (tmp_path / "c/2292/Class 1-9.pdf").read_bytes() == b"%PDF-1.7 a"


def test_export_stops_when_the_site_does_not_return_a_pdf(tmp_path, monkeypatch):
    requested = serve(monkeypatch, [b"<html>Too many requests</html>", b"%PDF-1.7 b"])
    with pytest.raises(journal_export.ExportStopped):
        journal_export.export(tmp_path / "c", journal_export.date(2026, 8, 26), pause=0)
    assert len(requested) == 1
    assert not list((tmp_path / "c").rglob("*.pdf"))
