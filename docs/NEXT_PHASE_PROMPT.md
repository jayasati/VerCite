# Next phase prompt — Phase 13: final held-out evaluation (once, frozen)

*Run only after the team approves Phase 12 (the app). Renumbered by D-062. Not executed automatically.*

Read `CLAUDE.md`, `docs/PROJECT_STATE.md` / `.json`, `docs/DECISIONS.md` (D-005, D-013, D-028,
D-037, D-038, D-046, D-050, D-059, D-061, D-062), `docs/EVALUATION.md`, `docs/ARCHITECTURE.md`,
`docs/PHASE_REPORTS/PHASE_06.md` (validation results and evaluation settings), `PHASE_11.md`, `PHASE_12.md`
and `annotation/GUIDE.md`. Inspect `git status`. Do not rely on chat history.

PRE-FLIGHT GATE (stop on any failure)
- `python -B -m pytest` passes (304 passed, 1 skipped at the end of Phase 12).
- Phase 12 APPROVED in the project state.
- Working tree clean, or only Claude Code's own state notes; commit hash recorded.
- Both checkpoints present and their SHA-256 equal the Phase 6 fingerprints
  (`c6472ba0…cbb3`, `174a806c…176f`); threshold 0.15 in `vericite_selector.json`.
- Nothing has been tuned since Phase 6; no setting will change during this phase.
- Real-report set (D-028): labels committed in `annotation/labels/` by the team **before** this
  phase, adjudicated, with the commit hash. At the end of Phase 12 the folder was **empty**. If it is
  still empty, run parts A and B only and record part C as BLOCKED (team task), unless the team decides
  otherwise in writing.

GOAL
Measure the frozen system once on data never used for development, and report the numbers exactly.

TASKS
A. SciFact official dev (300 claims, D-005): the same two settings as Phase 6 — oracle abstracts and
   BM25 top-3 — with the official metrics (`vericite/evaluation/`, EVALUATION.md). Reuse the Phase 6
   evaluation functions (`pipeline_experiment.py`) with the split swapped; do not copy them. Report next
   to the Phase 6 validation numbers and the Phase 3 baselines run on the same dev data (baselines
   trained on train only, as before).
B. HealthVer test (D-037): given-evidence macro-F1 (fine-tuned, NLI transfer, TF-IDF, majority) and the
   pipeline setting, exactly as Phase 6 did on HealthVer dev.
C. Real-report set (D-028), only if gate passes: run `check_mapping` (D-059) on the committed reports
   (the same engine the app uses) with all settings frozen; compare with the adjudicated labels: confusion table over SUPPORTS /
   CONTRADICTS / NEI / CITATION_NOT_FOUND / WRONG_PAPER(=NEEDS_REVIEW title_mismatch) / NO_ABSTRACT
   (=ABSTRACT_UNAVAILABLE); inter-labeller agreement (raw %, Cohen's kappa) from the label files; lookup
   outcomes. Record the date and that the lookups used the live API (results may differ later).
D. One command, e.g. `python -m vericite evaluate-final`, writing to
   `reports/generated/experiments/phase13_final_evaluation/` (metrics.json, predictions.jsonl, config with
   fingerprints, data hashes and git commit). Run it **once**. If it crashes before writing metrics,
   fix only the crash (not settings), document it, and rerun; if any metric was seen, record that.
E0. Calibration (D-069): with the frozen `configs/calibration.json` (T = 2.63) report ECE, NLL and Brier, raw
   vs calibrated, on SciFact dev (oracle, pairs with selected evidence) and HealthVer test; do not refit T.
   This is the unbiased test of a pool chosen after seeing development results — report it whatever it shows.
E. Bootstrap 95 % confidence intervals (claim-level resampling, fixed seed, 1000 resamples) for the main
   SciFact and HealthVer metrics; state that intervals on the small real-report set are wide.
F. Tests: the final command on tiny synthetic fixtures (no held-out data in tests); a test that the
   held-out loaders are only called from the final-evaluation code.
G. Do NOT: retrain, change the threshold, pick among checkpoints, tune on any result, rerun to improve
   numbers, or change the app beyond fixing a crash.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_13.md`: exact numbers with intervals, comparison table (baselines / validation /
held-out), honest discussion of the validation→held-out drop, error examples (a few, quoted with IDs),
limitations, manual steps, 5 viva Q&A. Update TEST_LOG, EVALUATION.md, PROJECT_STATE (.md/.json →
COMPLETED_WAITING_FOR_APPROVAL, add `phase13_final` results), DECISIONS, README (results section with the
"abstracts only, not calibrated" caveats). Write but do not run NEXT_PHASE_PROMPT.md for Phase 14 (hardening,
documentation, release). Suggest a commit message; do not commit. Stop.
