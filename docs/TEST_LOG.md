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

## 2026-10-27 — Phase 1 (foundation)

**Environment:** same laptop; Git Bash; `VerCite/.venv` with Python 3.11.9, pip 24.0.

| # | Command (from repo root) | Result |
|---|---|---|
| 13 | `py -3.11 -m venv .venv` | created; `.venv/Scripts/python.exe --version` → Python 3.11.9 |
| 14 | `.venv/Scripts/python.exe -m pip install -q -r requirements-dev.txt` | installed; `pytest --version` → pytest 8.4.2 (pip printed an upgrade notice only) |
| 15 | `.venv/Scripts/python.exe -m pytest` | `collected 10 items` … `10 passed in 0.22s`, exit 0 |
| 16 | `.venv/Scripts/python.exe -m vericite info` | exit 0; printed `VeriCite 0.1.0 (Python 3.11.9)`, data/checkpoint/reports dirs under the repo root `[not created yet]`, `seed 42`, `heavy ML modules loaded: none` |
| 17 | `VERICITE_SEED=5 .venv/Scripts/python.exe -m vericite info` | printed `seed 5` (env override works) |
| 18 | `.venv/Scripts/python.exe -m vericite` (no command) | usage error, exit 2 (expected) |
| 19 | `cd docs && ../.venv/Scripts/python.exe -m vericite info` | `No module named vericite` — must run from repo root (documented) |
| 20 | `git status --short --untracked-files=all` | only new source/doc files listed; `.venv/`, `.pytest_cache/`, `__pycache__/` correctly ignored |

Pytest output (run 15, verbatim):
```
platform win32 -- Python 3.11.9, pytest-8.4.2, pluggy-1.7.0
rootdir: C:\Users\jayra\Desktop\VerCite
configfile: pyproject.toml
testpaths: tests
collected 10 items

tests\test_cli.py ..                                                     [ 20%]
tests\test_config.py .....                                               [ 70%]
tests\test_sample_fixture.py ...                                         [100%]

============================= 10 passed in 0.22s ==============================
```
Not run: README setup steps in PowerShell (only Git Bash was used).

## 2026-10-27 — Phase 2 (data)

**Environment:** same laptop; Git Bash; `.venv` Python 3.11.9, pytest 8.4.2. No new
dependencies (standard library only).

| # | Command | Result |
|---|---|---|
| 21 | `python -m vericite download` (first run) | exit 0; 4 files downloaded; SHA-256 values in DATA_MANIFEST.md; `checksum_verified_against_expected: false` (nothing pinned yet) |
| 21b | `python -m vericite download` (after pinning SHA-256s) | "already present" ×4; all 4 `checksum_verified_against_expected: true` |
| — | schema inspection scripts (`python -I -`) | fields/counts as in DATA.md; test split keys `('claim','id')` only; every CV fold contains 300/300 dev ids |
| 22 | `python -m vericite prepare` | exit 0; counts as in PHASE_02.md; `empty_evidence_label_examples` 0 / 0 |
| — | `python -m pytest` | 40 passed in 0.36s |
| — | mutation: `randint(1,` → `randint(0,` then `pytest tests/test_examples.py` | 6 failed, 4 passed (tests catch empty NEI evidence); file restored |
| 23 | `prepare` again, `sha256sum -c` against run 22 | **FAILED** for `train_label.jsonl`, `validation_label.jsonl` (rationale files and split OK). Dev isolation check: 809 claim ids in processed files, 0 overlap with dev ids |
| — | diagnosis: `PYTHONHASHSEED` 0/1/12345/random, plus re-applying the mutation | all gave hashes `03e05baf…`/`7958b81e…`, identical to the mutated sampler's output ⇒ a stale mutated `.pyc` was being used (same-second edit, same file size) |
| 24 | delete `__pycache__`; `prepare` with `PYTHONHASHSEED` 0 and 777 | both `4c788030…`/`d92f7391…` = run 22; `sha256sum -c` all 5 files OK; stats identical |
| 25 | added empty-evidence guard to `prepare`; `pytest`; `prepare`; `sha256sum -c` | 40 passed in 0.36s; 5/5 OK |

