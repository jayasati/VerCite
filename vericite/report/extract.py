"""Turn an uploaded report (file name + bytes) into ordered text blocks.

Safety rules (D-045, D-051):
- Works on bytes in memory: nothing is written to disk, so no temporary files exist.
- The file name is reduced to its last component and only used for the extension and the
  display name; it is never used to open, create or join a path.
- Content is only parsed, never executed. DOCX is read with the standard library
  (zipfile + XML) with size limits; XML containing a DOCTYPE is rejected.
- Text is normalised conservatively: line endings unified, whitespace collapsed in
  `normalized_text`; citation markers, numbering, DOIs and punctuation are never changed.
"""

import io
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import PureWindowsPath

from vericite.report.document import HEADING, PARAGRAPH, Block, ExtractedDocument

MAX_FILE_BYTES = 5 * 1024 * 1024  # a student demo report is far smaller
MAX_CHARACTERS = 200_000
MAX_DOCX_XML_BYTES = 20 * 1024 * 1024  # uncompressed document.xml; guards against zip bombs

SUPPORTED = {".txt": "txt", ".md": "md", ".markdown": "md", ".docx": "docx"}
PDF_REASON = ("PDF files are not supported (D-049): reading PDF text reliably needs an extra library "
              "and page layout breaks citation parsing. Please save the report as DOCX, Markdown or TXT.")

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


