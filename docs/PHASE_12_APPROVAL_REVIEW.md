# Phase 12 approval review — local app

*Date: 2026-10-27. Read-only review: no code, status or commit changed; Phase 12 stays
COMPLETED_WAITING_FOR_APPROVAL. Every result below was re-run for this review unless marked "from the phase".*

## Verdict: **NEEDS FIXES** (one confirmed bug, small; everything else verified)
The app meets the Phase 12 acceptance criteria except one: on a model-load failure, the **Windows user
name and checkpoint path can appear in the page, the JSON export and the Markdown export** (finding B1).
The fix is small (a few lines + a non-vacuous test). After it, the recommendation would be READY FOR TEAM APPROVAL.

## 1. Acceptance criteria (team's Phase 12 prompt)
| Criterion | Status | Evidence (this review) |
|---|---|---|
| A teammate can start the app with the documented command | ✔ (not yet by a teammate) | `python -m vericite app --dry-run` prints the Streamlit command; that command started a server: health `ok` after 3.1 s, `GET /` 200 |
| Upload a sample report; preview text, citations, references | ✔ | real page (AppTest): `.docx` → "9 text blocks · 4 references · 7 … pairs", `.txt` → "5 text blocks · 4 references · 7 … pairs · 1 uncited", 3 preview tables, no errors; `.md` via the same function: 2 mapped, 3 review |
| One result per claim–reference pair, clear unresolved statuses | ✔ | results table + one expander per row; 9 values in `logic.RESULTS`, each with a meaning |
| Evidence inspectable for model verdicts | ✔ | expander: evidence sentences, abstract with evidence in bold, raw-score table labelled "uncalibrated" |
| CSV and readable report exports work | ✔ | CSV/Markdown/JSON from one check: 9/9/9 rows, same row ids, results and evidence (§8) |
| Existing Phase 6 ML tests and all app tests pass | ✔ | 304 passed, 1 skipped (§12) |
| No connection to another project | ✔ | `test_no_connection_to_other_projects` (no "autoresearch", "CiteTrace", "openai", "chatgpt", "tavily" in `vericite/`) |
| Do not export secrets or private cache paths | ✘ partly | API key and cache path: never present (§9). **Machine path with user name: present after a model-load failure (B1)** |
| Limitations notice; data explanation; clear cache | ✔ | `st.info(LIMITATIONS)` on every run (tested); sidebar "Your data" + Clear paper cache |
| No accuracy figure from verdict counts | ✔ | `summary()` has counts only (tested); page and Markdown say counts are not accuracy |
| Progress/loading states; failures shown; other results kept | ✔ | `st.status` + `st.progress`; model failure test keeps lookup results and shows the cause |
| No login, cloud, chat, AI summaries, dashboards | ✔ | none present |

Display note: the prompt names the verdict `NOT_ENOUGH_INFO`; the app shows the project's label `NEI` with the
meaning "not enough information" (D-061). Not a defect, but say so in the viva.

## 2. Files created and modified (uncommitted, on top of `38e97b5`)
New: `vericite/app/__init__.py` (1 line), `vericite/app/logic.py` (296), `vericite/app/streamlit_app.py` (235),
`.streamlit/config.toml` (9), `tests/test_app.py` (372, 33 tests), `docs/PHASE_REPORTS/PHASE_12.md`.
Modified (15 files, +319/−90): `vericite/__main__.py` (`app` command; `default_device` moved), `vericite/report/check.py`
(`verify_mapping`, `default_device`, `git_commit` `-dirty`, path replacement, unused import), `vericite/lookup/resolve.py`
(`candidate_papers`, `lookup_provenance`, `select_candidate`), `vericite/lookup/matching.py` (`TitleDecision.papers`),
`tests/test_check_report.py` (**one test added, no line removed**), `requirements.txt` (`streamlit==1.66.1` with reason),
and docs (CLAUDE.md, README, ARCHITECTURE, DECISIONS D-061–D-063, PRODUCT_SPEC §9, TEST_LOG 116–125, state files,
NEXT_PHASE_PROMPT renumbered to Phase 13). Git history: Phases 8–9 `0436100`, 10 `01e37a3`, 11 `38e97b5` — Phase 12
can be committed on top without rewriting history.

