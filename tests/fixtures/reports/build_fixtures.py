"""Rebuild the binary report fixtures (DOCX and the two PDFs) from this script.

    python tests/fixtures/reports/build_fixtures.py

Standard library only. All text is synthetic ("Drug X", fake authors, fake DOIs 10.1234/...).
"""

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def paragraph(text: str, style: str | None = None) -> str:
    style_xml = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{style_xml}<w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


DOCUMENT = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document {NS}><w:body>
{paragraph("Synthetic report: Drug X and blood pressure", "Title")}
{paragraph("Background", "Heading1")}
<w:p><w:r><w:t xml:space="preserve">Drug X lowers systolic blood pressure in adults [1]. It was well tolerated in two small trials [2, 3].</w:t></w:r></w:p>
<w:p><w:r><w:t xml:space="preserve">Earlier work broadly agrees [1-3].</w:t></w:r><w:r><w:br/><w:t xml:space="preserve">Some effects on sleep remain unclear [4].</w:t><w:footnoteReference w:id="1"/></w:r></w:p>
<w:tbl><w:tr><w:tc>{paragraph("Table cell text that is skipped [9].")}</w:tc></w:tr></w:tbl>
<w:p/>
{paragraph("References", "Heading1")}
{paragraph("[1] Doe J, Roe A. A synthetic trial of Drug X. Journal of Fake Medicine. 2020. doi:10.1234/fake.0001")}
<w:p><w:r><w:t xml:space="preserve">[2] Smith B. Tolerability of Drug X. Fake Journal of Pharmacology. 2021. </w:t></w:r><w:hyperlink r:id="rId9"><w:r><w:t>https://doi.org/10.1234/fake.0002</w:t></w:r></w:hyperlink></w:p>
{paragraph("3. Lee C. A third fake study of Drug X. 2019.")}
{paragraph("4) Kim D. Unclear effects of Drug X on sleep. 2018. DOI: 10.1234/FAKE.0004")}
<w:sectPr/></w:body></w:document>"""

FOOTNOTES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:footnotes {NS}>
<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>
<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>
<w:footnote w:id="1">{paragraph("A synthetic footnote that is skipped.")}</w:footnote>
</w:footnotes>"""

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOCUMENT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId8" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>
<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://doi.org/10.1234/fake.0002" TargetMode="External"/>
</Relationships>"""


def build_docx(path: Path) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in (("[Content_Types].xml", CONTENT_TYPES), ("_rels/.rels", RELS),
                              ("word/_rels/document.xml.rels", DOCUMENT_RELS),
                              ("word/document.xml", DOCUMENT), ("word/footnotes.xml", FOOTNOTES)):
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 27, 0, 0, 0))  # fixed time: identical bytes on rebuild
            archive.writestr(info, content, zipfile.ZIP_DEFLATED)


def build_pdf(path: Path, content_stream: bytes) -> None:
    """A minimal one-page PDF. With text: selectable text. Without: like a scanned page."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(content_stream) + content_stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    path.write_bytes(bytes(out))


if __name__ == "__main__":
    build_docx(HERE / "sample_report.docx")
    build_pdf(HERE / "sample_text.pdf", b"BT /F1 12 Tf 20 100 Td (Drug X lowers blood pressure [1].) Tj ET")
    build_pdf(HERE / "sample_scanned_like.pdf", b"0.5 g 20 20 260 104 re f")  # a grey box, no text
    print("built: sample_report.docx, sample_text.pdf, sample_scanned_like.pdf")
