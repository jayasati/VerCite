# Next phase prompt — Phase 7: demo commands (`predict`, `verify-report`)

*Run only after the team approves Phase 6 and answers P-5 (command line only, or also a
minimal local web page). Not executed automatically.*

Read `CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md` (especially D-017, D-018, D-028, D-037,
D-038), `docs/ARCHITECTURE.md` and `docs/PHASE_REPORTS/PHASE_06.md`. Inspect `git status`.
Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 6 APPROVED and P-5 answered in the project state. Otherwise stop.
- `VeriCitePipeline.load` works on both checkpoints and reproduces the Phase 6 worked
  example (claim 242, doc 2212067 → CONTRADICTS, sentences 3 and 5).
- No uncommitted user changes your work could overwrite.

GOAL
Make VeriCite usable on new text through `VeriCitePipeline`, without retraining anything.

TASKS
1. `python -m vericite predict --claim "..." --abstract-file <path>`: split with
   `vericite/text.py`, call `VeriCitePipeline.verify`, print the verdict, ≤ 3 evidence
   sentences with scores, the `no_evidence_selected` reason when relevant, and the stated
   limitations.
2. `python -m vericite verify-report <report.txt> --references <refs.csv>` per D-017/D-028:
   report sentences and `[n]` markers; abstracts by DOI (Semantic Scholar over `urllib`,
   local cache, offline `--abstracts` file); outcomes SUPPORTS / CONTRADICTS / NEI /
   CITATION_NOT_FOUND / WRONG_PAPER / NO_ABSTRACT; uncited sentences listed. Only DOIs
   leave the laptop. Table + JSON under `reports/generated/`.
3. Stretch (D-018) only after 1–2 work and are tested: opt-in `--search`.
4. If P-5 approved a web page: one minimal local page calling the same functions.
5. Tests with offline fixtures and a fake HTTP layer — no network in tests.
6. Do NOT run anything on `annotation/` (D-028), the official SciFact dev split or
   HealthVer test (D-037). No retraining. Report no accuracy for generated reports.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_07.md` (commands, a documented manual demo with its real
output, limitations, 5 viva Q&A); update TEST_LOG, PROJECT_STATE (.md/.json →
COMPLETED_WAITING_FOR_APPROVAL), DECISIONS, ARCHITECTURE, README; write but do not run
NEXT_PHASE_PROMPT.md for Phase 8. Suggest a commit message; do not commit. Stop.
