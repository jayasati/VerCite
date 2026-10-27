# Next phase prompt — Phase 2: data (run only after the team approves Phase 1)

You are the careful technical lead for VeriCite. Before doing anything, read
`CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md` and
`docs/PHASE_REPORTS/PHASE_01.md`. Inspect `git status`. Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 1 must be marked approved in the project state (the team updates it or says
  so). Otherwise state the blocker and stop.
- No uncommitted user changes your work could overwrite.

GOAL: get SciFact (and, if clearly licensed, HealthVer) onto disk and into simple,
tested Python structures, with the train/validation split fixed. No models.

TASKS
1. `scripts/download_data.py` (or `python -m vericite download`): download SciFact
   into `<data_dir>/raw/scifact/` using `vericite.config`. Idempotent (skip if present),
   verify archive size/checksum if the source provides one. Record source URL,
   version and licence in `docs/DATA.md`.
2. Find the official HealthVer source and licence. Download only if both are clear;
   otherwise record it as a blocker in PROJECT_STATE. Do not guess its format.
3. `vericite/data/scifact.py`: loaders returning small dataclasses (Claim, Abstract
   with sentence list, gold evidence). Use the standard library; justify any new
   dependency in `requirements` files.
4. From the actual files, check whether the official **test** claims include
   labels/evidence. Record the finding. D-005 assumes they do not; if they do, stop
   and ask the team before changing the held-out split.
5. Claim-level split of official **train** into train/validation, fixed seed from
   settings, ratio proposed and recorded in DECISIONS.md. Save under
   `<data_dir>/processed/`. Assert no claim id is in both. Read the official **dev**
   (held-out) split only to count rows.
6. `python -m vericite stats` (or a script): counts per split and label, sentences per
   abstract; record its real output in TEST_LOG.md.
7. Tests on tiny hand-made fixtures only: loader parsing, split disjointness, split
   determinism for a fixed seed, held-out file not used by the split code.
8. Do NOT build training examples, BM25, baselines or models (Phase 3+).

CLOSEOUT: update PHASE_02.md (changed files, commands, actual outputs, plain-language
explanation, 5 viva Q&A), TEST_LOG.md, PROJECT_STATE.md/.json
(COMPLETED_WAITING_FOR_APPROVAL), ARCHITECTURE.md (only what now exists),
DECISIONS.md, and write but do not run NEXT_PHASE_PROMPT.md for Phase 3. Suggest a
commit message; do not commit or push. Stop.
