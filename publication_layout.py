"""Reader for the "Trade Marks Publication Details" journal layout.

The Trade Marks Registry switched to this layout with journal 2281
(05/10/2026). Every application starts on its own page
with bilingual labels ("<Hindi>/Application Number: 123"), and may continue on
later pages that have no header.
"""
import re

# The Hindi half of each label is extracted differently from issue to issue, so
# only the English half is matched.
START_RE = re.compile(r"Application Number:\s*(\d+)")
JOURNAL_NO_RE = re.compile(r"Journal Number:\s*(\d+)")
CLASS_HEADING_RE = re.compile(r"^Class\s+(\d{1,2})\s*:", re.M)
DEVANAGARI_RE = re.compile("[\u0900-\u097f]")

# Label -> field. None marks a heading that has no value of its own.
BILINGUAL_LABELS = {
    "Date of Filing:": "application_date",
    "Journal Publication Date:": "journal_date",
    "Application Details:": None,
    "Proprietor/Applicant": "proprietor_name",
    "Type of Applicant": "entity_type",
    "Class": "class",
    "Used Since": "usage_details",
    "Jurisdiction": "location_of_use",
    "Advertised Trade Mark": "mark",
    "Description of Goods": "goods_services",  # journal 2281 only
    # Used by notices about well-known marks, which have no class.
    "Description of Goods/Services": "goods_services",
    "Correction": "correction",
}
# Labels whose English half wraps: (end of first line, second line).
WRAPPED_LABELS = {
    ("", "Proprietor/Applicant Address"): "address",
    ("Description of", "Goods/Services"): "goods_services",
    ("Condition And", "Restriction"): "conditions",
    ("", "Divisional Application Details"): "divisional",
}
WRAPPED_SECOND_LINES = {second: field for (_, second), field in WRAPPED_LABELS.items()}
ENGLISH_LABELS = {
    "International Registration No.": "international_reg_no",
    "Associated Marks Details": "associated_marks",
    "Priority Details": "priority",
}


def is_publication_page(text):
    return bool(START_RE.search(text)) and "TRADE MARKS PUBLICATION DETAILS" in text


def uses_publication_layout(doc):
    return any(is_publication_page(page.get_text("text")) for page in doc)


def iter_applications(doc):
    """Yield (record, first page number, mark image xref) in journal order."""
    pages, texts = [], []
    for page in doc:
        text = page.get_text("text")
        if is_publication_page(text):
            if pages:
                yield _application(pages, texts)
            pages, texts = [], []
        elif not pages:
            # Front matter, class dividers and the notices after the last mark.
            continue
        pages.append(page)
        texts.append(text)
        # The mark is always printed last, so the application ends with it.
        if _has_mark(pages, texts):
            yield _application(pages, texts)
            pages, texts = [], []
    if pages:
        yield _application(pages, texts)


def _has_mark(pages, texts):
    if not any("Advertised Trade Mark" in text for text in texts):
        return False
    return bool(parse_application(texts)["mark_text"] or find_mark_image(pages))


def _application(pages, texts):
    return parse_application(texts), pages[0].number, find_mark_image(pages)


def parse_application(page_texts):
    """Parse the text of one application's pages into journal record fields."""
    lines = [line for text in page_texts for line in _page_lines(text)]
    values = {}
    field = None
    i = 0
    while i < len(lines):
        # Everything after the mark label is the mark itself.
        label = None if field == "mark" else _match_label(lines, i)
        if label:
            field, consumed = label
            i += consumed
            if field:
                values.setdefault(field, [])
            continue
        # A wrapped label's second line lands here if a page break splits it.
        if field and WRAPPED_SECOND_LINES.get(lines[i]) != field:
            values[field].append(lines[i])
        i += 1

    first_page = page_texts[0]
    journal_no = JOURNAL_NO_RE.search(first_page)
    goods_lines = values.get("goods_services", [])
    # Multi-class applications print the class as "99" and list the real
    # classes as headings in the goods and services.
    journal_class = _first(values, "class").split(" ")[0]
    if journal_class == "99":
        headings = dict.fromkeys(CLASS_HEADING_RE.findall("\n".join(goods_lines)))
        journal_class = ",".join(headings) or journal_class

    notes = []
    conditions = _join(values, "conditions")
    if conditions != "N/A":
        notes.append(conditions)
    for key, title in (("correction", "Correction"),
                       ("associated_marks", "Associated marks"),
                       ("divisional", "Divisional application"),
                       ("priority", "Priority")):
        if values.get(key):
            notes.append(f"{title}: {_join(values, key)}")

    return {
        "application_number": START_RE.search(first_page).group(1),
        "application_date": _first(values, "application_date").replace("-", "/"),
        "journal_no": journal_no.group(1) if journal_no else None,
        "journal_date": _first(values, "journal_date").replace("-", "/"),
        "class": journal_class,
        "proprietor_name": _join(values, "proprietor_name"),
        "address": _join(values, "address"),
        "entity_type": _join(values, "entity_type"),
        "usage_details": _join(values, "usage_details"),
        "location_of_use": _join(values, "location_of_use"),
        "goods_services": " ".join(goods_lines).strip(),
        "additional_notes": " | ".join(note for note in notes if note),
        "international_reg_no": _first(values, "international_reg_no") or None,
        "mark_text": _join(values, "mark") or None,
    }


def find_mark_image(pages):
    """Return the xref of the advertised mark's image, or None.

    The only other image is the registry emblem, which sits above the
    "TRADE MARKS PUBLICATION DETAILS" title on the first page.
    """
    candidates = []
    for page in pages:
        title = page.search_for("TRADE MARKS PUBLICATION DETAILS")
        top = title[0].y1 if title else 0
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = info["bbox"]
            if info["xref"] and y0 >= top:
                candidates.append(((x1 - x0) * (y1 - y0), info["xref"]))
    return max(candidates)[1] if candidates else None


def _first(values, field):
    return next(iter(values.get(field, [])), "")


def _join(values, field):
    return " ".join(values.get(field, [])).strip()


def _page_lines(text):
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    # The last line of every page is its page number.
    if lines and lines[-1].isdigit():
        lines.pop()
    return lines


def _match_label(lines, i):
    """Return (field, lines consumed) if a label starts at lines[i]."""
    line = lines[i]
    if line in ENGLISH_LABELS:
        return ENGLISH_LABELS[line], 1
    if not DEVANAGARI_RE.search(line):
        return None
    following = lines[i + 1] if i + 1 < len(lines) else ""
    # In some issues the first letters of this label land on their own line.
    if len(line) <= 3 and following.endswith("Advertised Trade Mark"):
        return "mark", 2
    for (ending, second_line), field in WRAPPED_LABELS.items():
        if re.search(rf"/\s*{ending}$", line):
            if following == second_line:
                return field, 2
            if ending:
                return field, 1
    for label, field in BILINGUAL_LABELS.items():
        if re.search(rf"/\s*{re.escape(label)}$", line):
            return field, 1
    return None
