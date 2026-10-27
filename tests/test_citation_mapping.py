"""Citation and reference mapping (Phase 9): offline, synthetic fixtures, exact assertions."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from vericite.report.citations import find_markers, sentence_spans, strip_markers
from vericite.report.extract import extract_upload
from vericite.report.mapping import map_citations
from vericite.report.references import extract_doi, extract_title, heading_name, is_reference_heading
from vericite.report.schema import NEEDS_REVIEW, UNCITED

CITATIONS = Path(__file__).resolve().parent / "fixtures" / "citations"
REPORTS = Path(__file__).resolve().parent / "fixtures" / "reports"
REPO_ROOT = Path(__file__).resolve().parent.parent


def mapping_of(path: Path):
    return map_citations(extract_upload(path.name, path.read_bytes()))


def mapping_of_text(text: str, name: str = "report.md"):
    return map_citations(extract_upload(name, text.encode("utf-8")))


def table(mapping):
    """(row_id, status, reason, marker, reference_number) for compact exact assertions."""
    return [(r.row_id, r.status, r.review_reason, r.citation_marker, r.reference_number) for r in mapping.rows]


def warning_codes(mapping):
    return [w.code for w in mapping.warnings]


# --- normal mapping: exact text, markers, numbers, locations -------------------------

def test_normal_mapping_exact_rows():
    mapping = mapping_of(CITATIONS / "normal.md")
    first, second = mapping.rows

    assert (first.claim_sentence, first.claim_text_for_model) == (
        "Drug X lowers systolic blood pressure in adults [1].", "Drug X lowers systolic blood pressure in adults.")
    assert (first.citation_marker, first.reference_number, first.status) == ("[1]", 1, None)
    assert (first.location.paragraph, first.location.sentence, first.location.page) == (1, 0, None)
    assert first.bibliography_text == "[1] Doe J. A synthetic trial of Drug X. 2020. doi:10.1234/fake.0001"
    assert first.reference_doi == "10.1234/fake.0001" and first.retrieval_status == "not_attempted"
    assert (second.claim_sentence, second.reference_number) == ("Its effect lasts for twelve weeks [2].", 2)
    assert (second.location.paragraph, second.location.sentence) == (1, 1)
    block = extract_upload("normal.md", (CITATIONS / "normal.md").read_bytes()).blocks[1].normalized_text
    assert block[second.location.char_start:second.location.char_end] == second.claim_sentence
    assert mapping.warnings == ()


def test_phase8_fixtures_map_to_the_intended_references():
    for name in ("sample_report.txt", "sample_report.docx"):
        mapping = mapping_of(REPORTS / name)
        pairs = [(r.claim_text_for_model, r.reference_number) for r in mapping.rows if r.status is None]
        assert pairs == [
            ("Drug X lowers systolic blood pressure in adults.", 1),
            ("It was well tolerated in two small trials.", 2), ("It was well tolerated in two small trials.", 3),
            ("Earlier work broadly agrees.", 1), ("Earlier work broadly agrees.", 2), ("Earlier work broadly agrees.", 3),
            ("Some effects on sleep remain unclear.", 4),
        ], name
        assert [(e.number, e.doi, e.doi_normalized) for e in mapping.references] == [
            (1, "10.1234/fake.0001", "10.1234/fake.0001"), (2, "10.1234/fake.0002", "10.1234/fake.0002"),
            (3, None, None), (4, "10.1234/FAKE.0004", "10.1234/fake.0004")]
    txt = mapping_of(REPORTS / "sample_report.txt")
    assert [(r.claim_sentence, r.status) for r in txt.rows if r.status == UNCITED] == [
        ("Lifestyle advice is still recommended.", UNCITED)]


# --- multiple citations and ranges -----------------------------------------------------

def test_multiple_citations_and_ranges():
    assert table(mapping_of(CITATIONS / "multiple_and_ranges.md")) == [
        ("b1-s0-r1", None, None, "[1, 2]", 1), ("b1-s0-r2", None, None, "[1, 2]", 2),
        ("b1-s1-r1", None, None, "[1-3]", 1), ("b1-s1-r2", None, None, "[1-3]", 2), ("b1-s1-r3", None, None, "[1-3]", 3),
        ("b1-s2-r1", None, None, "[1–3]", 1), ("b1-s2-r2", None, None, "[1–3]", 2), ("b1-s2-r3", None, None, "[1–3]", 3),
        ("b1-s3-r1", None, None, "[1, 3-4]", 1), ("b1-s3-r3", None, None, "[1, 3-4]", 3), ("b1-s3-r4", None, None, "[1, 3-4]", 4),
        ("b1-s4-m0", NEEDS_REVIEW, "ambiguous_marker", "[3-1]", None),
        ("b1-s5-m0", NEEDS_REVIEW, "ambiguous_marker", "[1-30]", None),
    ]


def test_range_reaching_a_missing_reference_is_not_half_expanded():
    mapping = mapping_of(REPORTS / "sample_report.md")  # references 1 and 2 only

    assert ("b2-s0-m0", NEEDS_REVIEW, "ambiguous_marker", "[1-3]", None) in table(mapping)
    assert not any(r.citation_marker == "[1-3]" and r.status is None for r in mapping.rows)


# --- problems in the reference list ---------------------------------------------------

def test_missing_duplicate_empty_gap_uncited_and_duplicate_markers():
    mapping = mapping_of(CITATIONS / "problems.md")

    assert table(mapping) == [
        ("b1-s0-r5", NEEDS_REVIEW, "marker_without_reference", "[5]", 5),
        ("b1-s1-r1", NEEDS_REVIEW, "duplicate_reference_number", "[1]", 1),
        ("b1-s2-r2", NEEDS_REVIEW, "empty_reference", "[2]", 2),
        ("b1-s3-r1", NEEDS_REVIEW, "duplicate_reference_number", "[1]", 1),  # [1] twice -> one row
    ]
    assert warning_codes(mapping) == ["duplicate_marker", "marker_without_reference", "duplicate_reference_number",
                                      "empty_reference", "reference_numbering_gap", "duplicate_reference",
                                      "uncited_reference"]
    details = {w.code: w.detail for w in mapping.warnings}
    assert details["reference_numbering_gap"].endswith("[3]")
    assert details["uncited_reference"].endswith("[4]")


def test_no_reference_list():
    mapping = mapping_of(CITATIONS / "no_reference_list.txt")

    assert table(mapping) == [("b0-s0-r1", NEEDS_REVIEW, "no_reference_list", "[1]", 1),
                              ("b0-s1-r2", NEEDS_REVIEW, "no_reference_list", "[2]", 2),
                              ("b1-s0", UNCITED, None, None, None)]
    assert warning_codes(mapping) == ["no_reference_list"]


# --- context: parentheses and bracketed numbers that are not citations ----------------

def test_citations_inside_parentheses_and_bracketed_non_citations():
    mapping = mapping_of(CITATIONS / "parentheses_and_noncitations.md")

    assert table(mapping) == [
        ("b1-s0-r1", None, None, "[1]", 1), ("b1-s1-r2", None, None, "[2]", 2),
        ("b1-s2-r1", None, None, "[1, 2]", 1), ("b1-s2-r2", None, None, "[1, 2]", 2),
        ("b1-s3", UNCITED, None, None, None),
    ]
    assert [r.claim_text_for_model for r in mapping.rows[:3]] == [
        "Drug X lowers blood pressure.", "The effect was large.", "Several trials agree."]


@pytest.mark.parametrize("text, expected", [
    ("Year [2024] and dose [1.2] and [n=12] and Table [A].", []),
    ("Code x[1]=3 and arr[2]b.", []),
    ("Glued word citation adults[1].", ["[1]"]),
    ("Spaces [ 1 , 2 ] are fine.", ["[ 1 , 2 ]"]),
])
def test_marker_detection_context(text, expected):
    assert [m.text for m in find_markers(text, None)] == expected


# --- unsupported styles -----------------------------------------------------------------

def test_author_year_and_unnumbered_reference_list_are_flagged_not_guessed():
    mapping = mapping_of(CITATIONS / "author_year.md")

    assert table(mapping) == [("b1-s0-ay", NEEDS_REVIEW, "unsupported_citation_style", "(Smith et al., 2020)", None),
                              ("b1-s1-ay", NEEDS_REVIEW, "unsupported_citation_style", "Kim (2018)", None)]
    assert mapping.references == ()
    assert warning_codes(mapping) == ["unsupported_reference_format", "unsupported_citation_style"]


def test_unnumbered_list_with_numeric_markers_needs_review():
    mapping = mapping_of_text("# R\n\nDrug X works [1].\n\n## References\n\nDoe J. A fake study. 2020.\n")

    assert table(mapping) == [("b1-s0-r1", NEEDS_REVIEW, "unsupported_reference_format", "[1]", 1)]


# --- sentence attribution -----------------------------------------------------------------

def test_ambiguous_sentence_boundaries():
    mapping = mapping_of(CITATIONS / "ambiguous_boundaries.md")

    assert table(mapping) == [
        ("b1-s0-r1", None, None, "[1]", 1),  # "claim.[1]" -> glued: this sentence
        ("b1-s1-r2", None, None, "[2]", 2),
        ("b2-s1-r1", NEEDS_REVIEW, "ambiguous_sentence_attribution", "[1]", 1),  # "A. [1] B"
        ("b2-s1-r2", None, None, "[2]", 2),  # inside sentence B
        ("b3-s0-r2", NEEDS_REVIEW, "ambiguous_sentence_attribution", "[2]", 2),  # marker-only paragraph
    ]
    rows = {r.row_id: r for r in mapping.rows}
    assert rows["b2-s1-r1"].claim_sentence == "Drug X improves sleep. [1] It also reduces anxiety [2]."
    assert rows["b2-s1-r2"].claim_text_for_model == "It also reduces anxiety."
    assert not any(r.status == UNCITED for r in mapping.rows)  # "Drug X improves sleep." may be cited


@pytest.mark.parametrize("text, sentences", [
    ("Smith et al. found X [1]. Values fell by 8.5 mmHg [2].", ["Smith et al. found X [1].", "Values fell by 8.5 mmHg [2]."]),
    ("One.[1] Two.[2] Three.", ["One.[1]", "Two.[2]", "Three."]),
    ("No full stop at the end [1]", ["No full stop at the end [1]"]),
])
def test_sentence_spans(text, sentences):
    assert [text[s.start:s.end] for s in sentence_spans(text)] == sentences


def test_paragraph_citations_are_never_spread_over_all_sentences():
    mapping = mapping_of_text("# R\n\nFirst claim here [1]. Second claim without a citation here.\n\n## References\n\n[1] Doe J. Fake. 2020.\n")

    assert table(mapping) == [("b1-s0-r1", None, None, "[1]", 1), ("b1-s1", UNCITED, None, None, None)]


def test_model_text_strips_only_detected_markers():
    text = "It works (see [2]) and x[1]=3 [4]."
    assert strip_markers(text, find_markers(text, None)) == "It works and x[1]=3."


# --- references -----------------------------------------------------------------------

@pytest.mark.parametrize("heading", ["References", "## References", "**References**", "REFERENCES", "Bibliography:",
                                     "Works Cited", "5. References", "### 6.1 Sources:", "Literature cited"])
def test_reference_heading_variations(heading):
    assert is_reference_heading(heading), heading_name(heading)


@pytest.mark.parametrize("heading", ["Referencing styles in practice", "Background", "Sources of funding"])
def test_non_reference_headings(heading):
    assert not is_reference_heading(heading)


def test_heading_variation_end_to_end():
    for heading in ("**References**", "Works Cited", "5. References:"):
        mapping = mapping_of_text(f"# R\n\nDrug X works [1].\n\n{heading}\n\n1) Doe J. Fake. 2020. doi:10.1234/x.1\n")
        assert table(mapping) == [("b1-s0-r1", None, None, "[1]", 1)], heading


@pytest.mark.parametrize("entry, doi", [
    ("Doe J. Fake. doi:10.1234/fake.0001.", "10.1234/fake.0001"),
    ("Doe J. https://doi.org/10.1016/S0140-6736(20)30183-5", "10.1016/S0140-6736(20)30183-5"),
    ("Doe J. (doi:10.1234/abc)", "10.1234/abc"),
    ("[doi:10.1234/fake.0001](https://doi.org/10.1234/fake.0001)", "10.1234/fake.0001"),
    ("Doe J. No identifier here.", None),
])
def test_doi_extraction(entry, doi):
    assert extract_doi(entry) == doi


@pytest.mark.parametrize("entry, title", [
    ('Roe A. "Long-term effects of Drug X". 2021.', ("Long-term effects of Drug X", "quoted")),
    ("Doe J. *A synthetic trial of Drug X*. 2020.", ("A synthetic trial of Drug X", "italic")),
    ("Doe, J. (2020). Effects of Drug X on sleep. Fake Journal.", ("Effects of Drug X on sleep", "after_year")),
    ("Doe J. A synthetic trial of Drug X. Fake Journal. 2020.", (None, None)),
])
def test_title_only_when_reliable(entry, title):
    assert extract_title(entry) == title


def test_reference_text_is_preserved_exactly_and_wrapped_lines_join():
    mapping = mapping_of_text("# R\n\nClaim here [1].\n\n## References\n\n[1] Doe J. A long fake\ntitle that wraps. 2020.\n[2] Roe A. Short. 2021.\n")

    assert [e.raw_text for e in mapping.references] == ["[1] Doe J. A long fake\ntitle that wraps. 2020.", "[2] Roe A. Short. 2021."]


# --- isolation and command line --------------------------------------------------------

def test_mapping_imports_no_network_or_model_code():
    code = ("import sys, vericite.report.mapping; "
            "print(sorted(m for m in ('torch', 'transformers', 'vericite.pipeline', 'urllib.request', 'http.client') if m in sys.modules))")
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def test_parse_report_command():
    result = subprocess.run([sys.executable, "-m", "vericite", "parse-report", str(REPORTS / "sample_report.docx")],
                            cwd=REPO_ROOT, capture_output=True, timeout=60)

    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    output = json.loads(result.stdout.decode("utf-8"))
    assert output["counts"] == {"mapped_pairs": 7, "needs_review": 0, "uncited_sentences": 0, "references": 4}
    assert output["rows"][0]["claim_text_for_model"] == "Drug X lowers systolic blood pressure in adults."


def test_range_span_limit_applies_even_when_every_reference_exists():
    references = "\n".join(f"[{n}] Author {n}. Fake study {n}. 2020." for n in range(1, 26))
    mapping = mapping_of_text(f"# R\n\nTwenty sources agree [1-20]. Too many to check [1-25].\n\n## References\n\n{references}\n")

    assert sum(1 for r in mapping.rows if r.citation_marker == "[1-20]" and r.status is None) == 20
    assert [(r.citation_marker, r.status, r.review_reason) for r in mapping.rows if r.citation_marker == "[1-25]"] == [
        ("[1-25]", NEEDS_REVIEW, "ambiguous_marker")]


# --- "References" pasted without a blank line before it (ChatGPT copy-paste, found 2026-10-27) ---

GLUED = """Drug X lowers blood pressure [1]. It is well tolerated [2].