Processed-file SHA-256 (seed 42, run 25):
```
2b7d33967ffdd902b58e748b5cc1a405a749e6cee8b8d01d3c48ddbb54f25d45  split.json
4c7880300b1169a95d5f9455b8258a14009ef0d2279fa6d1cc5001ab01896eeb  train_label.jsonl
a6da733c37f34170272932d5a97a84aabba4d57b30b4e02513624e82872fb70d  train_rationale.jsonl
d92f73916e93f0545b0ba1815ffd43e9c355e97bd2a8e17ff9943c4520811f86  validation_label.jsonl
aabd91d3d89b35c6b5141ad3cc22fc5ea21df742ca8947246829e11c636898fd  validation_rationale.jsonl
```
Lesson: for mutation checks, run with `python -B` or clear `__pycache__` after restoring.

### Phase 2 addendum — D-015 (NEI length follows gold lengths)
| # | Command | Result |
|---|---|---|
| 26a | clear `__pycache__`; `python -B -m pytest` | 44 passed in 0.34s |
| 26b | `PYTHONHASHSEED=0 python -B -m vericite prepare`, then `PYTHONHASHSEED=999` same, `sha256sum -c` | 5/5 OK; stats.json output identical; empty evidence 0 / 0; train weights `{1: 717, 2: 45, 3: 5}`; train NEI sizes 266/14/2; validation NEI sizes 67/6 |

Processed-file SHA-256 (seed 42, run 26 — **current**; re-verified at Phase 3 start):
```
2b7d33967ffdd902b58e748b5cc1a405a749e6cee8b8d01d3c48ddbb54f25d45  split.json              (same as run 25)
8801ea3d13856222fd37afbd0e2f39de50d22d2d4cd945f48aceb1d804a345d8  train_label.jsonl       (changed by D-015)
a6da733c37f34170272932d5a97a84aabba4d57b30b4e02513624e82872fb70d  train_rationale.jsonl   (same as run 25)
279e5e747deb018ec71897ab27ebbb5578ed4e78e157d36672f11eb3fd84994c  validation_label.jsonl  (changed by D-015)
aabd91d3d89b35c6b5141ad3cc22fc5ea21df742ca8947246829e11c636898fd  validation_rationale.jsonl (same as run 25)
```

Pytest output (run 25):
```
collected 40 items

tests\test_cli.py ..                                                     [  5%]
tests\test_config.py .....                                               [ 17%]
tests\test_download.py ...                                               [ 25%]
tests\test_examples.py ..........                                        [ 50%]
tests\test_healthver.py ....                                             [ 60%]
tests\test_sample_fixture.py ...                                         [ 67%]
tests\test_scifact_loader.py ........                                    [ 87%]
tests\test_split.py .....                                                [100%]

============================= 40 passed in 0.36s ==============================
```

## 2026-10-27 — Phase 3 (evaluation code, baselines, BM25)

**Environment:** same laptop; Git Bash; `.venv` Python 3.11.9 with pytest 8.4.2,
scikit-learn 1.9.1, numpy 2.4.6, scipy 1.17.1 (no PyTorch). Reference environment
(scratchpad, outside the repo): Python 3.11.9 venv with jsonlines, pandas 3.1.0,
scikit-learn 1.5.2. Reference code: `allenai/scifact` @ 68b98a56d93e0f9da0d2aab4e6c3294699a0f72e,
`allenai/scifact-evaluator` @ 66feffc5b2cc9e28e3ce3b8c9e824c3c642981eb (both read before running).