## 3–11. Verification details
- **3 Entry point:** `python -m vericite app` → `python -m streamlit run vericite/app/streamlit_app.py --server.address
  127.0.0.1 --server.port 8501 --browser.gatherUsageStats false`; missing Streamlit → message + exit 2. README and
  PHASE_12.md give the same command; `pip install -r requirements.txt` installs Streamlit.
- **4 Upload/extraction:** TXT, MD, DOCX read through `logic.read_upload` (the page's only path) — see table above.
  Invalid/empty files (PDF, .exe, corrupt DOCX, empty, blank) give readable errors (tests).
- **5 Lookup, candidates, ambiguity:** `review_items` lists only `NEEDS_REVIEW` references with candidates; default
  "Keep for review"; a choice runs the normal abstract handling, marks `selected_by: user` and "paper chosen by: you";
  a choice without an abstract → `ABSTRACT_UNAVAILABLE`; impossible choices raise; Phase 9 review rows of the same
  reference never change (mutation-tested in the phase). Candidates come from the original lookup (no new request).
- **6 Phase 11 integration:** the page calls `verify_mapping`, which is the second half of `check_mapping`; the same
  `verify_rows` runs; the real-model page test gives the same counts as the Phase 11 CLI run.
- **7 Evidence and scores:** evidence sentences listed and bolded inside the abstract; heading "Raw model scores —
  uncalibrated, not the chance that the sentence is true"; CSV columns `raw_score_*`; Markdown "Raw model scores
  (uncalibrated)"; JSON carries `score_note`.
- **8 Export consistency:** one check exported three ways: CSV 9 rows, JSON 9 rows, Markdown 9 sections; row ids,
  results and evidence texts identical; JSON counts equal the page summary.
- **9 Secrets and paths:** with the real `.env` key loaded (compared in memory, never printed): no key, home path,
  repository path or `papers.sqlite` in any export of a normal run. **After a model-load failure: see B1.**
- **10 Model-load failure:** page shows "The models could not be loaded … Mapping and lookup results are kept below";
  rows become `VERIFICATION_ERROR`; no verdicts; lookup table stays (test). A failed load is not cached.
- **11 Local binding:** `netstat -ano` while running: only `127.0.0.1:8599`; `.streamlit/config.toml` also sets 127.0.0.1.

## 12–14. Tests
- `python -B -m pytest -rs` → **304 passed, 1 skipped** in 81.0 s. Skipped: `tests/test_lookup.py:511`
  `test_live_semantic_scholar_doi` — needs the network and `VERICITE_LIVE_TESTS=1` (by design, D-056).
- Per file: test_lookup 52, test_citation_mapping 45, test_extract 37, **test_app 33**, test_check_report 19,
  test_examples 18, test_label_model 17, test_pipeline 15, test_scifact_metrics 12, test_rationale_model 11, others 45.
- **Both real-model integration tests ran:** `test_app.py::test_integration_page_with_real_models PASSED`,
  `test_check_report.py::test_integration_real_models_on_synthetic_fixture PASSED`.
- **Phase 11 fixes:** `git_commit` `-dirty` (new unit test), path replacement (B1: incomplete), unused import removed;
  `pytest tests/test_check_report.py tests/test_lookup.py` → 70 passed, 1 skipped; no Phase 11 test was edited.

## 15. Implemented but never tested in a real browser
All page behaviour was tested in-process with Streamlit's AppTest, plus one real server start (HTTP only). Not seen in a
browser: drag-and-drop upload widget; the sidebar abstracts uploader; the automatic browser opening; progress bar and
status animations; expander layout and bold evidence rendering; download buttons actually saving files; the CSV
opening in Excel (BOM); "Clear paper cache" from the browser; radio buttons for candidates; page layout on a small
screen. No screenshots exist.

## Findings (bugs and risks)
| # | Severity | Finding | Evidence | Suggested fix |
|---|---|---|---|---|
| **B1** | **Medium (confirmed bug)** | On a model-load failure the cause still contains the absolute path, including the Windows user name, so it reaches the page, the JSON export and the Markdown export. `str(error).replace(str(checkpoint_dir), …)` misses the second copy, which the chained `OSError` prints in escaped form (`C:\\\\Users\\\\jayra\\\\…`). The test `test_load_failure_cause_has_no_machine_path` passes **vacuously** for the same reason. | cause for `~/some_folder/ckpts`: contains the user name → True; JSON export of a failed run contains the folder name | Report only the model name and error type (e.g. "cannot load rationale selector: FileNotFoundError (vericite_selector.json)"), or replace both plain and escaped forms; test against the user name, not the raw path |
| R1 | Low | Summary "claim–reference pairs" counts only rows with a reference number; `ambiguous_marker` and author-year review rows are in neither the pair count nor the uncited count (e.g. `multiple_and_ranges.md`: 13 rows, 11 "pairs") | review script | Count "rows needing review without a reference" separately, or word it "sentence–reference rows" |
| R2 | Low | A new upload with the same name and size as the previous one is not re-read (change detection uses name + size) | `streamlit_app.py:69` | Use `uploaded.file_id` |
| R3 | Low (security) | CSV cells beginning with `=`, `+`, `-`, `@` are exported unchanged; Excel may treat them as formulas (CSV injection) | claim starting `=HYPERLINK(` stays in the cell | Prefix such cells with `'` |
| R4 | Low (privacy) | Report text is rendered as Markdown in the page, and Markdown image syntax survives the Markdown export: a report containing `![x](http://…)` makes the viewer fetch a remote image (reveals the viewer's IP; contradicts "nothing leaves the laptop" for the browser) | `streamlit_app.py:172`; export keeps `![img](` | Show report text with `st.text`/escaped Markdown; escape `!`, `[`, `]` in `md()` |
| R5 | Low | `git_commit` uses `--untracked-files=no`: brand-new uncommitted files alone do not mark `-dirty` | `check.py` | Include untracked files under `vericite/` |
| R6 | Low (UX) | Changing a candidate choice after verifying leaves the old results visible until Verify is pressed again | page flow | Clear results when a choice changes |
| — | open from Phase 11 | #3 `--device cuda` message wording, #4 PRODUCT_SPEC §7 field names, #5 `selector_score` not in `score_note`, #7 `CUDA_VISIBLE_DEVICES=""` | `PROJECT_STATE.json` | unchanged |

## Known limitations (unchanged by fixes)
Abstracts only; biomedical training data; scores uncalibrated; verdicts can be wrong; candidates limited to the
lookup's top 5; model loading 15–30 s per app run; every row gets an expander (use the filter on long reports);
results are not accuracy — Phase 13 measures accuracy on held-out data.

## Manual browser testing instructions (for a teammate, ~10 minutes)
1. `python -m pip install -r requirements.txt`, then `python -m vericite app`. The browser opens http://localhost:8501;
   the blue limitations notice is at the top.
2. Sidebar: tick **Offline**; upload `tests/fixtures/check/synthetic_abstracts.json`; device **auto**.
3. Drag `tests/fixtures/check/synthetic_report.md` onto the uploader. Check "5 references · 8 cited sentence–reference
   pairs"; open the three preview tabs.
4. **Find papers** → refs 1–3 found, 4 `ABSTRACT_UNAVAILABLE`, 5 `NEEDS_REVIEW` (`no_identifier`).
5. **Verify the cited sentences** → loading message, progress bar, then six counts (with real models: SUPPORTS 4,
   CONTRADICTS 1, NEI 1, ABSTRACT_UNAVAILABLE 1, NEEDS_REVIEW 1, UNCITED 1; synthetic, not accuracy).
6. Filter to CONTRADICTS; open the row: evidence sentence bold in the abstract; raw-score table says uncalibrated.
7. Download all three files; open the CSV in Excel (accents and `µ`/`β` must display) and the Markdown in any viewer.
8. Upload a `.pdf` and an empty `.txt` → red messages naming the problem.
9. Set `VERICITE_CHECKPOINT_DIR` to an empty folder, restart, verify → red message; lookup table still shown.
   **Check whether the message shows your user name (B1).**
10. Candidate choice needs the network: untick Offline, upload a report whose reference has no DOI but a quoted title
    shared by several papers; pick one; verify; the row says "paper chosen by: you (candidate choice)".
11. **Clear paper cache** → confirmation; `data/cache/papers.sqlite` is gone.
Record the outcome of each step in `docs/TEST_LOG.md`.

## Five likely viva questions
1. **How do you know the app gives the same results as the tested pipeline?** It calls the same functions: the page
   runs lookup and then `verify_mapping`, the second half of the Phase 11 orchestrator, which calls the frozen Phase 6
   pipeline. The real-model page test gave exactly the counts of the Phase 11 command-line run.
2. **Where does an uploaded report go?** Streamlit keeps it in an in-memory store (checked in its source); VeriCite
   never writes it. Only DOIs or titles go to Semantic Scholar. The only file written is the paper cache, which has no
   report text.
3. **Why is the UI tested without a browser, and is that enough?** Streamlit's AppTest runs the real page script and
   lets tests click buttons and read the elements, so every step and failure state is tested quickly and offline. It
   does not test how the browser draws things, so a manual browser run is still required before approval.
4. **What did the review find, and why does it matter?** When models fail to load, the error message can contain the
   user's folder path, including the user name, and it can end up in an exported file. That is a privacy leak in a file
   people may share. The fix is to report only which model failed and the error type.
5. **Why NEI and not a percentage of correct citations?** NEI is a verdict about one sentence and one abstract. A
   percentage would need human labels to compare against; without them it would only count what the model said.
   Phase 13 measures accuracy on held-out labelled data.

## Final recommendation
**NEEDS FIXES** — fix B1 (and its vacuous test) before approval; R1–R6 are low and can be fixed now or recorded as
open items. After B1 is fixed and a teammate has run the manual browser steps once, the phase is ready for team approval.
Phase 12 remains **COMPLETED_WAITING_FOR_APPROVAL**; Phase 13 has not been started.

## Fixes applied after this review (2026-10-27, team: "fix B1 and R1-R6"; D-064)
| # | Fix | Test that now catches a regression (each verified by reverting the fix) |
|---|---|---|
| B1 | load failures report only model, error type and file name (`check.load_failure_cause`) | `test_load_failure_cause_names_the_model_and_error_only`, `test_load_failure_cause_for_missing_gpu`, `test_exports_hold_no_secrets_or_machine_paths` (real failure from a folder under the home directory; checks the **user name**) |
| R1 | summary adds "cited sentences that could not be tied to one reference"; all rows accounted for | `test_summary_accounts_for_every_row` |
| R2 | upload change detection by `file_id` | `test_page_rereads_a_different_file_with_the_same_name_and_size` |
| R3 | formula-like CSV cells prefixed with `'` | `test_csv_neutralises_formula_cells` |
| R4 | all report/paper text escaped in page and Markdown export | `test_markdown_escaping_blocks_links_images_math_and_tables`, `test_page_shows_report_text_escaped` |
| R5 | `-dirty` also for untracked files | `test_git_commit_marks_uncommitted_changes` |
| R6 | changed candidate choice clears results | `test_page_changed_choice_clears_old_results` |
End-to-end B1 check (TEST_LOG run 130): `check-report` with checkpoints "under" the home folder → no user name in JSON
or stderr. Full suite after the fixes: **311 passed, 1 skipped** (run 132); server start re-checked (run 131).
Still open: Phase 11 review #4, #5, #7 (low); real-browser testing (§15) — a teammate must run the manual steps.
**Updated recommendation: READY FOR TEAM APPROVAL** once a teammate has run the manual browser steps above
(the review's code findings are fixed). Phase 12 remains COMPLETED_WAITING_FOR_APPROVAL.