Conclusion: Drug X looks promising and is cheap [1].
References
1. Doe J. (2020). "A synthetic trial of Drug X". Fake Journal. https://doi.org/10.1234/fake.0001

2. Roe A. (2021). "Tolerability of Drug X". Fake Journal. https://doi.org/10.1234/fake.0002
"""


def test_reference_heading_inside_a_paragraph_is_found():
    mapping = mapping_of_text(GLUED, "report.txt")
    assert [e.number for e in mapping.references] == [1, 2]
    assert mapping.references[0].doi_normalized == "10.1234/fake.0001"
    assert table(mapping) == [
        ("b0-s0-r1", None, None, "[1]", 1),
        ("b0-s1-r2", None, None, "[2]", 2),
        ("b1-s0-r1", None, None, "[1]", 1),  # the conclusion above "References" is still report text
    ]
    assert mapping.warnings == ()


def test_conclusion_offsets_still_point_into_the_block():
    mapping = mapping_of_text(GLUED, "report.txt")
    row = mapping.rows[-1]
    document = extract_upload("report.txt", GLUED.encode("utf-8"))
    block = document.blocks[row.location.paragraph]
    assert block.normalized_text[row.location.char_start:row.location.char_end] == row.claim_sentence


def test_word_sources_inside_a_paragraph_is_not_a_heading():
    # no real reference list: a stray "Sources" line must not become one (no numbered entry follows it)
    text = "Drug X lowers blood pressure [1].\nSources\nof funding were public. The trial was small.\n"
    mapping = mapping_of_text(text, "report.txt")
    assert mapping.references == () and warning_codes(mapping) == ["no_reference_list"]
    assert any("The trial was small." in r.claim_sentence for r in mapping.rows)  # still report text
