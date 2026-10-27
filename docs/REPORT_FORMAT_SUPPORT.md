# Report formats and the extraction schema (Phase 8)

Code: `vericite/report/extract.py` (`extract_upload`) and `vericite/report/document.py`.
Command: `python -m vericite extract <file>` (prints the result as JSON; errors go to stderr
as `code: message` with exit code 2). Decisions: D-041, D-049, D-050, D-051.

## Supported and excluded formats

| Extension | Status | How it is read |
|---|---|---|
| `.txt` | supported | UTF-8 (a BOM is ignored); invalid bytes replaced with `�` and warning `invalid_utf8_replaced`; line endings unified to `\n`; blank lines separate paragraphs |
| `.md`, `.markdown` | supported | as `.txt`, plus: a line starting with 1–6 `#` is a heading block. Markdown syntax (`*emphasis*`, `[text](link)`) is **kept as written** — removing it could destroy citation markers |
| `.docx` | supported | standard library (`zipfile` + XML): body paragraphs in order, including content controls; Word styles `Title` and `Heading1`–`Heading6` → headings; text inside hyperlinks kept; tabs and line breaks kept. **Not read** (with a warning): tables (`docx_tables_skipped`), footnotes (`docx_footnotes_skipped`), text boxes (`docx_text_boxes_skipped`); comments and headers/footers are ignored |
| `.pdf` | **excluded** (D-049) | rejected with `pdf_not_supported` — text PDFs and scanned PDFs alike; no OCR |
| anything else (`.doc`, `.rtf`, `.html`, `.odt`, no extension, …) | unsupported | rejected with `unsupported_format` |

Extensions are matched case-insensitively (`REPORT.TXT` is fine).

## Safety rules
- The upload is handled as **bytes in memory**; nothing is written to disk, so there are no
  temporary files to clean up.
- The file name is reduced to its last component (`../../x.txt` → `x.txt`, Windows and Unix
  separators, control characters removed) and used only for the extension and display —
  never to open or create a path.
- Content is parsed, never executed. DOCX: the zip must start with `PK`; `word/document.xml`
  must be ≤ 20 MB uncompressed (zip-bomb guard); XML with a `DOCTYPE` is rejected.
- A `.txt`/`.md` file containing NUL bytes is rejected as `binary_content`.

## Limits and errors (`ExtractionError.code`)

| Code | When |
|---|---|
| `invalid_filename` | no usable file name |
| `unsupported_format` | extension not supported |
| `pdf_not_supported` | any `.pdf` (D-049) |
| `empty_file` | 0 bytes |
| `too_large` | file > 5 MB, or DOCX `document.xml` > 20 MB uncompressed |
| `binary_content` | NUL bytes in a text file |
| `corrupt_docx` | not a zip, damaged zip, missing `word/document.xml`, broken XML, DOCTYPE, no body |
| `no_text` | nothing readable after extraction (e.g. whitespace only) |
| `too_long` | more than 200,000 characters of text |

Every message is written for the user (e.g. "PDF files are not supported (D-049) … Please save
the report as DOCX, Markdown or TXT.").

## The result: `ExtractedDocument`

```text
ExtractedDocument
  filename         str     last path component only
  file_type        "txt" | "md" | "docx"
  size_bytes       int
  blocks           [Block] in reading order
  warnings         [str]   e.g. docx_tables_skipped, docx_footnotes_skipped,
                           docx_text_boxes_skipped, invalid_utf8_replaced
  character_count  int     (in to_dict(); sum of block text lengths)

Block
  index            int     0, 1, 2, … in reading order
  kind             "heading" | "paragraph"
  text             str     as extracted: citation markers, reference numbering, DOIs,
                           punctuation and line breaks untouched (only \r\n → \n)
  normalized_text  str     the same text with every whitespace run (spaces, tabs, line
                           breaks, non-breaking spaces) collapsed to one space; nothing else
  heading_level    int | None   1–6 for headings
  page             None    always — no supported format has pages (PDF excluded)
```

### Example (real output, `sample_report.docx`)
```json
{"filename": "sample_report.docx", "file_type": "docx", "size_bytes": 2185,
 "character_count": 566, "warnings": ["docx_footnotes_skipped", "docx_tables_skipped"]}
{"index": 3, "kind": "paragraph",
 "text": "Earlier work broadly agrees [1-3].\nSome effects on sleep remain unclear [4].",
 "normalized_text": "Earlier work broadly agrees [1-3]. Some effects on sleep remain unclear [4].",
 "heading_level": null, "page": null}
```

## Notes for the citation parser (Phase 9)
- Work **line by line inside blocks**: in a `.txt` file a "References" line and its entries
  can be one block when there is no blank line between them (see `sample_report.txt`).
- Use `text` (not `normalized_text`) when line structure matters (reference entries);
  `normalized_text` is convenient for sentence splitting.
- In Markdown, headings keep their `#` characters in `text`; reference entries may be inside
  Markdown links (`[doi:…](https://doi.org/…)`).

## Citation mapping output (Phase 9): `ReportMapping`
Code: `vericite/report/mapping.py` (`map_citations(document)`), `references.py`, `citations.py`,
`schema.py`. Command: `python -m vericite parse-report <file>`. Rules: D-053.

```text
ReportMapping
  report_filename, file_type
  references   [ReferenceEntry]  number, raw_text (exact), doi, doi_normalized, title,
                                 title_source, block, line
  rows         [ClaimCitationResult]   one per (sentence, reference) or uncited sentence
  warnings     [{code, detail}]        report-level (see D-053)
  extraction_warnings [str]            from Phase 8
  counts       {mapped_pairs, needs_review, uncited_sentences, references}   (in to_dict)

ClaimCitationResult (Phase 9 fills the first group; later phases the rest)
  row_id               "b<block>-s<sentence>-r<number>" | "-m<k>" (bad marker) | "-ay" (author-year)
  location             {paragraph, sentence, char_start, char_end, page: null}
  claim_sentence       as written, markers kept (for ambiguous rows: both candidate sentences)
  claim_text_for_model markers removed; null unless mapped
  citation_marker      exactly as written, e.g. "[1, 3-4]"
  reference_number, bibliography_text, reference_doi
  status               null = mapped, awaiting lookup | "NEEDS_REVIEW" | "UNCITED"
  review_reason        D-053 reason code or null
  paper, retrieval_status ("not_attempted"), abstract_provenance        Phase 10
  verdict, verdict_reason, evidence, scores                             Phase 11
```
