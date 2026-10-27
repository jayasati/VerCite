"""Report upload and text extraction (Phase 8): offline, synthetic fixtures only."""

import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from vericite.report import extract
from vericite.report.document import HEADING, PARAGRAPH
from vericite.report.extract import ExtractionError, extract_upload, safe_filename

REPORTS = Path(__file__).resolve().parent / "fixtures" / "reports"
REPO_ROOT = Path(__file__).resolve().parent.parent
MARKERS = ["[1]", "[2, 3]", "[1-3]", "[4]"]
DOIS = ["doi:10.1234/fake.0001", "https://doi.org/10.1234/fake.0002", "DOI: 10.1234/FAKE.0004"]


def load(name: str):
    return extract_upload(name, (REPORTS / name).read_bytes())


def all_text(document) -> str:
    return "\n".join(block.text for block in document.blocks)


def error_code(filename: str, data: bytes) -> str:
    with pytest.raises(ExtractionError) as raised:
        extract_upload(filename, data)
    return raised.value.code


# --- valid files -------------------------------------------------------------------

@pytest.mark.parametrize("name", ["sample_report.txt", "sample_report.md", "sample_report.docx"])
def test_citation_markers_and_dois_survive_unchanged(name):
    document = load(name)
    text = all_text(document)

    for marker in MARKERS:
        assert marker in text
    for doi in DOIS[:2]:
        assert doi in text
    if name != "sample_report.md":  # the Markdown fixture lists two references
        assert DOIS[2] in text
        assert "3. Lee C." in text and "4) Kim D." in text  # reference numbering kept


def test_txt_keeps_paragraph_boundaries_and_line_breaks():
    document = load("sample_report.txt")

    assert [b.kind for b in document.blocks] == [PARAGRAPH] * 5
    assert document.blocks[2].text == "Earlier work broadly agrees [1-3].\nSome effects on sleep remain unclear [4]."
    assert document.blocks[4].text.splitlines()[0] == "References"  # no blank line: one block, lines kept
    assert len(document.blocks[4].text.splitlines()) == 5


def test_markdown_headings_are_their_own_blocks_and_syntax_is_kept():
    document = load("sample_report.md")

    headings = [(b.text, b.heading_level) for b in document.blocks if b.kind == HEADING]
    assert headings == [("# Synthetic report: Drug X and blood pressure", 1), ("## References", 2)]
    assert "[doi:10.1234/fake.0001](https://doi.org/10.1234/fake.0001)" in document.blocks[4].text


def test_docx_keeps_order_headings_hyperlinks_and_breaks():
    document = load("sample_report.docx")
    kinds = [(b.kind, b.heading_level) for b in document.blocks]

    assert kinds[:2] == [(HEADING, 1), (HEADING, 1)] and kinds[4] == (HEADING, 1)
    assert document.blocks[4].text == "References"
    assert document.blocks[3].text == "Earlier work broadly agrees [1-3].\nSome effects on sleep remain unclear [4]."
    assert document.blocks[6].text.endswith("https://doi.org/10.1234/fake.0002")  # text inside a hyperlink
    assert [b.index for b in document.blocks] == list(range(len(document.blocks)))


def test_docx_skipped_parts_are_reported_not_silently_dropped():
    document = load("sample_report.docx")

    assert set(document.warnings) == {"docx_tables_skipped", "docx_footnotes_skipped"}
    assert "[9]" not in all_text(document)  # the table cell text
    assert "footnote" not in all_text(document)


def test_normalized_text_only_collapses_whitespace():
    block = load("sample_report.docx").blocks[2]

    assert "\u00a0" in block.text  # original kept exactly
    assert block.normalized_text == "Drug X lowers systolic blood pressure in adults [1]. It was well tolerated in two small trials [2, 3]."


def test_no_page_numbers_for_supported_formats():
    assert all(b.page is None for name in ("sample_report.txt", "sample_report.docx") for b in load(name).blocks)


def test_utf8_bom_crlf_and_upper_case_extension():
    document = extract_upload("REPORT.TXT", "\ufeffLine one [1].\r\nLine two.\r\n\r\nNext paragraph.".encode("utf-8"))

    assert document.file_type == "txt"
    assert [b.text for b in document.blocks] == ["Line one [1].\nLine two.", "Next paragraph."]


def test_invalid_utf8_is_replaced_with_a_warning():
    document = extract_upload("r.txt", b"Caf\xe9 claim [1].")

    assert "invalid_utf8_replaced" in document.warnings
    assert document.blocks[0].text.endswith("claim [1].")


def test_to_dict_is_json_serialisable():
    data = load("sample_report.docx").to_dict()

    assert json.loads(json.dumps(data))["character_count"] == data["character_count"] > 0


