# Phase 1 — Development foundation

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
- Phase 0 status in `PROJECT_STATE.json`: `approved`; blockers: none. ✔
- Uncommitted changes before starting: `docs/PROJECT_STATE.md/.json` (the commit-hash
  record written after commit `4e18efe`, not user work). Nothing to overwrite. ✔

## How the phase prompt was adapted
The prompt is written for a repository with an existing application. Under D-004
there is none: VeriCite is standalone and the repo held only docs. So:

| Prompt item | What was done |
|---|---|
| Follow existing stack/style | No code existed; used the stack already decided (Python 3.11, D-006) |
| Preserve the existing assistant / "existing app still starts" | **Not applicable** — no app exists (D-004). Nothing outside `VerCite/` was touched. |
| Existing tests still pass | **Not applicable** — no tests existed. New tests added and passing. |
| Health check if backend lacks one | No backend; equivalent is `python -m vericite info` |
| No dataset download | Followed. This moved data work from Phase 1 to Phase 2 (D-009). |

## What was built
- `vericite/` package: `config.py`, `labels.py`, `__main__.py` (health check), `__init__.py`.
- Settings from environment variables → `.env` → defaults; `.env.example` with no secrets.
- `tests/`: 10 tests + a synthetic 3-example fixture (one per label).
- `README.md` with setup, run, test commands and folder table.
- `.venv/` created locally with Python 3.11.9 (git-ignored); pytest 8.4.2 installed.

No verification logic, datasets, models or UI were added.

## Folder structure in plain language
- **`vericite/`** — all project code lives here. Right now it only knows where
  folders are (`config.py`), the three label names (`labels.py`), and how to print a
  health check (`__main__.py`).
- **`tests/`** — code that checks the code. `tests/fixtures/` holds a tiny made-up
  example file so tests never depend on a real dataset.
- **`docs/`** — the project's memory: what we are building, what we decided and why,
  where we are, and what each phase did.
- **`data/`, `checkpoints/`, `reports/generated/`** — will hold downloaded data,
  trained models and generated results. They do not exist yet and are never committed.
- **Root files** — `README.md` (how to set up), `requirements-dev.txt` (tools to
  install), `pyproject.toml` (pytest settings), `.env.example` (settings template),
  `.gitignore` / `.gitattributes` (what Git stores, and with which line endings).

## Changed files
New: `README.md`, `.env.example`, `.gitattributes`, `pyproject.toml`,
`requirements-dev.txt`, `vericite/__init__.py`, `vericite/__main__.py`,
`vericite/config.py`, `vericite/labels.py`, `tests/test_cli.py`,
`tests/test_config.py`, `tests/test_sample_fixture.py`, `tests/fixtures/README.md`,
`tests/fixtures/sample_claims.jsonl`, `docs/PHASE_REPORTS/PHASE_01.md`.
Modified: `CLAUDE.md` (commands section), `docs/ARCHITECTURE.md` (current state),
`docs/DECISIONS.md` (D-009, D-010), `docs/PROJECT_BRIEF.md` (stale pointer fixed),
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/TEST_LOG.md`,
`docs/NEXT_PHASE_PROMPT.md`.
Not committed (local only, git-ignored): `.venv/`, `.pytest_cache/`, `__pycache__/`.

## Acceptance checks
| Check | Result |
|---|---|
| Existing application still starts | N/A — no existing application (D-004) |
| Existing tests pass / pre-existing failures recorded | N/A — no pre-existing tests |
| New module imports/starts without large models | ✔ `test_import_does_not_load_heavy_ml_libraries`; `info` prints `heavy ML modules loaded: none` |
| No unrelated feature changed | ✔ only new files + docs; no sibling repo touched |
| New member can follow setup | ✔ README steps were the commands actually run here (Git Bash). PowerShell activation is documented but **not executed** in this session — a team member should confirm it (manual check below). |

**Manual verification for a team member:** on your own laptop, follow README
"Setup" in PowerShell, then run `python -m vericite info` and `python -m pytest`.
Expected: the info lines described in README, and `10 passed`.

## Known limitation found
`python -m vericite` only works from the repository root (the package is not
installed). Running it from `docs/` gave `No module named vericite`. Documented in
README; accepted under D-010.

## Five viva questions with answers
1. **Why do settings come from environment variables instead of being written in
   the code?** So each laptop can keep data in a different place without editing
   code, and so no machine-specific path or secret ever gets committed.
2. **If both `.env` and a real environment variable set `VERICITE_SEED`, which
   wins, and why?** The real environment variable. It lets someone override a value
   for one run without editing a file.
3. **Why does a test check that importing `vericite` does not load `torch`?**
   Loading a deep-learning library takes seconds and lots of memory. Keeping the
   import light means tests and simple commands stay fast, and the model is loaded
   only when a prediction is actually requested.
4. **Why is the fixture synthetic rather than a few real SciFact examples?** Tests
   should be tiny, fixed and independent of the dataset download, and a made-up
   example cannot accidentally leak held-out data or be mistaken for a result.
5. **The NEI fixture example has no evidence sentences. Doesn't that break the
   "NEI never has empty evidence" rule?** No. That rule is for *training inputs* to
   the label predictor (we sample 1–3 sentences so the model can't learn "empty means
   NEI"). Gold labels for NEI genuinely have no evidence.

## Suggested commit message (not committed)
```
Add Phase 1 development foundation

Standalone vericite package with env-based settings, a `python -m vericite
info` health check, 10 pytest tests on a synthetic fixture, README setup
instructions and Phase 1 docs (D-009, D-010).
```
