# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **2 — Data loading, split and example building** |
| Phase status | **APPROVED** (D-016), with NEI-length refinement D-015 |
| Scope | Standalone two-stage verifier; no assistant integration (D-004) |
| Compute mode | **A — laptop only**, RTX 3050 4 GB, gate in Phase 3 (D-003, D-009) |
| Python | 3.11.9 venv at `.venv/`; no ML packages installed yet |
| Held-out split | official SciFact dev, integrity-checked only, untouched until final evaluation (D-005) |
| Next allowed phase | **Phase 3 — BM25, baselines, compute gate**; prompt in `docs/NEXT_PHASE_PROMPT.md`; start when the team says so |
| Git | branch `main`, no remote; Phase 0 `4e18efe`, Phase 1 `4ef1eb8`, Phase 2 `b543c0b` |

## Phase plan (D-009, D-011)
0 audit ✔ · 1 foundation ✔ · 2 data + examples ✔ · 3 BM25 + baselines + compute gate ·
4 rationale selector · 5 label predictor + pipeline · 6 demo: `predict` +
`verify-report` for generated reports (D-017), stretch: `--search` (D-018) ·
7 final evaluation

## Completed work
- Phase 0: audit, project memory, git (`PHASE_00.md`).
- Phase 1: package skeleton, settings, health check, tests (`PHASE_01.md`).
- Phase 2: checksum-pinned download, validated loaders, grouped split, example
  builders, NEI length matched to gold (D-015), data docs (`PHASE_02.md`, `DATA.md`,
  `DATA_MANIFEST.md`).

## Test evidence
`python -m pytest` → 44 passed (TEST_LOG run 26a). `prepare` output byte-identical
across runs and hash seeds (run 26b).

## Actual results (data facts only; no model results exist)
SciFact: 5,183 abstracts; 809 train / 300 dev / 300 test (unlabelled) claims.
Our split: 646 train / 163 validation claims, 0 shared claims or docs.
HealthVer: 10,590 / 1,917 / 1,823 pairs.

## Blockers / decisions needed
None. Open, not blocking: P-5 demo interface. Manual check pending: README setup in
PowerShell.
