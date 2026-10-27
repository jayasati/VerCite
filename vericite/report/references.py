"""Find the reference section and parse its numbered entries (Phase 9, D-053).

Only numbered entries are understood: `[1] …`, `1. …`, `1) …` (optionally after a Markdown
bullet). A line that does not start a numbered entry continues the previous entry. A section
with text but no numbered entry is reported as an unsupported reference format.
"""

import re
from dataclasses import dataclass

from vericite.report.document import HEADING, Block
from vericite.report.schema import ReferenceEntry, Warning

HEADING_NAMES = {"references", "reference list", "bibliography", "sources", "works cited",
                 "literature cited", "cited works"}
ENTRY = re.compile(r"^\s*(?:[-*+]\s+)?(?:\[(\d{1,3})\]|(\d{1,3})[.)])\s*(.*)$")
DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>\]]+")
QUOTED_TITLE = re.compile(r"[\"“]([^\"”]{8,300})[\"”]")
ITALIC_TITLE = re.compile(r"(?<!\*)\*([^*\n]{8,300})\*(?!\*)|(?<!_)_([^_\n]{8,300})_(?!_)")
AFTER_YEAR_TITLE = re.compile(r"\((?:19|20)\d{2}[a-z]?\)\.\s+([^.?!]{8,300}[.?!])")


@dataclass(frozen=True)
class ReferenceSection:
    start_block: int  # first body block NOT part of the section is everything before this
    entries: tuple[ReferenceEntry, ...]
    warnings: tuple[Warning, ...]
    body_lines_in_start_block: int = 0  # lines of start_block ABOVE the heading that are still report text


def heading_name(text: str) -> str:
    """'## 5. References:' / '**Bibliography**' / 'REFERENCES' -> 'references' / 'bibliography'."""
    name = text.strip().lstrip("#").strip().strip("*_").strip()
    name = re.sub(r"^\d+(\.\d+)*\.?\s+", "", name)  # leading section number
    return name.rstrip(":").strip().strip("*_").strip().lower()


def is_reference_heading(text: str) -> bool:
    return heading_name(text) in HEADING_NAMES


def next_line_is_entry(blocks: tuple[Block, ...], position: int, lines: list[str], line_number: int) -> bool:
    """Does a numbered entry follow line `line_number` (in the same block, or first in the next block)?"""
    following = [line for line in lines[line_number + 1:] if line.strip()]
    if not following and position + 1 < len(blocks):
        following = [line for line in blocks[position + 1].text.split("\n") if line.strip()]
    return bool(following) and ENTRY.match(following[0]) is not None


def find_section_start(blocks: tuple[Block, ...]) -> tuple[int, int | None, int] | None:
    """(block index, first entry line, body lines before the heading) of the LAST reference heading.

    A heading block counts as a whole; for plain text, the heading may be the first line of a
    paragraph block (no blank line before the entries), or a line inside a paragraph when text
    was pasted without a blank line before "References" — then only if a numbered entry follows
    directly, so a stray word "Sources" in the report is never taken for a heading.
    """
    found = []
    for position, block in enumerate(blocks):
        lines = block.text.split("\n")
        if block.kind == HEADING:
            if is_reference_heading(block.text):
                found.append((block.index, None, 0))
            continue
        if is_reference_heading(lines[0]):
            found.append((block.index, 1, 0))
            continue
        for line_number, line in enumerate(lines[1:], start=1):
            if is_reference_heading(line) and next_line_is_entry(blocks, position, lines, line_number):
                found.append((block.index, line_number + 1, line_number))
                break
    return found[-1] if found else None


def extract_doi(text: str) -> str | None:
    match = DOI.search(text)
    if not match:
        return None
    doi = match.group(0).rstrip(".,;:")
    while doi.endswith(")") and doi.count(")") > doi.count("("):  # "(doi:10.1/x)" -> "10.1/x"
        doi = doi[:-1].rstrip(".,;:")
    return doi


def extract_title(text: str) -> tuple[str | None, str | None]:
    """Only patterns that mark a title unambiguously; anything else -> (None, None)."""
    for pattern, source in ((QUOTED_TITLE, "quoted"), (ITALIC_TITLE, "italic"), (AFTER_YEAR_TITLE, "after_year")):
        match = pattern.search(text)
        if match:
            title = next(group for group in match.groups() if group)
            return title.strip().rstrip("."), source
    return None, None


def make_entry(number: int, lines: list[str], block: int, line: int) -> ReferenceEntry:
    raw = "\n".join(lines)
    doi = extract_doi(raw)
    title, source = extract_title(raw)
    return ReferenceEntry(number=number, raw_text=raw, doi=doi, doi_normalized=doi.lower() if doi else None,
                          title=title, title_source=source, block=block, line=line)


def parse_reference_section(blocks: tuple[Block, ...]) -> ReferenceSection | None:
    start = find_section_start(blocks)
    if start is None:
        return None
    start_block, first_line, body_lines = start
    entries, warnings = [], []
    current: tuple[int, list[str], int, int] | None = None  # number, lines, block, line
    unnumbered = 0

    for block in blocks[start_block:]:
        if block.index > start_block and block.kind == HEADING:
            break  # the next section (e.g. an appendix) ends the reference list
        lines = block.text.split("\n")
        skip = 0 if block.index > start_block else (first_line if first_line is not None else len(lines))
        for line_number, line in enumerate(lines):
            if line_number < skip or not line.strip():
                continue
            match = ENTRY.match(line)
            if match:
                if current:
                    entries.append(make_entry(*current))
                number = int(match.group(1) or match.group(2))
                current = (number, [line.strip()], block.index, line_number)
            elif current and block.index == current[2]:
                current[1].append(line.strip())  # wrapped line of the same entry
            else:
                unnumbered += 1
    if current:
        entries.append(make_entry(*current))

    if not entries:
        warnings.append(Warning("unsupported_reference_format",
                                "A reference section was found but none of its entries is numbered "
                                "([1], 1. or 1)); citations cannot be matched."))
    elif unnumbered:
        warnings.append(Warning("unnumbered_reference_lines",
                                f"{unnumbered} line(s) in the reference section are not numbered entries and were ignored."))
    return ReferenceSection(start_block=start_block, entries=tuple(entries), warnings=tuple(warnings),
                            body_lines_in_start_block=body_lines)
