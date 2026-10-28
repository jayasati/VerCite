# VeriCite — Product specification (standalone upload-and-check app)

*Frozen in Phase 7 (2026-10-27, D-040…D-046), pending team approval of Phase 7. Changes need
a new dated decision.*

## 1. What the product is
VeriCite is a **standalone local application**. A user writes a research report in ChatGPT
(or any tool), saves it as a file, and uploads it into VeriCite. VeriCite finds every cited
sentence, looks up the cited papers' abstracts, and says for each (sentence, paper) pair
whether the abstract **SUPPORTS** it, **CONTRADICTS** it, or gives **NOT ENOUGH INFO** — or
why it could not check it. It runs from this repository with one documented command. It has
no connection to any other project, assistant, database or plugin (D-004, D-040).

## 2. The user journey (plain language)
1. **Upload** a report file (TXT, Markdown, DOCX; PDF excluded, D-049).
2. **Preview** the extracted text, so the user can see VeriCite read the file correctly.
3. **Inspect the mapping**: each cited sentence, its citation marker (e.g. `[2]`), and the
   bibliography entry it points to. Problems (marker with no reference, author–year style,
   no reference list) are shown here, before anything is sent anywhere.
4. **Resolve papers**: VeriCite looks up each reference by DOI (cache first, then Semantic
   Scholar) and fetches its abstract. Each reference shows found / not found / needs review.
5. **Verify**: for every (sentence, resolved paper) pair the pipeline runs (selector → label).
6. **Inspect evidence**: per row, the verdict, the ≤ 3 abstract sentences used as evidence,
   the raw scores, and the limitation notice.
7. **Export** the results as JSON (full contract) and CSV (one row per pair).

## 3. Supported input (D-041)
| Format | Status | How |
|---|---|---|
| `.txt` | **Supported** | read as UTF-8 (fallback: UTF-8 with replacement; warning shown) |
| `.md`, `.markdown` | **Supported** | read as text; `#` headings recognised; Markdown syntax kept exactly as written (D-051) |
| `.docx` | **Supported** | standard library (`zipfile` + XML): body paragraphs in order. Tables, footnotes, endnotes, comments, text boxes are **not read** (warning when present) |
| `.pdf` (selectable text) | **Excluded** (D-049): rejected with `pdf_not_supported` and advice to save as DOCX/MD/TXT |
| Scanned PDF / images | **Unsupported** — no OCR. A PDF with no extractable text gets a clear error |
| `.doc`, `.odt`, `.rtf`, `.html`, others | **Unsupported** — rejected with a message |
Limits: one file per check; file ≤ 5 MB; text ≤ 200,000 characters (larger → error).
Implemented in Phase 8 — exact behaviour, error codes and schema: `docs/REPORT_FORMAT_SUPPORT.md`.

## 4. Supported citation style (D-042)
Numeric brackets with a numbered reference list:
- `[1]`, `[1, 2]`, `[1,2]`, ranges `[1-3]` / `[1–3]`, and mixes `[1, 3-5]` — a range is
  expanded only when both ends are integers, start ≤ end, the span is ≤ 20, and every
  expanded number exists in the reference list; otherwise the marker is **not guessed**:
  status `NEEDS_REVIEW`, reason `ambiguous_marker`.
- Reference list: a heading "References" / "Bibliography" / "Sources" / "Works cited",
  followed by entries numbered `[1] …`, `1. …` or `1) …`. A DOI is found anywhere in an
  entry (`10.xxxx/...`, with or without `https://doi.org/`).
- **Not supported:** author–year `(Smith et al., 2020)`, superscript numbers, footnote
  citations, `[1a]`. Detected author–year patterns produce a report warning
  `unsupported_citation_style` and the affected sentences get `NEEDS_REVIEW`; nothing is
  mapped by guessing.
- A marker belongs to the **sentence** that contains it, including `claim.[1]` (glued to the
  full stop). A marker standing between sentences (`claim. [1] Next`) is not guessed:
  `NEEDS_REVIEW` / `ambiguous_sentence_attribution`. Markers are removed from the sentence
  before it is given to the model (SciFact claims contain no markers). Exact rules: D-053.

## 5. Verdicts vs statuses (D-043) — never conflated
- **Verdict** (only when the model actually ran): `SUPPORTS`, `CONTRADICTS`, `NEI`.
  `NEI` is a *model judgement*: "this abstract does not establish the claim".
- **Status** (every row has exactly one):

| Status | Meaning | Has a verdict? |
|---|---|---|
| `VERIFIED` | the model ran on the paper's abstract | yes |
| `CITATION_NOT_FOUND` | the lookup service answered "not found" (HTTP 404) for the DOI, or a successful title search returned no candidate at all (D-054). Shown as **"could not be found — possibly fabricated, please check"**; VeriCite never asserts fabrication, because a 404 can also mean the service does not index that paper | no |
| `ABSTRACT_UNAVAILABLE` | the paper was identified but no abstract could be obtained (none published, or network unavailable — see reason) | no |
| `NEEDS_REVIEW` | VeriCite could not map or identify safely (see reason) — a human must decide | no |
| `UNCITED` | a sentence with no citation marker; listed, never judged | no |
| `VERIFICATION_ERROR` | the model could not run (`model_unavailable`, `invalid_input`, `unexpected_error`) | no |

