"""Split plain text into sentences, for evidence that is not already split (HealthVer, new abstracts).

SciFact abstracts come pre-split by the dataset authors; this splitter is only for other
text. Rule: a sentence ends at . ! or ? followed by whitespace and an upper-case letter,
digit, quote or bracket — except after common abbreviations (e.g., i.e., et al., vs., Dr.,
Fig.) and single initials. It is deliberately simple; mistakes are possible on unusual text.
"""

import re

ABBREVIATIONS = ("e.g.", "i.e.", "et al.", "vs.", "etc.", "approx.", "dr.", "fig.", "no.", "ref.", "cf.", "st.")
BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


def ends_with_abbreviation(text: str) -> bool:
    lowered = text.lower()
    if any(lowered.endswith(abbreviation) for abbreviation in ABBREVIATIONS):
        return True
    return bool(re.search(r"(?:^|\s)[A-Z]\.$", text))  # a single initial, e.g. "J."


def split_sentences(text: str) -> list[str]:
    """Non-empty, stripped sentences in reading order."""
    sentences, current = [], ""
    for piece in BOUNDARY.split(text.strip()):
        current = f"{current} {piece}" if current else piece
        if not ends_with_abbreviation(current):
            sentences.append(current.strip())
            current = ""
    if current.strip():
        sentences.append(current.strip())
    return [s for s in sentences if s]
