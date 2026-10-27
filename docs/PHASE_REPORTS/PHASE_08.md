# Phase 8 — Report upload and text extraction (+ D1 fix)

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
First attempt stopped: Phase 7 was not approved. The team then approved Phase 7 (D-048),
answered P-13 "no PDF" (D-049) and asked to include the D1 fix (D-050). Gate passed; working
tree clean apart from commit-hash notes.

Scope (D-050): the team's prompt limits Phase 8 to upload and extraction. Citation and
reference mapping, planned here by D-047, moves to Phase 9; later phases shift by one.

## What was built
1. **D1 fix** (`vericite/pipeline.py`): `VeriCitePipeline.load` now reports *any* loading
   failure — including a corrupted `model.safetensors` — as `PipelineLoadError` naming the
   model, with the original error chained. Test: `test_corrupted_checkpoint_raises_a_clear_load_error`
   (it fails on the previous code with the raw `SafetensorError`, passes now).
2. **`vericite/report/extract.py`** — `extract_upload(filename, data: bytes) -> ExtractedDocument`:
   validation, TXT/Markdown/DOCX readers, conservative normalisation, user-facing errors.
3. **`vericite/report/document.py`** — the `ExtractedDocument` / `Block` schema.
4. **`python -m vericite extract <file>`** — command-line smoke test (JSON out; errors as
   `code: message`, exit 2, no traceback; UTF-8 output on Windows).
5. **Fixtures** (`tests/fixtures/reports/`, all synthetic) and **37 tests**
   (`tests/test_extract.py`).
6. **`docs/REPORT_FORMAT_SUPPORT.md`** — formats, safety rules, limits, error codes, schema.

No citation parsing, paper lookup, model calls or UI were added. No OCR, no LLM API.

## Libraries added
**None.** TXT/Markdown use the standard library; DOCX uses `zipfile` and
`xml.etree.ElementTree`. PDF would have needed `pypdf`, which the team declined (D-049), so
PDF is formally excluded.

## Format support and limitations
| Format | Result |
|---|---|
| TXT | supported: paragraphs (blank lines), line breaks kept, UTF-8/BOM, CRLF; bad bytes replaced + warning |
| Markdown | supported: `#` headings as heading blocks; Markdown syntax kept as written (stripping links could destroy markers like `[1](…)`) |
| DOCX | supported: paragraph order, Title/Heading1–6, hyperlinks, line breaks, tabs, content controls. Skipped with warnings: tables, footnotes, text boxes. Ignored: comments, headers/footers. Headings in custom/localised style names are not recognised (they become paragraphs) |
| PDF (text or scanned) | **excluded** (D-049): rejected with `pdf_not_supported` and advice to save as DOCX/MD/TXT — a scanned PDF can never be "successfully extracted" |
| Others | rejected with `unsupported_format` |
Limits: 5 MB per file, 200,000 characters, DOCX `document.xml` ≤ 20 MB uncompressed. No page
numbers exist for supported formats (`page` is always `null`).

## Safety
Bytes are processed in memory — **no temporary files** are ever written, so there is nothing to
clean up and the report is never stored (D-045). The file name is reduced to its last component
and only used for the extension and display (tests: `../../etc/report.txt`, `..\..\Windows\report.docx`,
`C:\Users\someone\report.md`, NUL characters). Nothing is executed; DOCX DOCTYPE and zip-bomb
guards; binary data in a `.txt` is rejected.

## Problems found and fixed during the phase
- **Windows output crash (fixed):** `python -m vericite extract` on a report containing `α`
  failed with `UnicodeEncodeError` (Windows pipes default to cp1252) — real risk for biomedical
  text. Fixed by writing UTF-8; regression test `test_extract_command_prints_non_ascii_text`.
  Before/after evidence is the manual reproduction (TEST_LOG run 81): the automated "fails
  before" check was not clean, because the previous committed `__main__.py` had no `extract`
  command at all.
- An intermediate scripted edit broke one line of `extract.py` (a `"\n"` became a real line
  break); caught immediately by an import check and fixed.

## Tests (exact commands and results)
| Command | Result |
|---|---|
| `CUDA_VISIBLE_DEVICES="" python -B -m pytest -q -p no:warnings tests/test_pipeline.py` | 15 passed (incl. the D1 test) |
| `... pytest tests/test_extract.py` | **37 passed** |
| `CUDA_VISIBLE_DEVICES="" python -B -m pytest -q -p no:warnings` | **156 passed** |
| `python -B tests/fixtures/reports/build_fixtures.py` twice + `sha256sum -c` | DOCX rebuilt byte-identically |

What the 37 tests cover: markers `[1]`, `[2, 3]`, `[1-3]`, `[4]` and DOIs survive unchanged in
TXT, MD and DOCX; reference numbering (`[1]`, `3.`, `4)`) kept; paragraph boundaries and line
breaks; Markdown and Word headings with levels; hyperlink text; skipped DOCX parts reported as
warnings and absent from the text; `normalized_text` only collapses whitespace; no pages;
BOM/CRLF/upper-case extension; invalid UTF-8 → warning; JSON-serialisable result; both PDFs
rejected with the documented reason; 5 unsupported extensions; empty and whitespace-only files;
4 kinds of corrupt DOCX; DOCTYPE; binary-in-text; size and length limits (incl. zip-bomb guard);
8 file-name cases; nothing written to disk for a traversal name; the extractor imports no torch,
transformers, pipeline or network modules; command smoke test, error output without traceback,
and non-ASCII output.