Rule: `CITATION_NOT_FOUND` is only used after a **successful** lookup that returned "not
found" (HTTP 404 for the DOI, or a title search that ran and found no similar paper — D-054,
D-057). A network failure, a timeout or rate limiting (HTTP 429) never becomes
`CITATION_NOT_FOUND` (it would wrongly accuse a real citation of being fabricated).

Mapping to the D-028 labelling guide: `NO_ABSTRACT` ≙ `ABSTRACT_UNAVAILABLE`;
`WRONG_PAPER` ≙ `NEEDS_REVIEW` with reason `title_mismatch`.

## 6. Edge cases (D-043)
| Situation | What VeriCite does |
|---|---|
| No reference list found | report warning `no_reference_list`; every cited sentence `NEEDS_REVIEW` (`no_reference_list`) |
| Marker with no matching entry (e.g. `[7]`, list ends at 5) | that pair `NEEDS_REVIEW` (`marker_without_reference`) |
| Two entries with the same number / an empty entry | `NEEDS_REVIEW` (`duplicate_reference_number` / `empty_reference`) |
| Reference section present but not numbered | `NEEDS_REVIEW` (`unsupported_reference_format`) for every marker |
| Marker between two sentences | `NEEDS_REVIEW` (`ambiguous_sentence_attribution`), both sentences shown |
| Entry with no DOI | mapped in Phase 9; at paper lookup (Phase 10): title lookup if the title was reliably extracted (D-054), else `NEEDS_REVIEW` (`no_identifier`) |
| Entry with neither DOI nor usable title | `NEEDS_REVIEW` (`no_identifier`) |
| Duplicate references (same DOI or same normalised title under two numbers) | both kept and checked; report warning `duplicate_reference`; abstract fetched once |
| Ambiguous lookup (title search returns several plausible matches, or only weak ones) | `NEEDS_REVIEW` (`ambiguous_match`), candidates listed; never auto-picked (D-054) |
| DOI resolves but the paper's title clearly differs from the cited title | `NEEDS_REVIEW` (`title_mismatch`) |
| Paper found, abstract missing | `ABSTRACT_UNAVAILABLE` (`no_abstract_published`) |
| Network unavailable / service error / rate-limited (HTTP 429 after retries) | `ABSTRACT_UNAVAILABLE` (`network_unavailable` or `rate_limited`); cached papers still work; retry offered |
| Several citations in one sentence (`[1, 3]`) | one row per (sentence, reference); each verified separately; no combined verdict |
| One paper cited by many sentences | abstract fetched once (cache), each sentence verified separately |
| Sentence without citation | one `UNCITED` row (no lookup, no model) |
| Model checkpoints missing / fail to load | upload, preview, mapping and retrieval still work; verify step disabled with a message; rows `VERIFICATION_ERROR` (`model_unavailable`) |
| Unexpected error while verifying one pair | that row `VERIFICATION_ERROR` (`unexpected_error`), others continue |
| Malformed file (wrong type, corrupt DOCX, empty text, too large, PDF without text) | no rows; a clear file-level error; nothing stored |

## 7. Result contract (D-044)
One **report check** holds report-level facts and one **row per (sentence, reference)** pair
(or per uncited sentence). Exported as JSON; CSV flattens the rows.

```text
ReportCheck
  report_filename        str            file name only — never the full path, never the full text
  file_type              "txt" | "md" | "docx" | "pdf"
  checked_at             ISO-8601 time
  vericite_version       str            + git commit when available
  models                 {selector_checkpoint, selector_sha256, label_checkpoint,
                          label_sha256, threshold, max_length}
  warnings               [str]          e.g. unsupported_citation_style, no_reference_list,
                                        duplicate_reference, docx_tables_skipped
  counts                 {status: {name: n}, verdict: {name: n}}
  (Phase 11 adds: git_commit, score_note, model_calls, references, resolutions — D-059)
  rows                   [ClaimCitationResult]

ClaimCitationResult
  row_id                 str            stable, e.g. "p3-s2-ref4"
  location               {paragraph: int, sentence: int, page: int | null}
  claim_sentence         str            as written (markers kept, for display)
  claim_text_for_model   str | null     markers removed; null for UNCITED
  citation_marker        str | null     exactly as written, e.g. "[1-3]"
  reference_number       int | null
  bibliography_text      str | null     the reference entry as written
  paper                  {title, doi, year, source_id, url} | null
  retrieval_status       "resolved" | "not_found" | "ambiguous" | "no_identifier" |
                         "title_mismatch" | "abstract_missing" | "network_error" |
                         "rate_limited" | "not_attempted"
  abstract_provenance    {source: "semantic_scholar" | "cache" | "user_file",
                          retrieved_at, sentence_count, splitter} | null
  status                 one of the six statuses in §5
  verdict                "SUPPORTS" | "CONTRADICTS" | "NEI" | null   (null unless VERIFIED)
  verdict_reason         "evidence_selected" | "no_evidence_selected" | null
  evidence               [{sentence_id, text, selector_score}]       (≤ 3, reading order)
  scores                 {SUPPORTS, NEI, CONTRADICTS} | null         raw, NOT calibrated
  review_reason          str | null     machine code (§6) + short human explanation
```
The `verdict`/`evidence`/`scores` fields come directly from `VerificationResult.to_dict()`
of the Phase 6 pipeline; nothing is recomputed or relabelled.

