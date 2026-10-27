# Next phase prompt — Phase 6: demo commands (`predict`, `verify-report`)

*Run only after the team approves Phase 5 and answers P-5 (command line only, or also a
minimal local web page). Not executed automatically.*

Read `CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md` (especially D-017, D-018, D-028),
`docs/ARCHITECTURE.md` and `docs/PHASE_REPORTS/PHASE_05.md`. Inspect `git status`.
Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 5 APPROVED and P-5 answered in the project state. Otherwise stop.
- Both checkpoints reload and reproduce their recorded validation predictions.
- No uncommitted user changes your work could overwrite.

GOAL
Make VeriCite usable on new text without retraining anything.

TASKS
1. `python -m vericite predict --claim "..." --abstract-file <path>`: split the abstract
   into sentences, run selector → label predictor, print verdict, ≤ 3 evidence sentences
   with scores, and the stated limitations. No selection ⇒ NEI with "no evidence found".
2. `python -m vericite verify-report <report.txt> --references <refs.csv>` per D-017:
   sentence split, `[n]` markers, abstracts by DOI (Semantic Scholar via `urllib`, local
   cache, offline `--abstracts` file), outcomes SUPPORTS / CONTRADICTS / NEI /
   CITATION_NOT_FOUND / WRONG_PAPER (D-028) / NO_ABSTRACT; uncited sentences listed.
   Only DOIs leave the laptop. Output table + JSON under `reports/generated/`.
3. Abstract sentence splitting for new text: simple, documented, tested; note it differs
   from SciFact's pre-split sentences.
4. Stretch (D-018) only after 1–3 work and are tested: opt-in `--search`.
5. If P-5 approved a web page: one minimal local page calling the same functions; no new
   framework without approval.
6. Tests: offline fixtures and a fake HTTP layer — no network in tests.
7. Do NOT run anything on `annotation/` (held out until Phase 7, D-028), the dev split or
   HealthVer. No retraining. Report no accuracy for generated reports.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_06.md` (commands, outputs from a documented manual demo,
limitations, 5 viva Q&A); update TEST_LOG, PROJECT_STATE (.md/.json →
COMPLETED_WAITING_FOR_APPROVAL), DECISIONS, ARCHITECTURE, README; write but do not run
NEXT_PHASE_PROMPT.md for Phase 7. Suggest a commit message; do not commit. Stop.
