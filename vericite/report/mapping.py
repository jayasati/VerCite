"""Map cited sentences to numbered references (Phase 9, D-053). No network, no models.

Rules:
- A reference is attached to a sentence only through the number inside a citation marker in
  that sentence — never because it appears nearby.
- One row per (sentence, reference number); several markers or numbers -> several rows.
- Anything that cannot be mapped safely gets status NEEDS_REVIEW with a reason; nothing is guessed.
- A sentence without a marker becomes an UNCITED row (listed, never fact-checked) if it looks
  like a statement: it has at least 4 words and ends with . ! or ?. Titles and fragments are skipped.
"""

from collections import Counter
from dataclasses import replace

from vericite.report.citations import author_year_mentions, find_markers, sentence_spans, strip_markers
from vericite.report.document import HEADING, ExtractedDocument
from vericite.report.references import parse_reference_section
from vericite.report.schema import NEEDS_REVIEW, UNCITED, ClaimCitationResult, Location, ReportMapping, Warning

REVIEW_TEXT = {
    "no_reference_list": "The report has no recognisable numbered reference list.",
    "marker_without_reference": "The cited number has no entry in the reference list.",
    "ambiguous_marker": "The citation marker cannot be expanded unambiguously (reversed or too wide a range, or a number outside the list).",
    "duplicate_reference_number": "Two reference entries use this number, so the intended paper is unclear.",
    "empty_reference": "The reference entry for this number is empty.",
    "ambiguous_sentence_attribution": "The marker stands between sentences; it is unclear which sentence it supports.",
    "unsupported_citation_style": "Author-year (or superscript) citations are not supported; this sentence was not mapped.",
    "unsupported_reference_format": "The reference list is not numbered, so citations cannot be matched.",
}


def is_statement(sentence: str) -> bool:
    return len(sentence.split()) >= 4 and sentence.rstrip().endswith((".", "!", "?"))


def review_row(row_id, location, sentence, marker, number, reason, entry=None) -> ClaimCitationResult:
    return ClaimCitationResult(row_id=row_id, location=location, claim_sentence=sentence,
                               claim_text_for_model=None, citation_marker=marker, reference_number=number,
                               bibliography_text=entry.raw_text if entry else None,
                               reference_doi=entry.doi if entry else None,
                               status=NEEDS_REVIEW, review_reason=reason)


def reference_warnings(entries, cited: set[int]) -> list[Warning]:
    warnings = []
    counts = Counter(e.number for e in entries)
    duplicates = sorted(n for n, c in counts.items() if c > 1)
    if duplicates:
        warnings.append(Warning("duplicate_reference_number", f"Reference number(s) used twice: {duplicates}"))
    empty = sorted({e.number for e in entries if not e.raw_text.split(None, 1)[1:]})
    if empty:
        warnings.append(Warning("empty_reference", f"Empty reference entry/entries: {empty}"))
    numbers = sorted(counts)
    if numbers:
        missing = sorted(set(range(1, numbers[-1] + 1)) - set(numbers))
        if missing:
            warnings.append(Warning("reference_numbering_gap", f"Numbers missing from the reference list: {missing}"))
    dois = Counter(e.doi_normalized for e in entries if e.doi_normalized)
    shared = sorted(d for d, c in dois.items() if c > 1)
    if shared:
        warnings.append(Warning("duplicate_reference", f"The same DOI appears under several numbers: {shared}"))
    never = sorted(set(numbers) - cited)
    if never:
        warnings.append(Warning("uncited_reference", f"Listed but never cited: {never}"))
    return warnings


def body_blocks(document: ExtractedDocument, section) -> list:
    """The report text before the reference section. When "References" sat inside a paragraph
    (pasted without a blank line), the lines above it stay report text; offsets are unchanged
    because the kept text is a prefix of the block."""
    if section is None:
        return list(document.blocks)
    blocks = list(document.blocks[:section.start_block])
    if section.body_lines_in_start_block:
        block = document.blocks[section.start_block]
        kept = "\n".join(block.text.split("\n")[:section.body_lines_in_start_block])
        blocks.append(replace(block, text=kept, normalized_text=" ".join(kept.split())))
    return blocks


