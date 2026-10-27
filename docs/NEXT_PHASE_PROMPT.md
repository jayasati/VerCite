# Next phase prompt — Phase 11: report-check engine and export

*Run only after the team approves Phase 10. Not executed automatically.*

Read `CLAUDE.md`, `docs/PRODUCT_SPEC.md` (§5–§7, §9–§10), `docs/DECISIONS.md` (D-040–D-057),
`docs/ARCHITECTURE.md`, `docs/PROJECT_STATE.md` / `.json`, `docs/PHASE_REPORTS/PHASE_06.md`
(pipeline contract) and `PHASE_10.md`. Inspect `git status`. Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 10 APPROVED in the project state. Otherwise stop.
- No uncommitted team changes your work could overwrite.
- `python -B -m pytest` passes (252 passed, 1 skipped at the end of Phase 10).
- Both checkpoint folders exist (`checkpoints/finetuned/phase4_rationale_selector_seed42`,
  `phase5_label_predictor_seed42`); if not, stop and say so — do not retrain.

GOAL
One call turns an uploaded report into a complete `ReportCheck` (PRODUCT_SPEC §7): extraction
(Phase 8) → mapping (Phase 9) → lookup (Phase 10) → verification with the existing
`VeriCitePipeline` (D-046) → JSON and CSV export. No UI.

TASKS
1. `vericite/report/check.py`: `check_report(filename, data: bytes, pipeline, resolver, ...) -> ReportCheck`.
   Reuse `extract_upload`, `map_citations`, `lookup_mapping`; never re-implement them.
   Abstract sentences come from `mapping.resolutions` (by `reference_number`), never from re-splitting.
2. Verification: for every row with `status is None` after lookup, call
   `pipeline.verify(row.claim_text_for_model, abstract_sentences)` and copy `verdict`,
   `verdict_reason`, `evidence`, `scores` from `VerificationResult.to_dict()` unchanged; status
   `VERIFIED`. Identical (claim text, paper) pairs are verified once and shared. Rows with any
   other status keep `verdict = null`; the model never sees them.
3. Failures: checkpoints missing or `PipelineLoadError` → mapping and lookup still returned, every
   would-be-verified row `VERIFICATION_ERROR` (`model_unavailable`); an exception on one pair → that
   row `VERIFICATION_ERROR` (`unexpected_error`), the rest continue.
4. Report-level fields: `checked_at`, `vericite_version` (+ git commit if available, no failure if
   not), `models` (checkpoint folder names, SHA-256 of the weight files — reuse the Phase 6
   fingerprint code — threshold 0.15, max length), `warnings`, `counts` per status and per verdict.
   File name only, never a path; never the full report text in the output beyond the row sentences.
5. Export: `to_json()` (the §7 shape) and `to_csv()` (one line per row; evidence joined; scores as
   columns; UTF-8 with BOM so Excel opens Greek letters correctly — justify or drop the BOM in a decision).
6. CLI: `python -m vericite check-report <file> [--offline] [--abstracts f] [--refresh]
   [--device cpu|cuda] [--json out.json] [--csv out.csv]` (stdout JSON when no output file).
   Default device: cuda if available, else cpu. Show a one-line progress count on stderr.
7. Tests with a **fake pipeline** (no model weights in tests) and the Phase 10 fake transport:
   VERIFIED rows carry exactly the fake's output; NEI with `no_evidence_selected` stays a verdict;
   non-null statuses never reach the pipeline; duplicate pairs verified once; model unavailable;
   one pair raising; counts; JSON round trip; CSV columns and escaping (commas, quotes, newlines,
   Greek letters); no file path or API key in any output.
8. One real end-to-end run on `tests/fixtures/reports/sample_report.docx` with `--offline` and a
   synthetic `--abstracts` file (CPU and GPU if available): record the real verdicts and timings in
   TEST_LOG, labelled synthetic. Report **no accuracy** for reports — none is measured (D-017).
9. Do NOT build any UI (Phase 13), train or tune anything, change the threshold, or open
   `annotation/` labels, the SciFact dev split or HealthVer test (Phase 12).

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_11.md` (what was built, real outputs, limitations, manual steps, 5 viva
Q&A); update TEST_LOG, PROJECT_STATE (.md/.json → COMPLETED_WAITING_FOR_APPROVAL), DECISIONS,
ARCHITECTURE, README, PRODUCT_SPEC (if the contract changed), CLAUDE.md; write but do not run
NEXT_PHASE_PROMPT.md for Phase 12 (final held-out evaluation). Suggest a commit message; do not
commit. Stop.
