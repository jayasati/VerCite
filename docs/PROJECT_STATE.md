# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **7 — Standalone product scope and Phase 8–13 plan** |
| Phase status | **COMPLETED_WAITING_FOR_APPROVAL** |
| Product | **Standalone local upload-and-check app** (D-040); spec in `docs/PRODUCT_SPEC.md` |
| Compute mode | **A — laptop only** (D-025); no training planned in Phases 8–13; app runs on CPU (~2 s per abstract) |
| Python | 3.11.9 `.venv`; torch 2.14.1+cu130, transformers 5.21.0, sentencepiece 0.2.2, scikit-learn 1.9.1 |
| Models in use | selector `checkpoints/finetuned/phase4_rationale_selector_seed42` (threshold 0.15); label predictor `checkpoints/finetuned/phase5_label_predictor_seed42` |
| Pipeline contract | `vericite.pipeline.VeriCitePipeline` (D-046) |
| Locked until Phase 11 | official SciFact dev (D-005) **and** HealthVer test (D-037, D-047) |
| Next allowed phase | **Phase 8 — report reading & citation mapping**, after approval |
| Git | branch `main`, no remote; Phase 6 `ddc09b8`, review + approval `5fe8deb`. Phase 7 **not committed**. |

## Phase plan (D-047)
0–6 ✔ (audit, foundation, data, evaluation, selector, label predictor, pipeline) ·
7 product scope + plan ✔ (awaiting approval) · 8 report reading & citation mapping (+ fix D1) ·
9 paper lookup & abstracts · 10 report-check engine & export · **11 final held-out evaluation**
(SciFact dev, HealthVer test, real-report set D-028; once, frozen) · 12 standalone app ·
13 hardening, documentation, release

## Completed work
- Phases 0–6: see their reports (Phase 6 review: `docs/PHASE_06_APPROVAL_REVIEW.md`).
- Phase 7: product spec, pipeline call contract, fresh-process checkpoint smoke test (GPU and
  CPU), live Semantic Scholar check (with and without the team's key), UI recommendation,
  Phase 8–13 plan (`PHASE_07.md`). Documentation only.

## Test evidence
118 tests passing (unchanged since Phase 6). Phase 7 smoke tests: TEST_LOG runs 74–77.

## Actual results (validation / HealthVer DEV — not held-out)
Oracle pipeline abstract-rationalized F1 0.732 (TF-IDF 0.314); BM25 top-3 0.486; HealthVer dev
given-evidence macro-F1 0.574 (TF-IDF 0.355); HealthVer dev pipeline 0.456.

## Blockers / decisions needed
- **P-13** add `pypdf` for PDF? · **P-14** Streamlit for the app? (recommended) ·
  **P-15** title lookup for references without DOI? · P-16 second abstract source (optional) ·
  P-17 manual paper choice in the app (optional).
- Open items: **D1** fix first in Phase 8; **R1** back up the checkpoints.
- `.env` holds unrelated keys copied from another project (OpenAI, Tavily, database) — VeriCite
  uses only `SEMANTIC_SCHOLAR_API_KEY`; remove the others.
- Team task: real-report set (D-028) committed before Phase 11.
