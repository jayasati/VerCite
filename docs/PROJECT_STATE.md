# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **6 — Two-model pipeline and its validation** |
| Phase status | **APPROVED** (D-039, after `docs/PHASE_06_APPROVAL_REVIEW.md`) |
| Scope | Standalone two-stage verifier + Phase 7 `verify-report` (D-004, D-017, D-018) |
| Compute mode | **A — laptop only** (D-025) |
| Python | 3.11.9 `.venv`; torch 2.14.1+cu130, transformers 5.21.0, sentencepiece 0.2.2, scikit-learn 1.9.1 |
| Models in use | selector `checkpoints/finetuned/phase4_rationale_selector_seed42` (threshold 0.15); label predictor `checkpoints/finetuned/phase5_label_predictor_seed42` |
| Locked until Phase 8 | official SciFact dev (D-005) **and** HealthVer test (D-037) |
| Next allowed phase | **Phase 7** — start when the team says so (the team's latest Phase 7 prompt redefines it as standalone-product scope + plan for Phases 8–13) |
| Git | branch `main`, no remote; Phase 6 committed as `ddc09b8` (still awaiting approval) |

## Phase plan (D-037)
0 audit ✔ · 1 foundation ✔ · 2 data ✔ · 3 evaluation + baselines + BM25 ✔ · 4 selector ✔ ·
5 label predictor ✔ (+ P-12 run, not adopted) · 6 pipeline + validation ✔ · 7 demo: `predict` + `verify-report` (stretch `--search`) · 8 final evaluation
(SciFact dev, HealthVer test, real-report set D-028)

## Completed work
- Phases 0–5: see their reports.
- Phase 6: `VeriCitePipeline`, sentence splitter, `evaluate-pipeline` with four labelled
  settings; byte-identical re-run; real worked example (`PHASE_06.md`).

## Test evidence
`python -m pytest` → 118 passed (TEST_LOG run 73). Evaluation reproducible (run 71).

## Actual results (validation / HealthVer DEV — not held-out)
- A SciFact validation, oracle: abstract-rationalized F1 **0.732** (= Phase 5).
- B SciFact validation, BM25 top-3: **0.486** (P 0.402, R 0.614); hit_one@3 0.914.
- C1 HealthVer dev, given evidence, macro-F1: fine-tuned **0.574** · NLI-transfer 0.480 ·
  TF-IDF 0.355 · majority 0.145.
- C2 HealthVer dev, full pipeline: macro-F1 **0.456**; selector kept nothing for 1,588 of
  1,917 snippets (cross-domain bottleneck).

## Blockers / decisions needed
- From the Phase 6 review: **D1** corrupted-checkpoint error not wrapped (fix + test early
  in the next code phase); **R1** back up the two checkpoints.
- **P-5** before Phase 7: command line only, or also a minimal local web page.
- Team tasks: real-report set (D-028) committed before Phase 8; PowerShell setup check;
  backup of the two model checkpoints (only on this laptop); optional Git remote.