## 8. Paper lookup (Phase 7 live check, 2026-10-27)
Source: Semantic Scholar Graph API, `GET https://api.semanticscholar.org/graph/v1/paper/DOI:<doi>?fields=title,abstract,year,externalIds,url`,
called with the standard library (`urllib`). Observed in Phase 7 (TEST_LOG run 75):
- a made-up DOI → **HTTP 404** `{"error": "Paper with id DOI:… not found"}` — the clean
  signal for `CITATION_NOT_FOUND`;
- the free, keyless service returned **HTTP 429 twice** before answering → the client must
  retry with exponential backoff (honouring `Retry-After` when sent) and support an
  **optional** API key read from `SEMANTIC_SCHOLAR_API_KEY` in the environment or the
  git-ignored `.env` (never hard-coded, never committed, never logged), sent as the
  `x-api-key` header;
- **with the team's key** (added 2026-10-27): requests were accepted (HTTP 200), but at one
  request per 1.1 s two of four still got **429** → throttle to well above 1 s per request
  even with a key; the cache (each paper fetched once) is essential;
- a lookup by SciFact corpus ID returned a *different record* of the same study ("Peer
  Review Process File…") with no DOI and **no abstract** → the title-mismatch check and
  `ABSTRACT_UNAVAILABLE` are real, common outcomes, not corner cases;
- one DOI lookup (a DOI written from memory) returned 404 — inconclusive (wrong DOI or not
  indexed), which is exactly why `CITATION_NOT_FOUND` never claims fabrication.
**Built in Phase 10 (D-056, D-057):** DOI lookup first; title search (`/paper/search`, top 5,
title only) when there is no DOI and a reliable title; fields
`paperId,title,abstract,year,authors,externalIds,url`; ≥1.1 s between requests, up to 4 attempts with
back-off; title candidates checked locally (similarity, year ±1, author surnames).
An offline abstracts file (`--abstracts`, JSON keyed by DOI) and the local cache let a demo
run without the network. **PubMed** (NCBI E-utilities) is the second source (D-067): asked by DOI when Semantic
Scholar has no abstract, does not know the DOI, or fails; `CITATION_NOT_FOUND` needs "not found" from both.

## 9. Privacy and local storage (D-045)
- **Local only.** The app binds to `127.0.0.1`; there are no accounts and no server.
- **The uploaded report is never written to disk by VeriCite.** It is held in memory for
  the session only; closing the session discards it. Results are kept in memory until the
  user exports them; exports go to the user's download, nowhere else.
- **What leaves the laptop:** only DOIs, and — for references without a DOI — the reliably
  extracted paper **title** (D-054; public bibliographic information, not report text) to
  Semantic Scholar; DOIs (and the PMID PubMed returns) also to **PubMed/NCBI** for abstracts (D-067;
  no e-mail address sent). **Exception (D-073, D-074):** when an OpenAI key is in `.env`, each verified
  sentence and its paper's abstract go to OpenAI (`store: false`); `VERICITE_AI_CHECK=off` disables it. Otherwise **report sentences never leave
  the laptop** (the D-018 `--search` stretch, which would send them, stays out of the MVP).
- **Cache:** one SQLite file `<data_dir>/cache/papers.sqlite` (`VERICITE_DATA_DIR`,
  default `data/`), git-ignored, holding only paper metadata and abstracts keyed by DOI or
  lookup query, with retrieval time; only answers that found something (failures and "not found"
  are retried next time), expiring after 30 days. **No report text, no claims, no results, no API key.** Cleared with
  `python -m vericite clear-cache` or the app's "Clear cache" button.
- **No telemetry:** Streamlit's usage statistics are switched off in the repository's
  `.streamlit/config.toml` and in `python -m vericite app` (`browser.gatherUsageStats false`, D-061).
- **Uploads (built, Phase 12):** Streamlit holds the uploaded file in memory
  (`MemoryUploadedFileManager`); VeriCite never writes it. Exports contain no API key, cache path or
  machine path.
- **Logs** contain counts and error codes, never report sentences.

## 10. Limitations shown in the app
Abstracts only (not full text); trained on biomedical claims; scores are not calibrated
probabilities; long sentences with several claims are judged as a whole; the selector may
reject valid evidence in other domains (Phase 6, HealthVer); only numeric citation styles;
predictions can be wrong — VeriCite is a reading aid, not a judge.
