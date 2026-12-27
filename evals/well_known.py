"""Find clients on the Indian Trade Marks Registry's own list of well-known marks.

    python -m evals.well_known CLIENTS.jsonl

evals.flag_filter uses the same lookup and lets the flags of every client found through on any goods, so a new client needs no step
of its own. This command prints the entry behind each match. A client is on the list when its brand is a listed mark or opens with one:
TATA SALT counts for TATA. That also marks an unrelated SUN CITY for SUN, which only costs some extra flags. "well_known": false on the
client's record undoes a match. An entry limited to some goods counts too. The list leaves out famous names, so
"well_known": true marks a client with a court finding of its own.

alarm_data/well_known_marks.tsv holds the number of each entry and its marks, parted by |. It was read from the list of 10 February 2025
(ipindia.gov.in > Trade Marks > Publications > List of well known Trade Marks). Half the marks there are pictures, so the file was
written by eye and checked against the text. A mark that starts with * is a picture without a name and matches nothing. When the
Registry adds entries, add them here.
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path


def plain(text):
    """Lower-case words without accents or a closing 's. Indian vowel signs stay, because they are letters."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not "\u0300" <= c <= "\u036f")
    text = re.sub(r"['’]", "", re.sub(r"['’]s\b", "", text))
    return re.findall(r"(?:[^\W_]|[\u0900-\u0d7f\u200c\u200d])+", text)


def marks(path=Path(__file__).parent / "alarm_data" / "well_known_marks.tsv"):
    """[(entry, mark, its words)]"""
    with open(path, encoding="utf-8", newline="") as f:
        rows = [(row["entry"], mark) for row in csv.DictReader(f, delimiter="\t") for mark in row["marks"].split("|")]
    return [(entry, mark, plain(mark)) for entry, mark in rows if not mark.startswith("*")]


def listed(brand, known):
    """The entries whose mark is the brand or opens it. A mark of several words may also be written as one."""
    name = plain(brand)
    return [(entry, mark) for entry, mark, words in known
            if name[:len(words)] == words or name and "".join(name) == "".join(words) or name[:1] == ["".join(words)]]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clients")
    args = parser.parse_args()
    known = marks()
    with open(args.clients, encoding="utf-8") as f:
        brands = sorted({json.loads(line)["brand"] for line in f if line.strip()})
    out = csv.writer(sys.stdout, delimiter="\t")
    out.writerow(["brand", "entry", "mark"])
    out.writerows((brand, *match) for brand in brands for match in listed(brand, known))


if __name__ == "__main__":
    main()
