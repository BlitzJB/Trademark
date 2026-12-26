"""Reading Nice class numbers and goods lists out of filing text."""
import re

_CLASS_HEADING = re.compile(r"\bClass\s+(\d{1,2})\s*:", re.I)
_CLASS_MENTION = re.compile(
    r"\(?\b(?:all\s+)?(?:included\s+|falling\s+|being\s+)?(?:in|of|under)\s+"
    r"(?:International\s+|Int\.?\s+)?Class(?:es)?\s+\d+(?:\s*(?:,|and|&)\s*\d+)*\)?",
    re.I,
)
# A comma separates goods, except in "X, namely, Y".
_ITEM_BREAK = re.compile(r"[;\n]|,(?!\s*namely)|\bnamely\b", re.I)


def valid_classes(classes):
    """Return the Nice classes (1-45) in `classes`, dropping anything else.

    India prints 99 for a multi-class application, and some older foreign
    registrations use national codes. Neither says anything about relatedness.
    """
    found = set()
    for value in classes or ():
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if 1 <= number <= 45:
            found.add(number)
    return frozenset(found)


def split_by_class(goods):
    """Split "Class 9: ... Class 42: ..." into one goods text per class."""
    parts = _CLASS_HEADING.split(goods or "")
    # parts is [before the first heading, number, text, number, text, ...]
    return [text for text in [parts[0], *parts[2::2]] if text.strip()]


def goods_items(goods):
    """Split one goods text into its distinct lower-case items, in order."""
    text = _CLASS_MENTION.sub(" ", _CLASS_HEADING.sub(" ", goods or ""))
    items = []
    for item in _ITEM_BREAK.split(text):
        item = re.sub(r"\s+", " ", item).strip(" .,:;[]()-*").lower()
        item = re.sub(r"^(?:and|or)\s+", "", item)
        if len(item) > 2:
            items.append(item)
    return list(dict.fromkeys(items))