def map_citations(document: ExtractedDocument) -> ReportMapping:
    section = parse_reference_section(document.blocks)
    entries = section.entries if section else ()
    counts = Counter(e.number for e in entries)
    by_number = {e.number: e for e in entries if counts[e.number] == 1}
    known = set(counts) if entries else None
    unsupported_list = section is not None and not entries

    rows, warnings = [], list(section.warnings) if section else []
    if section is None:
        warnings.append(Warning("no_reference_list", "No reference section (References, Bibliography, Sources, Works cited) was found."))
    cited: set[int] = set()
    author_year_found = duplicate_markers = 0

    for block in body_blocks(document, section):
        if block.kind == HEADING:
            continue
        text = block.normalized_text
        spans = sentence_spans(text)
        for s_index, span in enumerate(spans):
            sentence = text[span.start:span.end]
            starts_with_marker = span.leading_marker_end > span.start
            # "A. [1] B." — the marker may belong to A or B: show both, and never call A uncited.
            context = text[spans[s_index - 1].start:span.end] if starts_with_marker and s_index else sentence
            next_is_ambiguous = s_index + 1 < len(spans) and spans[s_index + 1].leading_marker_end > spans[s_index + 1].start
            location = Location(block.index, s_index, span.start, span.end)
            base = f"b{block.index}-s{s_index}"
            markers = find_markers(sentence, known)
            mentions = author_year_mentions(sentence)
            if mentions:
                author_year_found += 1
                rows.append(review_row(f"{base}-ay", location, sentence, "; ".join(mentions), None, "unsupported_citation_style"))
            if not markers:
                if not mentions and is_statement(sentence) and not next_is_ambiguous:
                    rows.append(ClaimCitationResult(row_id=base, location=location, claim_sentence=sentence,
                                                    claim_text_for_model=None, citation_marker=None, reference_number=None,
                                                    bibliography_text=None, reference_doi=None, status=UNCITED))
                continue

            model_text = strip_markers(sentence, markers) or None
            leading_end = span.leading_marker_end - span.start
            seen: set[int] = set()
            for m_index, marker in enumerate(markers):
                ambiguous_place = marker.start < leading_end or model_text is None
                if marker.numbers is None:
                    rows.append(review_row(f"{base}-m{m_index}", location, sentence, marker.text, None, "ambiguous_marker"))
                    continue
                if marker.duplicates or seen & set(marker.numbers):
                    duplicate_markers += 1
                for number in marker.numbers:
                    if number in seen:
                        continue
                    seen.add(number)
                    cited.add(number)
                    row_id, entry = f"{base}-r{number}", by_number.get(number)
                    if unsupported_list:
                        reason = "unsupported_reference_format"
                    elif section is None:
                        reason = "no_reference_list"
                    elif number not in counts:
                        reason = "marker_without_reference"
                    elif counts[number] > 1:
                        reason = "duplicate_reference_number"
                    elif not entry.raw_text.split(None, 1)[1:]:
                        reason = "empty_reference"
                    elif ambiguous_place:
                        reason = "ambiguous_sentence_attribution"
                    else:
                        reason = None
                    if reason:
                        shown = context if reason == "ambiguous_sentence_attribution" else sentence
                        rows.append(review_row(row_id, location, shown, marker.text, number, reason, entry))
                    else:
                        rows.append(ClaimCitationResult(row_id=row_id, location=location, claim_sentence=sentence,
                                                        claim_text_for_model=model_text, citation_marker=marker.text,
                                                        reference_number=number, bibliography_text=entry.raw_text,
                                                        reference_doi=entry.doi, status=None))

    if author_year_found:
        warnings.append(Warning("unsupported_citation_style",
                                f"{author_year_found} sentence(s) use author-year or superscript citations, which are not supported."))
    if duplicate_markers:
        warnings.append(Warning("duplicate_marker", f"{duplicate_markers} time(s) a sentence cites the same number more than once."))
    missing = sorted({r.reference_number for r in rows if r.review_reason == "marker_without_reference"})
    if missing:
        warnings.append(Warning("marker_without_reference", f"Cited but not in the reference list: {missing}"))
    if entries:
        warnings.extend(reference_warnings(entries, cited))
    ambiguous = sum(r.review_reason == "ambiguous_sentence_attribution" for r in rows)
    if ambiguous:
        warnings.append(Warning("ambiguous_sentence_attribution", f"{ambiguous} citation(s) stand between sentences and need review."))

    return ReportMapping(report_filename=document.filename, file_type=document.file_type, references=tuple(entries),
                         rows=tuple(rows), warnings=tuple(warnings), extraction_warnings=document.warnings)