## Sample extraction output (real)
`python -m vericite extract tests/fixtures/reports/sample_report.docx` → exit 0:
```json
{"filename": "sample_report.docx", "file_type": "docx", "size_bytes": 2185,
 "character_count": 566, "warnings": ["docx_footnotes_skipped", "docx_tables_skipped"]}
```
Blocks: `Synthetic report: Drug X and blood pressure` (heading 1) · `Background` (heading 1) ·
`Drug X lowers … adults [1]. It was well tolerated … trials [2, 3].` · `Earlier work broadly
agrees [1-3].\nSome effects on sleep remain unclear [4].` · `References` (heading 1) · four
reference paragraphs (`[1] … doi:10.1234/fake.0001`, `[2] … https://doi.org/10.1234/fake.0002`,
`3. Lee C. …`, `4) Kim D. … DOI: 10.1234/FAKE.0004`). The table text `[9]` and the footnote are absent.

`python -m vericite extract tests/fixtures/reports/sample_scanned_like.pdf` → exit 2:
`pdf_not_supported: PDF files are not supported (D-049): … Please save the report as DOCX, Markdown or TXT.`
A `.rtf` file → exit 2: `unsupported_format: Files of type .rtf are not supported. …`

## Manual verification (any team member, no Claude Code)
From the repository root with `.venv` active:
1. `python -m pytest tests/test_extract.py` → `37 passed`.
2. `python -m vericite extract tests\fixtures\reports\sample_report.docx` → JSON with 9 blocks
   and the two warnings above.
3. Open `tests\fixtures\reports\sample_report.docx` in Word: it should open normally and show the
   title, headings, a table, a footnote and the hyperlink. Compare with step 2: the table and
   footnote are the only missing text.
4. Save any ChatGPT answer as `.txt`, `.md` and `.docx` (e.g. "Download/Copy → paste into Word →
   Save As .docx") and run step 2 on each: markers like `[1]` and DOIs must appear unchanged.
5. Try a `.pdf` and an empty `.txt`: each must print a clear message, not a traceback.

## Acceptance checks
| Check | Result |
|---|---|
| Every approved format has a successful extraction test, or is formally excluded with a reason | ✔ TXT, MD, DOCX tested; PDF excluded (D-049) with tests for the rejection |
| Scanned/image-only PDF is not falsely reported as extracted | ✔ `sample_scanned_like.pdf` rejected (and so is the text PDF) |
| Citation markers and bibliography text unchanged in fixtures | ✔ tests on all three formats |
| Tests run offline and pass | ✔ 156 passed; extractor imports no network code (test) |
| No OCR, LLM API, assistant integration or retraining | ✔ none added; no new dependency |

## Changed files
New: `vericite/report/__init__.py`, `vericite/report/document.py`, `vericite/report/extract.py`,
`tests/test_extract.py`, `tests/fixtures/reports/` (README, `build_fixtures.py`, `.txt`, `.md`,
`.docx`, two `.pdf`), `docs/REPORT_FORMAT_SUPPORT.md`, `docs/PHASE_REPORTS/PHASE_08.md`.
Modified: `vericite/pipeline.py` (D1), `vericite/__main__.py` (`extract`), `tests/test_pipeline.py`
(D1 test), `docs/PRODUCT_SPEC.md` (§3), `README.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md`,
`docs/DECISIONS.md` (D-048–D-051), `docs/TEST_LOG.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **Why don't you save the uploaded file to a temporary folder?** It isn't needed: the bytes
   are parsed in memory. Never writing the report means nothing to clean up, no leftover copies
   and no path-traversal risk — and it keeps the privacy promise that reports are not stored.
2. **Why is PDF not supported?** Reading PDF text needs an extra library the team chose not to
   add, and even with one, columns, hyphenation and page headers scramble citations. Users can
   export ChatGPT reports as DOCX, Markdown or TXT, which keep the structure intact.
3. **How do you know citation markers survive extraction?** Tests check that `[1]`, `[2, 3]`,
   `[1-3]`, `[4]`, the reference numbering and three DOI spellings appear unchanged in all three
   formats; normalisation only collapses whitespace.
4. **What does VeriCite do with parts of a Word file it doesn't read?** It skips tables,
   footnotes and text boxes, but says so with a warning in the result, so the user knows a
   citation inside them would not be checked.
5. **Why use the standard library instead of python-docx?** A DOCX file is a zip of XML; reading
   the paragraphs we need takes about 100 lines, adds no dependency, and lets us add our own
   safety limits (zip-bomb and DOCTYPE checks).

## Suggested commit message (not committed)
```
Add Phase 8 report upload and text extraction; fix D1

extract_upload() reads TXT, Markdown and DOCX (standard library) into
ordered heading/paragraph blocks with original and whitespace-normalised
text and warnings for skipped DOCX parts; PDF formally excluded (D-049).
In-memory only, safe file names, size/zip-bomb/DOCTYPE guards, user-facing
error codes, `python -m vericite extract`, UTF-8 output on Windows.
VeriCitePipeline.load now wraps every loading failure (D1). 38 new tests
(D-048..D-051).
```