class ExtractionError(ValueError):
    """The upload cannot be read. `code` is machine-readable; the message is for the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def safe_filename(name: str) -> str:
    """Last path component only, without control characters ("../../x.txt" -> "x.txt")."""
    base = PureWindowsPath(str(name)).name  # splits on both / and \
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] != "C").strip()
    if not base or base in (".", ".."):
        raise ExtractionError("invalid_filename", "The file has no usable name.")
    return base


def file_type_of(filename: str) -> str:
    suffix = ("." + filename.rsplit(".", 1)[1].lower()) if "." in filename else ""
    if suffix == ".pdf":
        raise ExtractionError("pdf_not_supported", PDF_REASON)
    if suffix not in SUPPORTED:
        shown = suffix or "(no extension)"
        raise ExtractionError("unsupported_format",
                              f"Files of type {shown} are not supported. Please upload a .docx, .md or .txt file.")
    return SUPPORTED[suffix]


def normalize(text: str) -> str:
    """Collapse every run of whitespace (incl. line breaks, non-breaking spaces) to one space."""
    return " ".join(text.split())


def make_block(index: int, kind: str, text: str, level: int | None = None) -> Block:
    return Block(index=index, kind=kind, text=text, normalized_text=normalize(text), heading_level=level)


# ---------------------------------------------------------------- text and Markdown

def decode_text(data: bytes, warnings: list[str]) -> str:
    if b"\x00" in data:
        raise ExtractionError("binary_content", "This file contains binary data, not text. Is the extension correct?")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
        warnings.append("invalid_utf8_replaced")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def text_blocks(text: str, markdown: bool) -> list[Block]:
    """Blank lines separate paragraphs; line breaks inside a paragraph are kept.

    In Markdown, a line starting with 1-6 '#' is a heading block of its own.
    """
    blocks: list[Block] = []
    lines: list[str] = []

    def flush() -> None:
        if any(line.strip() for line in lines):
            blocks.append(make_block(len(blocks), PARAGRAPH, "\n".join(lines).strip("\n")))
        lines.clear()

    for line in text.split("\n"):
        heading = MARKDOWN_HEADING.match(line) if markdown else None
        if heading:
            flush()
            blocks.append(make_block(len(blocks), HEADING, line, level=len(heading.group(1))))
        elif not line.strip():
            flush()
        else:
            lines.append(line)
    flush()
    return blocks


# ---------------------------------------------------------------- DOCX

def open_docx(data: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError) as error:
        raise ExtractionError("corrupt_docx", "This .docx file is damaged or is not a Word document.") from error


def read_part(archive: zipfile.ZipFile, part: str) -> ET.Element | None:
    """Parse one XML part of the DOCX, or None if the part does not exist."""
    try:
        info = archive.getinfo(part)
    except KeyError:
        return None
    if info.file_size > MAX_DOCX_XML_BYTES:
        raise ExtractionError("too_large", "The document is too large to read.")
    try:
        xml = archive.read(info)
    except (zipfile.BadZipFile, OSError, RuntimeError) as error:
        raise ExtractionError("corrupt_docx", "This .docx file is damaged or is not a Word document.") from error
    if b"<!DOCTYPE" in xml[:4096].upper():
        raise ExtractionError("corrupt_docx", "This .docx file contains unexpected content.")
    try:
        return ET.fromstring(xml)
    except ET.ParseError as error:
        raise ExtractionError("corrupt_docx", "This .docx file is damaged or is not a Word document.") from error


def has_real_footnotes(archive: zipfile.ZipFile) -> bool:
    """Word always stores two separator 'footnotes'; real ones have no w:type attribute."""
    footnotes = read_part(archive, "word/footnotes.xml")
    return footnotes is not None and any(note.get(f"{W}type") is None for note in footnotes.iter(f"{W}footnote"))


def docx_heading_level(paragraph: ET.Element) -> int | None:
    """Built-in Word heading styles: "Title" -> 1, "Heading1".."Heading6" -> 1..6."""
    style = paragraph.find(f"{W}pPr/{W}pStyle")
    name = (style.get(f"{W}val") or "") if style is not None else ""
    if name.lower() == "title":
        return 1
    match = re.fullmatch(r"(?i)heading\s*([1-6])", name)
    return int(match.group(1)) if match else None


def paragraph_text(element: ET.Element) -> str:
    """Visible text of a paragraph in order; text boxes are skipped (not part of the flow)."""
    parts = []
    for child in element:
        tag = child.tag
        if tag == f"{W}t":
            parts.append(child.text or "")
        elif tag == f"{W}tab":
            parts.append("\t")
        elif tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
        elif tag == f"{W}txbxContent":
            continue
        else:
            parts.append(paragraph_text(child))
    return "".join(parts)


def docx_body_paragraphs(body: ET.Element, warnings: set[str]):
    """Yield top-level paragraphs in order, entering content controls; tables are skipped."""
    for child in body:
        if child.tag == f"{W}p":
            yield child
        elif child.tag == f"{W}tbl":
            warnings.add("docx_tables_skipped")
        elif child.tag == f"{W}sdt":
            content = child.find(f"{W}sdtContent")
            if content is not None:
                yield from docx_body_paragraphs(content, warnings)


def docx_blocks(data: bytes, warnings: list[str]) -> list[Block]:
    archive = open_docx(data)
    root = read_part(archive, "word/document.xml")
    body = root.find(f"{W}body") if root is not None else None
    if body is None:
        raise ExtractionError("corrupt_docx", "This .docx file has no document body.")
    found: set[str] = set()
    blocks: list[Block] = []
    for paragraph in docx_body_paragraphs(body, found):
        if paragraph.find(f".//{W}txbxContent") is not None:
            found.add("docx_text_boxes_skipped")
        text = paragraph_text(paragraph).strip("\n")
        if not text.strip():
            continue
        level = docx_heading_level(paragraph)
        blocks.append(make_block(len(blocks), HEADING if level else PARAGRAPH, text, level))
    if has_real_footnotes(archive):
        found.add("docx_footnotes_skipped")
    warnings.extend(sorted(found))
    return blocks


# ---------------------------------------------------------------- entry point

def extract_upload(filename: str, data: bytes) -> ExtractedDocument:
    """Validate and read one uploaded report. Raises ExtractionError with a user-facing message."""
    name = safe_filename(filename)
    file_type = file_type_of(name)
    if len(data) == 0:
        raise ExtractionError("empty_file", "The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise ExtractionError("too_large", f"The file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")

    warnings: list[str] = []
    if file_type == "docx":
        if not data.startswith(b"PK"):
            raise ExtractionError("corrupt_docx", "This .docx file is damaged or is not a Word document.")
        blocks = docx_blocks(data, warnings)
    else:
        blocks = text_blocks(decode_text(data, warnings), markdown=file_type == "md")

    document = ExtractedDocument(filename=name, file_type=file_type, size_bytes=len(data),
                                 blocks=tuple(blocks), warnings=tuple(warnings))
    if not blocks:
        raise ExtractionError("no_text", "No readable text was found in the file.")
    if document.character_count > MAX_CHARACTERS:
        raise ExtractionError("too_long", f"The report has more than {MAX_CHARACTERS:,} characters.")
    return document
