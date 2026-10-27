# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **4 — Compute gate and rationale selector** |
| Phase status | **APPROVED** (D-029) |
| Scope | Standalone two-stage verifier + Phase 6 `verify-report` (D-004, D-017, D-018) |
| Compute mode | **A — laptop only** (D-025); gate passed with gradient checkpointing (D-026) |
| Python | 3.11.9 `.venv`; torch 2.14.1+cu130, transformers 5.21.0, sentencepiece 0.2.2, scikit-learn 1.9.1 |
| Pretrained | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` @ `6f5cf0a`, read-only in `checkpoints/pretrained/` (D-021) |
| Held-out split | official SciFact dev, untouched until final evaluation (D-005) |
| Next allowed phase | **Phase 5 — label predictor + pipeline**; needs the P-10 answer first; prompt in `docs/NEXT_PHASE_PROMPT.md` |
| Git | branch `main`, no remote; Phase 4 committed after this update (hash in the next state update) |

## Phase plan
0 audit ✔ · 1 foundation ✔ · 2 data + examples ✔ · 3 evaluation + baselines + BM25 ✔ ·
4 gate + rationale selector ✔ · 5 label predictor + pipeline ·
6 demo: `predict` + `verify-report` (stretch: `--search`) · 7 final evaluation
(SciFact dev, HealthVer, real-report set D-028)

## Completed work
- Phases 0–3: see their reports.
- Phase 4: compute gate (pass with gradient checkpointing), rationale selector trained
  once (seed 42, 15 min), reload-verified checkpoint, threshold-sweep figure
  (`PHASE_04.md`).

## Test evidence
`python -m pytest` → 77 passed (TEST_LOG run 45). Reloaded checkpoint reproduces
validation scores exactly (run 43).

## Actual results — our validation split (not held-out; threshold and epoch chosen on it)
Rationale selector (best epoch 1, threshold 0.15): **P 0.578, R 0.663, F1 0.618**
vs TF-IDF baseline F1 0.360 on the same split. Epochs 2–3 scored lower (0.609, 0.594):
mild overfitting. Checkpoint: `checkpoints/finetuned/phase4_rationale_selector_seed42/`
(746 MB, outside Git). Figure: `reports/generated/figures/threshold_sweep.png`.
Label baselines (Phase 3): majority macro-F1 0.198, TF-IDF 0.504. NLI-transfer
baseline: not run yet (Phase 5, same protocol as the label predictor, D-021).

## Blockers / decisions needed
- **P-10** before Phase 5 training: the selector returns longer evidence (2–3 sentences
  for 63 % of abstracts) than gold evidence (1 sentence 93 % of the time) — how to
  handle it for the label predictor. Recommended: measure first.
- Optional, team's call: one more selector run (e.g. 2 epochs with the schedule
  completed); more epochs are not recommended (validation F1 fell after epoch 1).
- P-5 web page (not blocking). Manual check pending: README setup in PowerShell.
- Backup: no Git remote yet; the checkpoint exists only on this laptop.
- **Team task (D-028), can start now, parallel to Phases 5–6:** build the real-report
  evaluation set per `annotation/GUIDE.md` and commit it before Phase 7.
