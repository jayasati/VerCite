"""Numeric citation markers and citation-aware sentence boundaries (Phase 9, D-053).

A marker is a bracket holding only 1-3 digit numbers separated by commas and/or one range
dash: `[1]`, `[1, 2]`, `[1-3]`, `[1–3]`, `[1, 3-5]`. So `[2024]`, `[1.2]`, `[n=12]` are not
markers. A bracket glued to a word on both sides (`x[1]y`, `a[1]=2`) is treated as code, not a
citation.

Sentence rules (the general splitter in vericite/text.py mis-attributes markers placed after a
full stop, see PHASE_09.md):
- `claim [1]. Next` -> the marker is inside the first sentence;
- `claim.[1] Next`  -> marker glued to the full stop: it belongs to the first sentence;
- `claim. [1] Next` -> marker between sentences with a space: AMBIGUOUS (never guessed).
"""

import re
from dataclasses import dataclass

from vericite.text import ends_with_abbreviation

MARKER = re.compile(r"\[\s*(\d{1,3}(?:\s*(?:,|-|–|—)\s*\d{1,3})*)\s*\]")
MARKER_RUN = re.compile(r"(?:\s*\[\s*\d{1,3}(?:\s*(?:,|-|–|—)\s*\d{1,3})*\s*\])+")
SENTENCE_START = re.compile(r"[A-Z0-9\"'(“]")
MAX_RANGE_SPAN = 20

# (Smith, 2020) · (Smith et al., 2020) · (Smith & Lee, 2020) · (Smith and Lee 2020; Kim, 2019)
AUTHOR_YEAR = re.compile(
    r"\((?:[A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?,?\s+(?:19|20)\d{2}[a-z]?(?:;\s*)?)+\)"
    r"|\b[A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.?)?\s+\((?:19|20)\d{2}[a-z]?\)")
SUPERSCRIPT_DIGITS = re.compile(r"[¹²³⁰⁴-⁹]")


@dataclass(frozen=True)
class Marker:
    text: str  # exactly as written
    start: int
    end: int
    numbers: tuple[int, ...] | None  # None = cannot be expanded unambiguously
    duplicates: bool = False  # e.g. [1, 1]


def is_code_like(text: str, start: int, end: int) -> bool:
    before = text[start - 1] if start > 0 else " "
    after = text[end] if end < len(text) else " "
    return before.isalnum() and (after.isalnum() or after in "=_")


def expand(body: str, known: set[int] | None) -> tuple[tuple[int, ...] | None, bool]:
    """'1, 3-5' -> (1, 3, 4, 5). None when a range is reversed, too wide, or (if the
    reference numbers are known) reaches a number that is not in the reference list."""
    numbers: list[int] = []
    for part in re.split(r"\s*,\s*", body.strip()):
        bounds = [int(x) for x in re.split(r"\s*[-–—]\s*", part)]
        if len(bounds) == 1:
            numbers.append(bounds[0])
            continue
        low, high = bounds
        span = range(low, high + 1)
        if low < 1 or low > high or len(span) > MAX_RANGE_SPAN or (known is not None and not set(span) <= known):
            return None, False
        numbers.extend(span)
    if any(n < 1 for n in numbers):
        return None, False
    unique = tuple(dict.fromkeys(numbers))
    return unique, len(unique) != len(numbers)


def find_markers(text: str, known: set[int] | None) -> list[Marker]:
    markers = []
    for match in MARKER.finditer(text):
        if is_code_like(text, match.start(), match.end()):
            continue
        numbers, duplicates = expand(match.group(1), known)
        markers.append(Marker(match.group(0), match.start(), match.end(), numbers, duplicates))
    return markers


def strip_markers(sentence: str, markers: list[Marker]) -> str:
    """Model text: only the detected `markers` removed; leftovers like "(see )" and the
    space before punctuation repaired. Code-like brackets such as x[1] stay untouched."""
    text = sentence
    for marker in sorted(markers, key=lambda m: m.start, reverse=True):
        text = text[:marker.start] + text[marker.end:]
    text = re.sub(r"\(\s*(?:see|e\.g\.,?|cf\.|for example,?)?\s*\)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+([.,;:!?)])", r"\1", text)
    return " ".join(text.split())


@dataclass(frozen=True)
class SentenceSpan:
    start: int
    end: int
    leading_marker_end: int  # > start when the sentence begins with a marker run (ambiguous)


def sentence_spans(text: str) -> list[SentenceSpan]:
    """Sentence boundaries in `text` (one block's normalized_text), marker-aware.

    A boundary is . ! or ? (plus a marker run glued to it, as in "claim.[1]") followed by
    whitespace and a sentence start (capital, digit, quote, bracket) — unless the sentence ends
    with an abbreviation such as "et al." or "e.g.".
    """
    spans, start, i = [], 0, 0
    while i < len(text):
        if text[i] not in ".!?":
            i += 1
            continue
        end = i + 1
        glued = MARKER_RUN.match(text, end)
        if glued and text[end:end + 1] == "[":
            end = glued.end()
        rest = text[end:]
        gap = len(rest) - len(rest.lstrip())
        following = text[end + gap:end + gap + 1]
        if gap and following and (SENTENCE_START.match(following) or following == "[")                 and not ends_with_abbreviation(text[start:i + 1]):
            spans.append((start, end))
            start = i = end + gap
            continue
        i = end
    if text[start:].strip():
        spans.append((start, len(text.rstrip())))

    result = []
    for begin, finish in spans:
        leading = MARKER_RUN.match(text, begin) if text[begin:begin + 1] == "[" else None
        result.append(SentenceSpan(begin, finish, leading.end() if leading else begin))
    return result


def author_year_mentions(text: str) -> list[str]:
    return [m.group(0) for m in AUTHOR_YEAR.finditer(text)] + SUPERSCRIPT_DIGITS.findall(text)
