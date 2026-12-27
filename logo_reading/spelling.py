"""Spell Indian-script text in English letters, the way shops usually do: सोहन बीड़ी, Sohan Bidi.

The Indian scripts share one Unicode layout, 0x80 apart, so one table serves nine scripts.
"""

import re

SCRIPTS = "Devanagari Bengali Gurmukhi Gujarati Odia Tamil Telugu Kannada Malayalam".split()
VOWELS = dict(zip(range(0x05, 0x15), "a aa i i u u ri l e e e ai o o o au".split()))
SIGNS = dict(zip(range(0x3E, 0x4D), "a i i u u ri ri e e e ai o o o au".split()))
CONSONANTS = dict(
    zip(
        range(0x15, 0x3A),
        "k kh g gh n ch chh j jh n t th d dh n t th d dh n n p ph b bh m y r r l l zh v sh sh s h".split(),
    )
)
CONSONANTS.update(zip(range(0x58, 0x60), "k kh g z d dh f y".split()))
CHILLU = dict(zip("ൺൻർൽൾൿ", "nnrllk"))
SILENT_ENDING = {"Devanagari", "Bengali", "Gurmukhi", "Gujarati", "Odia"}
VIRAMA, NUKTA, ANUSVARA, CHANDRABINDU = 0x4D, 0x3C, 0x02, 0x01


def script(text: str) -> str | None:
    """The Indian script most of the letters are in; None if there are none."""
    found = [SCRIPTS[(ord(c) - 0x900) // 0x80] for c in text if 0x900 <= ord(c) < 0xD80]
    return max(set(found), key=found.count) if found else None


def _word(word: str) -> str:
    sounds: list[list[str]] = []  # [consonant, vowel]; vowel "a?" is the unwritten one
    for char in word:
        code = ord(char) & 0x7F if 0x900 <= ord(char) < 0xD80 else -1
        if char in CHILLU:
            sounds.append([CHILLU[char], ""])
        elif code in VOWELS:
            sounds.append(["", VOWELS[code]])
        elif code in CONSONANTS:
            sounds.append([CONSONANTS[code], "a?"])
        elif code in SIGNS and sounds:
            sounds[-1][1] = SIGNS[code]
        elif code == VIRAMA and sounds:
            sounds[-1][1] = ""
        elif code in (ANUSVARA, CHANDRABINDU):
            sounds.append(["nasal", ""])
        elif code == -1 and char.isalnum():
            sounds.append([char, ""])
    if script(word) in SILENT_ENDING:
        if len(sounds) > 1 and sounds[-1][0] == "nasal":
            sounds.pop()  # मां is written Maa or Ma, not Man
        if len(sounds) > 1 and sounds[-1][1] == "a?":
            sounds[-1][1] = ""
        for i in range(len(sounds) - 2, 0, -1):  # the middle a of VCaCV is silent: chamaki, chamki
            if sounds[i][1] == "a?" and sounds[i + 1][1] and sounds[i - 1][1] and sounds[i][0] and sounds[i + 1][0]:
                sounds[i][1] = ""
    for here, after in zip(sounds, sounds[1:] + [["", ""]]):
        if here[0] == "nasal":
            here[0] = "m" if after[0][:1] in ("p", "b", "m") else "n"
    return "".join(c + v.rstrip("?") for c, v in sounds)


def in_english(text: str) -> str:
    """सोहन बीड़ी becomes Sohan Bidi. Words already in English letters are kept."""
    words = re.sub("[\u200c\u200d]", "", text).split()
    return " ".join(w if script(w) is None else _word(w).capitalize() for w in words).strip()
