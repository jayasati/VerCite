# Next phase prompt — Phase 1 (run only when the team says "start Phase 1")

You are the careful technical lead for VeriCite. Read `CLAUDE.md`,
`docs/PROJECT_STATE.md` and `docs/DECISIONS.md` first. Phase 0 is approved:
compute mode A (laptop only), standalone verifier with no assistant integration,
official SciFact dev = final held-out split, validation carved from official train,
Python 3.11.9 venv, Git on `main` with no remote.

**Phase 1 goal: project skeleton and data. Nothing else.**

1. Create `.venv` with `py -3.11 -m venv .venv`. Add `requirements.txt` listing only
   what Phase 1 needs (prefer the standard library; pytest for tests), with a one-line
   reason per dependency. Do **not** install torch/transformers yet.
2. Create the package `vericite/` and `tests/`. Paths come from one small config
   module that reads environment variables with repo-relative defaults
   (e.g. `VERICITE_DATA_DIR`, default `data/`). No machine-specific paths.
3. Write `scripts/download_data.py` to download SciFact into `data/raw/scifact/`.
   Record source URL, version and licence in `docs/DATA.md`. Find and document the
   official HealthVer source and licence, and download it only if both are clear;
   otherwise record it as a blocker.
4. Write loaders for SciFact claims and corpus returning plain dataclasses. From
   the actual files, verify whether official test claims have labels/evidence, and
   record the finding (D-005 depends on it).
5. Create the claim-level train → train/validation split with a fixed seed
   (record the seed and ratio in `docs/DECISIONS.md`), saved under
   `data/processed/`. Assert that no claim id appears in both. Do not read the
   held-out dev split beyond counting rows.
6. Write `scripts/data_stats.py` printing counts per split and per label; record its
   real output in `docs/TEST_LOG.md`.
7. Tests on tiny hand-made fixtures in `tests/fixtures/` (never the real dataset):
   loaders, split disjointness, split determinism. Run them; record actual output.
8. Do NOT build training examples, BM25, models or the demo — later phases.

Close the phase: update PROJECT_STATE.md/.json, TEST_LOG.md, DECISIONS.md,
`docs/ARCHITECTURE.md` (only for what now exists), write
`docs/PHASE_REPORTS/PHASE_01.md` (with 5 questions the team should be able to answer),
and write but do not run `docs/NEXT_PHASE_PROMPT.md` for Phase 2. Do not commit unless
the team asks. Then stop and wait for approval.
