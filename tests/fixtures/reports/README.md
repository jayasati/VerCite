# Report fixtures (synthetic)

All content is invented: "Drug X", fake authors and fake DOIs (`10.1234/...`). Nothing here is
from a real report, a real paper or the D-028 annotation set.

| File | Purpose |
|---|---|
| `sample_report.txt` | plain text; references on consecutive lines (one block); markers `[1]`, `[2, 3]`, `[1-3]`, `[4]`; numbering styles `[1]`, `3.`, `4)`; DOI forms `doi:`, `https://doi.org/`, `DOI:` |
| `sample_report.md` | Markdown headings `#`/`##`, emphasis and a Markdown link around a DOI (kept as written) |
| `sample_report.docx` | Word: Title/Heading1 styles, a forced line break, a non-breaking space, a DOI inside a hyperlink, a table (skipped, warning) and a footnote (skipped, warning) |
| `sample_text.pdf` | a one-page PDF **with** selectable text — must be rejected (PDF excluded, D-049) |
| `sample_scanned_like.pdf` | a one-page PDF with only a grey box, like a scan — must be rejected, never "extracted" |
| `build_fixtures.py` | rebuilds the three binary files byte-identically: `python tests/fixtures/reports/build_fixtures.py` |
