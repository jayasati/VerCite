# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **3 — Evaluation code, baselines and BM25** |
| Phase status | **APPROVED** (D-023) |
| Scope | Standalone two-stage verifier + Phase 6 `verify-report` (D-004, D-017, D-018) |
| Compute mode | **A — laptop only**, RTX 3050 4 GB; compute gate now at the start of Phase 4 (D-019) |
| Python | 3.11.9 venv at `.venv/`; scikit-learn 1.9.1; no PyTorch yet |
| Held-out split | official SciFact dev, integrity-checked only, untouched until final evaluation (D-005) |
| Next allowed phase | **Phase 4 — compute gate, then rationale selector**; prompt in `docs/NEXT_PHASE_PROMPT.md`; start when the team says so |
| Git | branch `main`, no remote; Phase 3 committed after this update (hash in the next state update) |

## Phase plan
0 audit ✔ · 1 foundation ✔ · 2 data + examples ✔ · 3 evaluation + baselines + BM25 ✔ · 4 compute gate + rationale selector · 5 label predictor +
pipeline · 6 demo: `predict` + `verify-report` (stretch: `--search`) · 7 final evaluation

## Completed work
- Phases 0–2: see their reports.
- Phase 3: official SciFact metrics ported and matched against the official scripts on
  toy data (30/30); BM25; majority and TF-IDF baselines; experiment folder
  (`PHASE_03.md`, `EVALUATION.md`).

## Test evidence
`python -m pytest` → 66 passed (TEST_LOG run 31). Reference comparison: run 27b.

## Actual results — baselines on our validation split (not held-out)
Label (gold evidence) macro-F1: majority 0.198, TF-IDF + LR 0.504.
Rationale selection F1 (TF-IDF + LR, threshold tuned on the same split): 0.360.
Pipeline on cited abstracts, abstract_rationalized F1: 0.314.
BM25 hit_one@3: 0.914 official / 0.864 on claims with evidence.
NLI-transfer baseline: not run yet; checkpoint chosen (D-021), runs in Phase 4 after the gate.

## Blockers / decisions needed
- P-7 resolved by **D-021**: `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` @ `6f5cf0a`
  (MIT; trained on MNLI/FEVER/ANLI, no SciFact; ANLI is non-commercial) is the
  NLI-transfer baseline and the starting weights for both models, with one shared
  evaluation protocol.
- P-8 resolved by **D-022**: if the Phase 4 GPU trial fails, stop and escalate (no
  automatic model switch); plus method rules for heads, max length, precision, reporting.
- P-5 web page (not blocking). Manual check pending: README setup in PowerShell.
