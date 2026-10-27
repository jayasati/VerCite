# Phase 12 — Local app (upload, review, verify, export)

*Date: 2026-10-27. Status: APPROVED (D-065). Numbering per D-062 (app = 12, final evaluation = 13).*

## Pre-flight gate (TEST_LOG run 116)
Phase 11 `APPROVED` (D-060); tree clean at `38e97b5`. The gate stopped on three open points and the
team decided them before any scaffolding: **Streamlit** (P-14 → D-061), **app = Phase 12, final
held-out evaluation = Phase 13** (D-062), **users may choose candidates** (P-17 → D-063).

## The interface in plain language
One page, worked from top to bottom:
1. **Upload** a `.txt`, `.md` or `.docx` report (PDF is refused with a clear reason).
2. **Preview** what VeriCite found: the extracted text, the reference list (DOI, detected title) and
   every cited sentence with its marker and reference number.
3. **Find papers**: VeriCite looks up each cited reference (DOI first, then title). A table shows what
   was found. If the service could not be reached, it says so — those are *not* "not found" — and
   "Look up again" retries. Where several papers could match, you may pick one or leave it for review.
4. **Verify**: the two trained models check each sentence against its own cited abstract. A progress
   bar shows loading and checking; if the models cannot load, the page says exactly why and keeps
   everything else.
5. **Results**: counts per result, a filter, a table with one row per sentence–reference pair, and an
   expandable panel per row: the sentence, the reference as written, the paper, where the abstract came
   from, the evidence sentences (bold in the abstract), and the **raw, uncalibrated** scores.
6. **Download** CSV, a readable Markdown summary, or the full JSON.
A limitations notice is always at the top; the sidebar explains what happens to your data and has a
**Clear paper cache** button.

## Startup (exact commands, from the repository root)
```
python -m pip install -r requirements.txt     # once; adds streamlit==1.66.1
python -m vericite app                        # opens http://localhost:8501 (Ctrl+C to stop)
python -m vericite app --port 8600            # another port
python -m vericite app --dry-run              # print the Streamlit command only
```
Verified (run 123): the printed command started the server; health `ok` after 3.0 s; listening only on
`127.0.0.1`. (For that check `--server.headless true` was added so no browser window opened.)

## What was built
| File | Purpose |
|---|---|
| `vericite/app/logic.py` | all app behaviour as plain functions (upload, tables, lookup, candidate choice, verification, summary, filter, row details, exports, cache) |
| `vericite/app/streamlit_app.py` | the page; calls only `logic` and the Phase 8–11 code |
| `.streamlit/config.toml` | 127.0.0.1, usage statistics off, 5 MB upload limit |
| `vericite/__main__.py` `app` | one documented start command |
| `vericite/lookup/resolve.py` `select_candidate`, `candidate_papers`; `matching.py` `TitleDecision.papers` | P-17 (D-063) |
| `vericite/report/check.py` `verify_mapping`, `default_device`, `git_commit` `-dirty`, path removed from load errors | D-061; Phase 11 review items #1, #2, #6 |
| `tests/test_app.py` | 32 offline tests (logic + AppTest of the page) + 1 real-model page test |
| `requirements.txt` | `streamlit==1.66.1` with its reason |

## Result values shown (D-061)
`SUPPORTS`, `CONTRADICTS`, `NEI` (= not enough information) appear only when the model ran.
`CITATION_NOT_FOUND`, `ABSTRACT_UNAVAILABLE`, `NEEDS_REVIEW`, `UNSUPPORTED_CITATION_STYLE` (a
`NEEDS_REVIEW` reason, shown separately), `VERIFICATION_ERROR` and `UNCITED` are statuses, each with a
one-line meaning in the page and the Markdown export. No overall accuracy or report score is shown.

## Data and privacy
- The uploaded file is held **in memory** (Streamlit's `MemoryUploadedFileManager`, checked in the
  installed source, run 118); VeriCite never writes it. Closing the tab or uploading another file discards it.
- Only DOIs and extracted titles are sent to Semantic Scholar; sentences never leave the laptop.
- The only file written is the paper cache `data/cache/papers.sqlite` (metadata and abstracts, no report
  text); **Clear paper cache** or `python -m vericite clear-cache` deletes it.
- Results live in the session until downloaded. Exports hold no API key, cache path or machine path (tested).

