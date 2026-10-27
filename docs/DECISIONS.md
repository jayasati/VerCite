# VeriCite — Decisions

Each entry: date, context, chosen option, reason, consequences. Never silently reverse
an entry; add a new one that supersedes it.

## D-001 — Project memory lives in `VerCite/` (2026-10-27)
- **Context:** The working folder `VerCite/` was empty. The research assistant appears
  to be a separate repository.
- **Chosen:** Keep VeriCite's project-memory documents in `VerCite/`. Make no changes
  to any other repository during Phase 0.
- **Reason:** This is the folder the team pointed at. Writing into another repository
  without confirmation could damage working code.
- **Consequences:** Whether the ML code also lives here or inside the assistant repo is
  still open (Q2 in PROJECT_STATE.md).

## D-002 — Add `.gitignore` before any code (2026-10-27)
- **Context:** Datasets, weights and secrets must never be committed.
- **Chosen:** Create a `.gitignore` now covering data, checkpoints, envs, secrets.
- **Reason:** Cheap, and it prevents mistakes from the first `git add`.
- **Consequences:** None to code. `git init` has **not** been run; the team decides.

## D-003 — Compute mode A: laptop only (2026-10-27, team approved)
- **Context:** PHASE_00 §7. The laptop has an RTX 3050 Laptop GPU (4 GB).
- **Chosen:** Option A. No Kaggle/Colab/cloud GPU.
- **Reason:** Small datasets, one reproducible environment, measured gate.
- **Consequences:** Phase 2 runs a go/no-go smoke test (peak VRAM < 3.6 GB, projected
  ≤ 3 h per model). If it fails, use DeBERTa-v3-small and report it as a deviation.
  One seed per model; no hyper-parameter sweeps. Option B would need a new decision.

## D-004 — Standalone verifier; no research-assistant integration (2026-10-27, team)
- **Context:** The plan included API/UI integration with an existing assistant. The
  team said: "dont consider autoresearch ai, we are not making any assistant, we are
  only focusing on verifier".
- **Chosen:** VeriCite is a standalone verifier in `VerCite/`. No code from, and no
  changes to, `../autoresearch-ai` or `../CiteTrace`. The integration phase is removed.
- **Reason:** Team decision; it also removes the domain-mismatch and
  sentence-to-abstract-mapping risks from PHASE_00 §3.
- **Consequences:** Supersedes brief scope item 6 and the "preserve the existing
  assistant" invariant. Input to VeriCite is always (claim sentence, abstract text)
  supplied by the user or a dataset. How it is demonstrated (CLI only, or a minimal
  local API/page) is open — P-5.

## D-005 — Held-out split = official SciFact dev (2026-10-27, team approved)
- **Context:** Official SciFact test labels are believed to be unpublished.
- **Chosen:** Official **dev** split is the final held-out set, untouched until the
  final evaluation phase. Validation = claim-level split carved from official
  **train** with a fixed seed.
- **Consequences:** Phase 1 must verify from the downloaded files that the test split
  lacks labels and record it. If it does have labels, raise it with the team before
  changing anything.

## D-006 — Python 3.11 venv for VeriCite (2026-10-27, team delegated the choice)
- **Chosen:** Python 3.11.9 via the standard `py -3.11` launcher, stdlib `venv`, at
  `VerCite/.venv` (git-ignored).
- **Reason:** Installed and proven with torch + transformers on this laptop (the
  sibling project's venv); needs no extra tool (the only `uv` found is bundled inside
  Langflow, so not relied on). Default Python 3.14 is too new for reliable torch wheels.
- **Consequences:** CUDA-enabled torch is installed in Phase 2, not Phase 1.

## D-007 — Git initialised, no remote (2026-10-27, team approved)
- **Chosen:** `git init -b main` in `VerCite/`. No remote configured (none given).
- **Consequences:** Commits are made only when the team asks.

## D-008 — No fixed calendar deadline; phase gates stay (2026-10-27, team)
- **Context:** Team: "we are using claude code so it will be much faster".
- **Chosen:** No fixed week plan. Phases still run one at a time with approval.
- **Reason / caveat:** Claude Code speeds up writing code. It does not shorten GPU
  training time, dataset surprises, or the time the team needs to understand the
  code for the viva. Those set the real pace.

## D-009 — Phase 1 is foundation only; data moves to Phase 2 (2026-10-27, team)
- **Context:** The Phase 1 prompt the team ran says "Do not download full datasets".
  The plan in PHASE_00 §11 had data download in Phase 1.
