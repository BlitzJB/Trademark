"""Find clients on the Indian Trade Marks Registry's own list of well-known marks.

    python -m evals.well_known LIST.pdf CLIENTS.jsonl > candidates.tsv

LIST.pdf: ipindia.gov.in > Trade Marks > Publications > List of well known Trade Marks. One download, needs pdfplumber.
CLIENTS.jsonl: the client marks, with "brand".

It prints every entry that names a brand. A person then reads the entry, because a name can also be the opponent's or part of an
address, and sets "well_known": true on the client's record when the entry finds that very mark well known. evals.flag_filter
then lets such a client's flags through on any goods. An entry limited to some goods counts too: we would rather look once more.
The list is not complete, so a client can also bring a court finding of its own.
"""
import argparse
import csv
import json
import re
import sys

NUMBER = re.compile(r"(\d{1,3})\b")
SKIPPED = 4     # the printed numbers are read in order, and a few may be unreadable
RUN_TOGETHER = 6     # letters a brand needs before it is also looked for with the spaces taken out


def entries(tables):
    """[(number, text)] from the tables of all pages, in order. An entry can run over several rows and pages."""
    found = []
    for table in tables:
        for row in table:
            cells = [" ".join(c.split()) for c in row if c and c.strip()]
            start = next((m for m in map(NUMBER.match, cells) if m), None)
            last = found[-1][0] if found else 0
            if start and 1 <= int(start[1]) - last <= SKIPPED:
                found.append((int(start[1]), []))
            if found:
                found[-1][1].extend(cells)
    return [(number, " ".join(cells)) for number, cells in found]


def plain(text):
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]", "", text.lower())))


def naming(brand, listed):
    """The entries that name the brand as whole words, or run together when it is long enough to be no accident."""
    name = plain(brand)
    joined = name.replace(" ", "")
    if not name:
        return []
    return [(number, text) for number, text in listed
            if f" {name} " in f" {plain(text)} " or len(joined) >= RUN_TOGETHER and joined in plain(text).replace(" ", "")]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("list")
    parser.add_argument("clients")
    args = parser.parse_args()
    import pdfplumber

    with pdfplumber.open(args.list) as pdf:
        listed = entries(table for page in pdf.pages for table in page.extract_tables())
    if not listed:
        parser.error("no numbered entries found: is this the Registry's list?")
    print(f"{len(listed)} entries, the last is number {listed[-1][0]}", file=sys.stderr)
    with open(args.clients, encoding="utf-8") as f:
        brands = sorted({json.loads(line)["brand"] for line in f if line.strip()})
    out = csv.writer(sys.stdout, delimiter="\t")
    out.writerow(["brand", "entry", "text"])
    out.writerows((brand, number, text) for brand in brands for number, text in naming(brand, listed))


if __name__ == "__main__":
    main()