## Real run through the page (run 122 — real checkpoints, CPU, synthetic text; NOT an accuracy result)
`tests/fixtures/check/synthetic_report.md`, Offline on, `synthetic_abstracts.json` uploaded in the sidebar:
- preview: "4 text blocks · 5 references · 8 cited sentence–reference pairs · 0 need review · 1 uncited sentences"
- results: SUPPORTS 4 · CONTRADICTS 1 · NEI 1 · ABSTRACT_UNAVAILABLE 1 · NEEDS_REVIEW 1 · UNCITED 1 —
  "8 claim–reference pairs · 6 verified by the model · 1 uncited sentences. Counts are not an accuracy score for the report."
- 9 expandable rows, 3 download buttons. Identical verdicts to the Phase 11 CLI run (run 111).
No screenshots were captured (no browser automation is installed).

## Export example (run 124, same real run)
CSV row (selected columns): `b1-s1-r2`, `[2]`, "A second synthetic trial of Drug X", `10.1234/fake.1102`,
`CONTRADICTS`, evidence "Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change
with placebo.", `raw_score_CONTRADICTS` 0.9985…, `abstract_source` `user_file`, `git_commit` `38e97b5-dirty`.
Markdown (excerpt):
```
### b1-s1-r2 — CONTRADICTS
- **Sentence:** Drug X raised systolic blood pressure in adults [2].
- **Citation:** [2] → reference 2: 2. Roe, A. (2021). "A second synthetic trial of Drug X". …
- **Paper:** A second synthetic trial of Drug X (2021), DOI 10.1234/fake.1102; paper chosen by: automatic
- **Abstract source:** user\_file, retrieved offline file
- **Evidence (sentence 2):** Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change with placebo.
- **Raw model scores (uncalibrated):** SUPPORTS 0.001, NEI 0.000, CONTRADICTS 0.999
```
The Markdown file opens with the limitations, the score note and "No overall accuracy is computed".

## Tests (exact commands and outputs)
```
python -B -m pytest tests/test_app.py   # 33 passed (incl. the real-model page test, ~17-25 s)
python -B -m pytest                     # 304 passed, 1 skipped in 87.0 s (TEST_LOG run 125)
```
Skipped: the live Semantic Scholar test (needs `VERICITE_LIVE_TESTS=1`). Phase 6 ML tests unchanged and passing.
Covered: upload; invalid files (PDF, .exe, corrupt DOCX) and empty/blank files; bad abstracts file;
preview tables; candidate listing, choice, "keep for review", choice without abstract, refused choices,
Phase 9 rows untouched; every result value; summary without accuracy; filter; row details with evidence;
CSV (BOM, columns, commas/quotes/Greek), Markdown, no secrets/paths; model-load failure (page keeps
results); lookup failure message; "Look up again" clears old verdicts; local-only start command; no
reference to other projects. Mutation testing (run 121) found 3 untested behaviours; tests were added.

## Manual acceptance steps (for a teammate)
1. `python -m vericite app` → browser opens at http://localhost:8501; the blue limitations notice shows.
2. Sidebar: tick **Offline**, upload `tests/fixtures/check/synthetic_abstracts.json`, device **auto**.
3. Upload `tests/fixtures/check/synthetic_report.md` → "5 references · 8 cited sentence–reference pairs";
   open the three preview tabs.
4. **Find papers** → table: refs 1–3 found, 4 ABSTRACT_UNAVAILABLE, 5 NEEDS_REVIEW (`no_identifier`).
5. **Verify the cited sentences** → after loading, six counts as in "Real run" above.
6. Filter to CONTRADICTS → one row; open it: evidence sentence 2 is bold in the abstract; raw scores table.
7. Download CSV and Markdown; open the CSV in Excel (one row per pair).
8. Upload a `.pdf` → red message "This file cannot be checked: PDF files are not supported (D-049) …"; upload an empty `.txt` → "… The file is empty. (empty_file)"
9. Rename `checkpoints/finetuned` temporarily (or set `VERICITE_CHECKPOINT_DIR` to an empty folder), verify →
   red message naming what failed, results show VERIFICATION_ERROR; restore the folder.
10. **Clear paper cache** → confirmation message.

## 90-second demonstration script
- *0–10 s:* "VeriCite checks whether the papers a report cites actually support its sentences. It runs only
  on this laptop." Point at the limitations notice.
