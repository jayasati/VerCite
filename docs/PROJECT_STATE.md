# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **5 — Label predictor and two-stage pipeline** |
| Phase status | **APPROVED** (D-034) |
| Scope | Standalone two-stage verifier + Phase 6 `verify-report` (D-004, D-017, D-018) |
| Compute mode | **A — laptop only** (D-025); both models trained on the RTX 3050 |
| Python | 3.11.9 `.venv`; torch 2.14.1+cu130, transformers 5.21.0, sentencepiece 0.2.2, scikit-learn 1.9.1 |
| Pretrained | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` @ `6f5cf0a`, read-only (D-021) |
| Held-out split | official SciFact dev, untouched until final evaluation (D-005) |
| Next allowed phase | **Phase 6 — demo: `predict` + `verify-report`** (needs P-5) |
| Git | branch `main`, no remote; Phase 5 `25efb2c` (complete; verified by a clean clone) |

## Phase plan
0 audit ✔ · 1 foundation ✔ · 2 data + examples ✔ · 3 evaluation + baselines + BM25 ✔ ·
4 gate + rationale selector ✔ · 5 label predictor + pipeline ✔ ·
6 demo: `predict` + `verify-report` (stretch: `--search`) · 7 final evaluation
(SciFact dev, HealthVer, real-report set D-028)

## Completed work
- Phases 0–4: see their reports.
- Phase 5: canonical label mapping, label predictor (one run, 4.75 min), two-mode
  evaluation vs NLI-transfer, full pipeline with official metrics (`PHASE_05.md`).

## Test evidence
`python -m pytest` → 100 passed (TEST_LOG run 64). Both checkpoints reload and reproduce
their validation predictions exactly (runs 46, 55).

## Actual results — our validation split (not held-out; epochs/threshold chosen on it)
- Rationale selector: F1 0.618 (TF-IDF 0.360).
- Label predictor, **gold evidence**, macro-F1: majority 0.198 · TF-IDF 0.504 ·
  NLI-transfer 0.641 · **fine-tuned 0.866**.
- Label predictor, **selected evidence**, macro-F1: NLI-transfer 0.696 · **fine-tuned 0.799**.
- Full pipeline, abstract-rationalized F1: TF-IDF 0.314 · NLI-transfer 0.612 ·
  **fine-tuned 0.732**.
- P-12 hard-NEI run: pipeline 0.707 (kept current 0.732); over-cautious (D-036).
- Weaknesses measured: 12 missed selections; "hard NEI" 13 of 16; over-confident
  probabilities; validation memory peak 3,662 MiB (limit 3,686).

## Blockers / decisions needed
- P-12 done (D-035/D-036): hard-NEI run scored 0.707 < 0.732 → current label predictor kept.
- **P-5** web page or command line only — decide before Phase 6.
- Optional: one more selector run. Team tasks: real-report set (D-028), PowerShell
  check, Git remote / checkpoint backup (two 746 MB checkpoints exist only on this laptop).
