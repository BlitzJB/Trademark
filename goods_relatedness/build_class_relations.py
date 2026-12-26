"""Rebuild data/class_relations.json.

    python -m goods_relatedness.build_class_relations \
        --uk uk.html --us us.html --applications applications.jsonl

uk.html and us.html are saved copies of the two pages in SOURCES.
applications.jsonl has one parsed India journal application per line, with
application_number, proprietor_name, address and class ("9" or "9,42").
"""
import argparse
import html
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from .scorer import DATA
from .text import valid_classes

SOURCES = {
    "uk": "https://www.gov.uk/government/publications/searching-for-similar-trade-mark-"
          "goodsservices-in-other-classes/trade-mark-cross-search-list",
    "us": "https://www.uspto.gov/trademarks/search/using-coordinated-classes-your-"
          "federal-trademark-search",
}
# Someone filing in more classes than this is claiming broadly, which says
# little about which classes belong together.
MAX_CLASSES = 12
SMOOTHING = 100


def page_lines(page):
    main = re.search(r"<main.*?</main>", page, re.S)
    text = main.group(0) if main else page
    text = re.sub(r"<(script|style).*?</\1>", "", text, flags=re.S)
    text = re.sub(r"</(td|th|tr|p|li|h\d|div)>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.split("\n"))
    return [line for line in lines if line]


def parse_uk(page):
    lines, relations = page_lines(page), {}
    for line, following in zip(lines, lines[1:]):
        if re.fullmatch(r"\d\d", line) and re.fullmatch(r"\d\d(, ?\d\d)*", following):
            relations.setdefault(int(line), sorted(map(int, following.split(","))))
    return relations


def parse_us(page):
    page = page.replace("List of coordinated classes", "\n")
    lines, relations, current = page_lines(page), {}, None
    for line, following in zip(lines, lines[1:] + [""]):
        heading = re.match(r"(\d{3}) ", line)
        if heading and re.match(r"(International|Coordinated) classes", following):
            number = int(heading.group(1))
            current = {number} if number <= 45 else None
            if current:
                relations[number] = current
        elif line.startswith("U.S. classes"):
            current = None
        elif current:
            current |= valid_classes(re.findall(r"\b0\d\d\b", line))
    return {number: sorted(related) for number, related in relations.items()}


def cofiling(applications):
    """Return a 46 x 46 matrix of how often applicants file in both classes."""
    portfolios, seen = defaultdict(set), set()
    for record in applications:
        if record["application_number"] in seen:
            continue
        seen.add(record["application_number"])
        pins = re.findall(r"\b\d{6}\b", record["address"])
        name = re.sub(r"\W+", "", record["proprietor_name"].lower())
        applicant = (name, pins[-1] if pins else record["address"][:20])
        portfolios[applicant] |= valid_classes(re.findall(r"\d+", record["class"]))

    together, alone = np.zeros((46, 46)), np.zeros(46)
    for classes in portfolios.values():
        if len(classes) > MAX_CLASSES:
            continue
        for a in classes:
            alone[a] += 1
            for b in classes - {a}:
                together[a, b] += 1 / (len(classes) - 1)
    rate = together / np.sqrt(np.outer(alone + SMOOTHING, alone + SMOOTHING))
    different = ~np.eye(46, dtype=bool)
    different[0] = different[:, 0] = False
    # Scale so that the most co-filed 2% of class pairs score 1. In a small
    # sample that cut-off can be 0, so fall back to the top pair.
    scale = np.quantile(rate[different], 0.98) or rate.max() or 1
    return np.minimum(rate / scale, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("uk", "us", "applications"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()

    relations = {"uk": parse_uk(args.uk.read_text()), "us": parse_us(args.us.read_text())}
    for name, found in relations.items():
        if sorted(found) != list(range(1, 46)):
            raise SystemExit(f"{name}: expected 45 classes, found {sorted(found)}")
    with args.applications.open() as lines:
        matrix = cofiling(map(json.loads, lines))
    relations["india_cofiling"] = matrix.round(3).tolist()
    (DATA / "class_relations.json").write_text(json.dumps({"sources": SOURCES, **relations}))


if __name__ == "__main__":
    main()