- **Chosen:** Follow the team's prompt. Revised plan:
  1 foundation · 2 data (download, loaders, train/val split, stats) ·
  3 example builders, BM25, baselines, **compute gate** · 4 rationale selector ·
  5 label predictor + pipeline · 6 `predict` CLI demo · 7 final evaluation.
- **Consequences:** The compute gate in D-003 now happens in Phase 3, not Phase 2.
  Verifying that SciFact test labels are absent (D-005) happens in Phase 2.

## D-010 — Minimal foundation choices (2026-10-27, Phase 1)
- **Chosen:** No installable package; run from the repo root with `python -m vericite`.
  `pyproject.toml` holds only pytest settings. Settings come from env vars, then a
  `.env` file (read by ~15 lines of stdlib code), then defaults. One dev dependency:
  `pytest`. A `.gitattributes` keeps LF line endings.
- **Reason:** Smallest thing that works. `python-dotenv` was not needed for a
  KEY=VALUE reader; packaging/`pip install -e .` adds steps a new member can get wrong.
- **Consequences:** Commands must be run from the repository root (documented in
  README). Revisit only if a later phase needs installation.

## D-011 — Phase 2 includes example building (2026-10-27, team prompt)
- **Context:** D-009 put example builders in Phase 3. The team's Phase 2 prompt asks for
  them now.
- **Chosen:** Follow the prompt. Phase 2 = download, loaders, split, both example
  builders. Phase 3 = BM25, baselines, compute gate. Supersedes that part of D-009.

## D-012 — Validation split design (2026-10-27, Phase 2)
- **Chosen:** Split official SciFact train only. Group claims connected through shared
  cited docs (union-find), shuffle groups with `random.Random(seed)`, fill validation
  to `round(0.2 × claims)`. Seed 42 (`VERICITE_SEED`). Validation NEI sampling uses
  seed + 1 so the two sides use independent random streams.
- **Reason:** 809 train claims form 490 groups (largest has 8 claims); a plain
  claim-level split would put the same abstract on both sides.
- **Result (observed):** 646 train / 163 validation claims; 0 shared claims, 0 shared docs.

## D-013 — Example design and HealthVer use (2026-10-27, Phase 2)
- **Chosen:** (a) Rationale examples: every sentence of every cited abstract, label 1
  if in any gold evidence set. (b) Label examples: one per gold evidence set for
  SUPPORTS/CONTRADICTS (sets are minimal and almost all ≤ 3 sentences, matching the
  ≤ 3-sentence selector cap; one set has 4 and is kept as gold); one per NEI
  (claim, doc) with 1–3 sampled sentences, never empty. (c) HealthVer: evaluation of
  the label predictor only, never training. It has no sentence rationales.
- **Consequences:** Which HealthVer split is the cross-domain test set is decided in
  the evaluation phase (proposed: `healthver_test.csv`).

## D-014 — SciFact `cross_validation/` folds are never used (2026-10-27, Phase 2)
- **Context:** Every fold contains all 300 official dev claims (observed).
- **Chosen:** Never read them. Documented in DATA.md and DATA_MANIFEST.md.

## D-015 — NEI evidence length follows gold evidence lengths (2026-10-27, team: "go with option b")
- **Context (was P-6):** With uniform 1/2/3-sentence NEI sampling, train NEI sizes were
  92/95/95 while SUPPORTS/CONTRADICTS evidence was 1 sentence in 717 of 767 cases, so
  "longer evidence ⇒ NEI" was a learnable shortcut.
- **Chosen:** Option (b). For each NEI example draw the number of sentences k ∈ {1,2,3}
  with odds equal to the gold evidence-set sizes of **our train split** (sets longer
  than 3 count as 3), limited to the abstract's length; then sample k distinct
  sentences. Same odds for train and validation, so validation never shapes training
  data. Still 1–3 sentences, still never empty, still seeded.
- **Refines** the approved NEI rule; does not replace it.
- **Observed:** train weights {1: 717, 2: 45, 3: 5}; train NEI sizes 266/14/2;
  validation NEI sizes 67/6/0. Rationale files and split.json unchanged.
- **Consequence:** After Phase 4, compare against the trained selector's real output
  lengths; switching to those would need a new decision.

## D-016 — Phase 2 approved (2026-10-27, team)

## Pending decisions (need team approval; not decided)
- P-5 Demonstration interface: CLI only (recommended default), or a minimal local
  API/page. Decide before the demo phase.