| # | Command | Result |
|---|---|---|
| — | `python -B -m pytest tests/test_scifact_metrics.py` | 12 passed |
| 27a | `python -B scripts/compare_reference_metrics.py --scifact <ref>/scifact --evaluator <ref>/scifact-evaluator --reference-python <refenv>/python.exe` with scikit-learn 1.9.1 in refenv | eval.py: 12/12 OK; rationale_selection.py: 3/3 OK; label_prediction.py **crashed**: `AttributeError: 'float' object has no attribute 'round'` (reference script vs new scikit-learn) |
| 27b | refenv: `pip install scikit-learn==1.5.2` (repo pins 0.22.2, no Python 3.11 build); same command | exit 0, **ALL MATCH: 30 OK, 0 BAD** (output below) |
| — | `python -B -m pytest tests/test_bm25.py tests/test_baselines.py` | 5 passed; 5 passed |
| 28 | `sha256sum` processed files; `grep -rln claims_dev vericite scripts` | match run 26; only `vericite/data/prepare.py` references the dev file |
| 29 | `python -B -m vericite baselines` | exit 0, ~5 s; metrics in PHASE_03.md |
| 30 | re-run (also with `PYTHONHASHSEED=5`) after adding the supplementary BM25 view and README; `sha256sum -c` | 5/5 outputs identical |
| 31 | `python -B -m pytest` | **66 passed** in 1.90s |

Reference comparison output (run 27b, values as printed):
```
== 1. Pipeline metrics (scifact-evaluator/evaluator/eval.py)
  OK  abstract_label_only_f1          reference=0.4615384615384615   ours=0.4615384615384615
  OK  abstract_label_only_precision   reference=0.5                  ours=0.5
  OK  abstract_label_only_recall      reference=0.42857142857142855  ours=0.42857142857142855
  OK  abstract_rationalized_f1        reference=0.30769230769230765  ours=0.30769230769230765
  OK  abstract_rationalized_precision reference=0.3333333333333333   ours=0.3333333333333333
  OK  abstract_rationalized_recall    reference=0.2857142857142857   ours=0.2857142857142857
  OK  sentence_label_f1               reference=0.4444444444444445   ours=0.4444444444444445
  OK  sentence_label_precision        reference=0.4                  ours=0.4
  OK  sentence_label_recall           reference=0.5                  ours=0.5
  OK  sentence_selection_f1           reference=0.5185185185185186   ours=0.5185185185185186
  OK  sentence_selection_precision    reference=0.4666666666666667   ours=0.4666666666666667
  OK  sentence_selection_recall       reference=0.5833333333333334   ours=0.5833333333333334
== 2. Rationale selection (scifact/verisci/evaluate/rationale_selection.py)
{'precision': 0.4666666666666667, 'recall': 0.5833333333333334, 'f1': 0.5185185185185186}
  OK  precision / recall / f1 (3 values identical)
== 3. Label prediction (scifact/verisci/evaluate/label_prediction.py; prints 4 decimals)
Accuracy 0.5 | Macro F1 0.5222 | Macro F1 w/o NEI 0.45
F1 [C N S] [0.5 0.6667 0.4] | Precision [0.5 1. 0.3333] | Recall [0.5 0.5 0.5]
Confusion Matrix [[1 0 1] [0 1 1] [1 0 1]]
  OK  accuracy, macro_f1, macro_f1_without_nei, 9 per-class values, confusion_matrix
== 4. Abstract retrieval (scifact/verisci/evaluate/abstract_retrieval.py; prints 4 decimals)
Hit one: 0.7143 | Hit all: 0.5714
  OK  hit_one, hit_all
ALL MATCH
```
(Section 1–2 lines copied verbatim; sections 3–4 condensed onto fewer lines; full
per-value lines were all `OK`.) Scope: toy fixtures only — the evaluator's own fixture
is official dev data and was not used.

Experiment output SHA-256 (`phase3_baselines_seed42`, run 30):
```
094ae39ee15ffb2b63bbdb967c687dee095c1990e2085e764f6279f7fa3819b8  bm25_retrieval.jsonl
e561de35454863494612d5b2e1d5584d81e520e9f96173b3287115ac4a3b5302  label_predictions.jsonl
085e3efaa602c2726e99fb7b15d6638043dca35fac1c99c032902fde45354e6a  pipeline_predictions.jsonl
5ab142c91b77eb95bdab71ad12eab2a0f1ddc441ed20e586a20d86dec5ab0182  rationale_predictions.jsonl
ce83c5304c7c375580327bb738863d73abd28cfa3ac220da0794e21d30fafd43  metrics.json
```