# --- rejected files -----------------------------------------------------------------

@pytest.mark.parametrize("name", ["sample_text.pdf", "sample_scanned_like.pdf"])
def test_pdf_is_rejected_with_the_documented_reason(name):
    with pytest.raises(ExtractionError, match="not supported") as raised:
        load(name)
    assert raised.value.code == "pdf_not_supported" and "DOCX, Markdown or TXT" in str(raised.value)


@pytest.mark.parametrize("filename", ["report.doc", "report.rtf", "report.html", "report.exe", "report"])
def test_unsupported_extensions_are_rejected(filename):
    assert error_code(filename, b"some content") == "unsupported_format"


def test_empty_and_whitespace_only_files():
    assert error_code("empty.txt", b"") == "empty_file"
    assert error_code("blank.md", b"   \n\n\t \n") == "no_text"


def test_corrupt_docx_variants():
    assert error_code("bad.docx", b"this is not a zip file at all") == "corrupt_docx"
    assert error_code("bad.docx", b"PK\x03\x04 truncated zip") == "corrupt_docx"

    no_document = io.BytesIO()
    with zipfile.ZipFile(no_document, "w") as archive:
        archive.writestr("other.xml", "<x/>")
    assert error_code("bad.docx", no_document.getvalue()) == "corrupt_docx"

    broken_xml = io.BytesIO()
    with zipfile.ZipFile(broken_xml, "w") as archive:
        archive.writestr("word/document.xml", "<w:document><unclosed>")
    assert error_code("bad.docx", broken_xml.getvalue()) == "corrupt_docx"


def test_docx_with_doctype_is_rejected():
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
    assert error_code("evil.docx", payload.getvalue()) == "corrupt_docx"


def test_binary_content_disguised_as_text_is_rejected():
    assert error_code("image.txt", b"\x89PNG\r\n\x1a\n\x00\x00\x00") == "binary_content"


def test_size_limits(monkeypatch):
    assert error_code("big.txt", b"a" * (extract.MAX_FILE_BYTES + 1)) == "too_large"
    monkeypatch.setattr(extract, "MAX_CHARACTERS", 50)
    assert error_code("long.txt", b"word " * 40) == "too_long"
    monkeypatch.setattr(extract, "MAX_DOCX_XML_BYTES", 100)
    assert error_code("sample_report.docx", (REPORTS / "sample_report.docx").read_bytes()) == "too_large"


# --- upload safety -------------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("../../etc/report.txt", "report.txt"),
    ("..\\..\\Windows\\report.docx", "report.docx"),
    ("C:\\Users\\someone\\report.md", "report.md"),
    ("report\x00.txt", "report.txt"),
])
def test_file_name_is_reduced_to_its_last_part(raw, expected):
    assert safe_filename(raw) == expected


@pytest.mark.parametrize("raw", ["", "..", "../", "\x00\x01"])
def test_unusable_file_names_are_rejected(raw):
    with pytest.raises(ExtractionError):
        safe_filename(raw)


def test_traversal_name_is_only_used_for_display(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    document = extract_upload("../../outside.txt", b"Claim [1].")

    assert document.filename == "outside.txt"
    assert list(tmp_path.rglob("*")) == [] and not (tmp_path.parent / "outside.txt").exists()  # nothing written


def test_extraction_imports_no_model_or_network_code():
    code = ("import sys, vericite.report.extract; "
            "print(sorted(m for m in ('torch', 'transformers', 'vericite.pipeline', 'urllib.request', 'http.client') if m in sys.modules))")
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def test_extract_command_smoke():
    result = subprocess.run([sys.executable, "-m", "vericite", "extract", str(REPORTS / "sample_report.docx")],
                            cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["file_type"] == "docx" and len(output["blocks"]) == 9


def test_extract_command_reports_errors_without_a_traceback():
    result = subprocess.run([sys.executable, "-m", "vericite", "extract", str(REPORTS / "sample_text.pdf")],
                            cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)

    assert result.returncode == 2
    assert "pdf_not_supported" in result.stderr and "Traceback" not in result.stderr


def test_extract_command_prints_non_ascii_text(tmp_path):
    # Regression: Windows pipes default to cp1252, which crashed on Greek letters.
    report = tmp_path / "greek.txt"
    report.write_text("TNF-α levels fell by 5 μg [1].", encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "vericite", "extract", str(report)], cwd=REPO_ROOT, capture_output=True, timeout=60)

    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert json.loads(result.stdout.decode("utf-8"))["blocks"][0]["text"] == "TNF-α levels fell by 5 μg [1]."
