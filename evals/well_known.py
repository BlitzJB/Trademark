"""Find clients on the Indian Trade Marks Registry's own list of well-known marks.

    python -m evals.well_known LIST.pdf CLIENTS.jsonl > candidates.tsv

LIST.pdf: ipindia.gov.in > Trade Marks > Publications > List of well known Trade Marks. One download, needs pdfplumber.
CLIENTS.jsonl: the client marks, with "brand".

evals.flag_filter --registry LIST.pdf uses the same lookup and lets the flags of every client found through on any goods, so a new
client needs no step of its own. It goes by name alone, and a name can also be the opponent's or part of an address. That only costs
some extra flags. This command prints the entries behind each match; "well_known": false on the client's record undoes one. An entry
limited to some goods counts too. The list leaves out famous names, so "well_known": true marks a client with a court finding of its own.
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


def entries_of(path):
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        listed = entries(table for page in pdf.pages for table in page.extract_tables())
    if not listed:
        raise SystemExit(f"{path}: no numbered entries found. Is this the Registry's list of well-known marks?")
    return listed


def plain(text):
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]", "", text.lower())))


def naming(brand, listed):
    """The entries that name the brand as whole words, or run together when it is long enough to be no accident.
    A single letter beside a longer name is left out, as it is mostly a picture: ACORN A is ACORN."""
    name = plain(brand)
    longer = " ".join(w for w in name.split() if len(w) > 1)
    if len(longer) >= RUN_TOGETHER:
        name = longer
    joined = name.replace(" ", "")
    if not name:
        return []
    found = []
    for number, text in listed:
        words = plain(NUMBER.sub("", text, count=1))
        if f" {name} " in f" {words} " or len(joined) >= RUN_TOGETHER and joined in words.replace(" ", ""):
            found.append((number, text))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("list")
    parser.add_argument("clients")
    args = parser.parse_args()
    listed = entries_of(args.list)
    print(f"{len(listed)} entries, the last is number {listed[-1][0]}", file=sys.stderr)
    with open(args.clients, encoding="utf-8") as f:
        brands = sorted({json.loads(line)["brand"] for line in f if line.strip()})
    out = csv.writer(sys.stdout, delimiter="\t")
    out.writerow(["brand", "entry", "text"])
    out.writerows((brand, number, text) for brand in brands for number, text in naming(brand, listed))


if __name__ == "__main__":
    main()
