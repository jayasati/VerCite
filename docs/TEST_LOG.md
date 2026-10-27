# VeriCite — Test Log

Only commands that were actually run, with their actual results.

## 2026-10-27 — Phase 0 (audit)

**Environment:** Windows 11 Home 10.0.26300, Ryzen 5 5600H, 15.3 GB RAM,
RTX 3050 Laptop 4 GB (driver 592.82). Shells: Git Bash and PowerShell 5.1.

| # | Command (summarised) | Where | Result |
|---|---|---|---|
| 1 | `ls -la`, `find . -type f` | `VerCite/` | 0 files — folder empty |
| 2 | `Get-CimInstance Win32_ComputerSystem / OperatingSystem / Processor / VideoController`, `Get-PSDrive` | — | hardware table in PHASE_00 §5 |
| 3 | `nvidia-smi` | — | RTX 3050 Laptop GPU, 4096 MiB, driver 592.82, CUDA 13.1, 0 MiB used |
| 4 | `python --version`, `py -0p`, `node --version`, `npm --version`, `git --version` | — | Python 3.14.4 default (3.13, 3.12.13, 3.11 also present); Node v22.22.2; npm 10.9.7; git 2.53.0.windows.2 |
| 5 | `backend/.venv/Scripts/python.exe -c "import torch ..."` | `../autoresearch-ai` | Python 3.11.9; torch 2.14.1+cpu; CUDA build None; cuda_available False |
| 6 | `... -c "import transformers"` | `../autoresearch-ai` | transformers 5.19.0 |
| 7 | `... -c "import rank_bm25"` | `../autoresearch-ai` | ModuleNotFoundError |
| 8 | `python -m pytest tests/unit -q -p no:cacheprovider` (run 1) | `../autoresearch-ai/backend` | **1 failed**: `tests/unit/test_reevaluation.py::TestReevaluationObligations::test_d_partial_failure_is_visible_and_resumable_with_reuse` — `chromadb.errors.InternalError: ... Error creating hnsw segment reader: Nothing found on disk`. Pass count of this run not captured. |
| 9 | same, with `-W ignore` (run 2) | `../autoresearch-ai/backend` | exit code 0; 911 passed, 0 failed, 0 errors, 0 skipped (counted from progress output) |
| 10 | `git status --short` | `../autoresearch-ai` | only pre-existing `?? docs/PRESENTATION.md` — audit changed nothing |

**Interpretation:** the existing unit suite is mostly green; one test appears flaky
(ChromaDB on-disk state). Not investigated; not in VeriCite scope. Integration tests
were not run (they may need PostgreSQL).

No VeriCite tests exist yet (no code).

### Phase 0 close-out (after team approval)
| # | Command | Result |
|---|---|---|
| 11 | `py -3.11 --version` | Python 3.11.9 |
| 12 | `git init -b main` in `VerCite/` | "Initialized empty Git repository"; untracked: `.gitignore`, `CLAUDE.md`, `docs/` |