- *10–25 s:* Upload the sample report. "It found 5 references and 8 cited sentence–reference pairs; this
  sentence has no citation, so it is listed but never judged."
- *25–40 s:* Find papers. "Each reference is looked up by DOI; only the DOI or title leaves the laptop. Reference
  4's paper has no abstract and reference 5 has no identifier — they are labelled, not guessed."
- *40–60 s:* Verify. "Each sentence is checked against its own cited abstract by our two fine-tuned models. Here
  are the counts — not an accuracy score." Filter to CONTRADICTS and open the row: "the model chose this
  sentence of the abstract as evidence; the scores are raw and uncalibrated."
- *60–80 s:* Open the `[1, 2]` sentence: "two papers, two separate checks — never merged."
- *80–90 s:* Download the CSV and Markdown. "Everything is traceable: sentence, citation, paper, abstract source, model version."

## Known limits
- No screenshots or real-browser test; the page is tested in-process with Streamlit's AppTest, plus one real
  server start (health check) — a teammate should do the manual steps once.
- Every row gets an expander; very long reports make the page long (use the filter).
- Model loading takes 15–30 s the first time per app run; weights are hashed for provenance each load.
- Candidate choice uses the candidates from the lookup; papers outside the top 5 cannot be chosen.
- All earlier limits hold: abstracts only, biomedical training data, uncalibrated scores, possible errors.

## Changed files
New: `vericite/app/{__init__,logic,streamlit_app}.py`, `.streamlit/config.toml`, `tests/test_app.py`,
`docs/PHASE_REPORTS/PHASE_12.md`. Modified: `vericite/__main__.py`, `vericite/report/check.py`,
`vericite/lookup/{resolve,matching}.py`, `tests/test_check_report.py`, `requirements.txt`, `CLAUDE.md`,
`README.md`, `docs/{ARCHITECTURE,DECISIONS,PRODUCT_SPEC,TEST_LOG,PROJECT_STATE,NEXT_PHASE_PROMPT}.md`,
`docs/PROJECT_STATE.json`.

## Five viva questions with answers
1. **Why Streamlit and not a hand-made web page?** It gives upload, tables, expanders and downloads in a few
   lines of Python and has an in-process test tool (AppTest), so a student team can build and test the page
   quickly. It runs only on 127.0.0.1 with usage statistics off. All logic stays in plain functions, so the UI
   could be replaced without touching verification.
2. **Why is there no "report accuracy" figure?** Verdict counts describe what the model said, not whether the
   model was right; a report with many SUPPORTS could still be wrong if the model erred. Accuracy can only be
   measured against human labels, which is the Phase 13 evaluation.
3. **What happens to an uploaded report?** It is held in memory by Streamlit (we checked its source) and never
   written by VeriCite. Only DOIs or titles go to Semantic Scholar. The only file on disk is the paper cache,
   which holds no report text and can be cleared from the sidebar.
4. **If a user picks a candidate paper, is the result as trustworthy as an automatic match?** It is verified the
   same way, but it depends on the user's choice, so the row and exports say "paper chosen by: you". The default is
   to keep it for review; nothing is picked silently.
5. **What does the page do if the models are missing?** Upload, preview and lookup still work; the verify step
   reports exactly what failed (e.g. "cannot load rationale selector…"), rows become VERIFICATION_ERROR, and no
   verdict is shown — there is no fallback model.

## After the approval review
`docs/PHASE_12_APPROVAL_REVIEW.md` found one bug (B1: user name could reach exports after a model-load
failure) and six low risks (R1–R6); all fixed on the team's instruction (D-064) with tests that catch each
regression. Suite: **311 passed, 1 skipped** (TEST_LOG run 132). Real-browser testing is still outstanding.

## Suggested commit message (not committed)
```
Phase 12: local Streamlit app for upload, review, verification and export

- vericite/app: logic.py (plain functions) + streamlit_app.py (thin page); python -m vericite app
- candidate choice for ambiguous/mismatched references (P-17, D-063)
- CSV / Markdown / JSON exports without secrets or paths; counts without accuracy
- git_commit marks -dirty; load errors without machine paths (Phase 11 review #1, #2)
- 32 AppTest/logic tests + real-model page test; D-061..D-063; phases renumbered (D-062)
- approval-review fixes B1, R1-R6 (D-064): no user name in exports, escaped report text,
  CSV formula cells neutralised, file_id upload detection, complete counts, -dirty for new files
```
