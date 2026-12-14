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

## 2026-10-27 — Phase 4 (in progress: code built, no GPU run yet)

**Environment:** `.venv` Python 3.11.9; added torch 2.14.1+cu130, transformers 5.21.0,
sentencepiece 0.2.2 (with tokenizers 0.23.3, safetensors 0.8.0, huggingface_hub 2.3.0).
Pre-flight: Phase 3 APPROVED, compute mode A, processed files = run 26, on AC power,
2.8 GB system RAM free, GPU 0 MiB used.

| # | Command | Result |
|---|---|---|
| 32 | `torch.cuda.is_available()` etc. | True; RTX 3050 Laptop GPU, capability (8, 6), bf16 supported; `mem_get_info` free 3,299 MiB of 4,095 MiB |
| 33 | `fetch_pretrained()` | 7 files at revision 6f5cf0a; `model.safetensors` 368,877,646 bytes, SHA-256 matches D-021; files read-only |
| 34 | token lengths with the checkpoint tokenizer | pair format `[CLS] sentence [SEP] claim [SEP]`; train_rationale median 50, p99 133, max 281, >256: 2; validation_rationale max 249, >256: 0; train_label max 249; validation_label max 244 |
| 35 | `python -B -m vericite baselines` after moving shared helpers; `sha256sum -c` vs run 30 | 5/5 identical (refactor changed no output) |
| 36 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest tests/test_rationale_model.py` | 11 passed (tiny random DeBERTa, CPU) |
| 37 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest` | 77 passed in 10.79s |

No gate, smoke or training run on the GPU yet: paused for P-9.

### Phase 4 — gate, smoke test, training
| # | Command | Result |
|---|---|---|
| 38 | `python -B -m vericite gate` (gradient_checkpointing false) | peak reserved 4,374 MiB (on longest inputs 4,268), 0.907 s/step, eval 0.0258 s/example, projected 21.2 min, `passes_d003: false`; load report: only `classifier.weight`, `classifier.bias` re-initialised (size mismatch 3→1) |
| 39 | same with gradient_checkpointing true | peak reserved 2,532 MiB (longest inputs 2,272), 0.632 s/step, eval 0.0081 s/example, projected 13.9 min, `passes_d003: true`; trainable 86,040,577 / total 184,422,913; frozen 98,382,336 |
| 40 | `python -B -m vericite smoke-rationale` (8 steps, 10 validation claims) | losses 1.509 → 0.985, all finite; 106 validation examples scored; reload max abs score difference 0.0; checkpoint 746,057,967 bytes, deleted; peak 3,000 MiB |
| 41 | `python -B -m vericite train-rationale` | started in background; see run 42 |
| 42 | (run 41 finished) | exit 0; 15.0 min; best epoch 1: threshold 0.15, P 0.5776, R 0.6634, **F1 0.6175**; epoch 2: 0.10 / 0.5336 / 0.7079 / 0.6085; epoch 3: 0.05 / 0.5676 / 0.6238 / 0.5943; pos_weight 7.18104; 421 steps/epoch; training peak 3,482 MiB; loss at step 25 of epoch 1 = 1.333, step 400 of epoch 3 = 0.529; checkpoint 746,058,284 bytes |
| 43 | reload checkpoint with `EvidenceSelector.load`, score all 1,693 validation pairs twice (GPU) | max abs diff vs training-time scores 0.0; between the two runs 0.0; recomputed F1 0.6175; max 3 sentences per abstract; params float32 |
| 44 | `python -B scripts/plot_threshold_sweep.py` (after `pip install matplotlib==3.11.2`) | wrote `reports/generated/figures/threshold_sweep.{png,svg,csv}`; image inspected; label moved off the crossing lines and re-rendered |
| 45 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest`; `python -m vericite info` | 77 passed in 10.77s; heavy ML modules loaded: none |

Phase 4 artifact SHA-256:
```
2da0dc20932ec8b98f3038900b16a34938135e9d6dd190c405e7d2bb5331fa2a  phase4_rationale_selector_seed42/metrics.json
a3e89e4aacd4ddf307f16581d9ef88a4cecf7eb16330e1383c3ccc2702d48ec3  phase4_rationale_selector_seed42/validation_probabilities.jsonl
b7f8af004d7454e6e3bbe977d09a5225f20463c025bcf26a7ffbd89894377e9f  phase4_rationale_selector_seed42/validation_rationale_predictions.jsonl
aef68ad20599f2fbe828f1986e97afd7e376667f5d66332f10191d26ad6ce28a  phase4_rationale_selector_seed42/train_log.jsonl
07d535c56c0f447c57a1206a2114a43e0dedafeb110856200ac959ec4cf6fe3c  figures/threshold_sweep.csv
```

## 2026-10-27 — Phase 5 (label predictor)

Pre-flight: Phase 4 APPROVED (D-029); D-026/D-030 recorded; processed files = run 26.

| # | Command | Result |
|---|---|---|
| 46 | reload Phase 4 selector, rescore 1,693 validation pairs (GPU) | max abs diff vs Phase 4 scores 0.0; threshold 0.15; F1 0.6175 → loadable and reproducible |
| 47 | refactor (shared `training_utils.py`, `evaluation/label_inputs.py`); `python -B -m vericite baselines`; `sha256sum -c` vs run 30 | 5/5 identical; 77 tests passed |
| 48 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest tests/test_label_model.py` | 17 passed |
| 49 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest` | 94 passed in 10.52s |
| 50 | `python -B -m vericite smoke-label` (6 steps) | longest input 249 tokens; peak 2,280 MiB on longest inputs, 3,108 MiB overall; losses 0.630, 1.759, 0.889, 1.573, 1.098, 2.005 (finite; noisy as expected for 6 warm-up steps); probabilities sum to 1; reload diff 0.0; labels after reload {0: SUPPORTS, 1: NEI, 2: CONTRADICTS}; new parameters none; 746,064,187-byte checkpoint deleted |
| 51 | `python -B -m vericite train-label` | started in background |
| 52 | (run 51 finished) | exit 0; 4.75 min; 66 steps/epoch; best epoch 3: acc 0.8717, macro-F1 0.8662 (F1 S 0.877, C 0.835, N 0.886); per-epoch macro-F1 0.836 / 0.816 / 0.866 / 0.855 / 0.861; loss 1.431 → 0.001–0.04 (epoch 5); peak 3,662 MiB (validation); new parameters none; checkpoint 746,064,610 bytes |
| 53 | `python -B -m vericite evaluate-label` | exit 0, 45 s. Gold evidence macro-F1: NLI-transfer 0.641, fine-tuned 0.866. Selected evidence: 0.696, 0.799 (69/187 pairs no selection). Pipeline abstract-rationalized F1: NLI-transfer 0.612, fine-tuned 0.732. NLI-transfer weights unchanged (fingerprint d1e8646d…) |
| 54 | per-pair analysis of predictions.jsonl | 12 true-evidence pairs with no selection; on 118 pairs with a selection fine-tuned correct 105 (gold) → 93 (selected); accuracy by selected length 1/2/3: 32/44, 27/34, 34/40; truly-NEI pairs with a selection: 16, of which 13 predicted SUPPORTS/CONTRADICTS |
| 55 | `LabelPredictor.load` on the real checkpoint; compare predictions | reload reproduces all 187 gold-mode predictions; id2label {0: SUPPORTS, 1: NEI, 2: CONTRADICTS}; probabilities sum 1.0; synthetic example 1.000/0.000/0.000 (over-confident) |
| 56 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest`; `vericite info` | 94 passed in 11.56s; heavy ML modules loaded: none |

Phase 5 artifact SHA-256:
```
f5b2ce3dc917d31332cec92ed25febe562de85b60f349b0a27be5557a5439adf  phase5_label_predictor_seed42/train_log.jsonl
3eb32fee7e024769d3175f2f019bbfa2f31a48e604ab404bf113fab0e83d3af8  phase5_label_predictor_seed42/validation_gold_evidence_predictions.jsonl
34002091ebf0a2d72cc010e5413f80967f7cc4316dffbf8c9483e9bfdf99020c  phase5_label_predictor_seed42/metrics.json
fba08f8f8b209a8f40d50a460bdd53613c637f850fb3b4ea53490c4a8fb29b77  phase5_label_evaluation_seed42/predictions.jsonl
250025775146daea8ca00b77276798d12e15d83e3281f16db77ed55b279943b5  phase5_label_evaluation_seed42/metrics.json
```
| 57 | `git status` after creating `vericite/models/label.py` | file not listed; `git check-ignore -v` → `.gitignore:11:models/` matches `vericite/models/*.py`; `git ls-files vericite/models` empty; Phase 4 commit 0782156 has no `vericite/models` files |
| 58 | anchor rules to `/checkpoints/ /models/ /runs/ /wandb/`; sweep `git ls-files --others --ignored --exclude-standard` | `vericite/models/label.py` no longer ignored; `checkpoints/` still ignored; no other ignored source/test/config/doc file |
| 59 | `pytest tests/test_repo_hygiene.py` (fixed rule) / with the old `models/` rule temporarily restored | 2 passed / 1 failed listing exactly the 4 `vericite/models` files (first version of the test fed `\n`-joined text and Windows added `\r` to each path — a false pass for filename rules; fixed with NUL-separated bytes) |
| 60 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest` | 96 passed in 11.19s |
| 61 | fresh `git clone` of commit 25efb2c into the scratchpad; `pytest` inside the clone | 95 passed, 1 skipped (the downloaded-checkpoint config test; the clone has no checkpoint). The repository is complete again (D-033) |

### Phase 5b — P-12 hard-NEI run (D-035, D-036)
| # | Command | Result |
|---|---|---|
| 62 | `python -B -m vericite prepare`; `sha256sum -c` vs run 26 (after adding `nei_strategy`) | 5/5 OK — default path unchanged |
| 63 | `python -B -m vericite build-hard-nei` | 1,049 examples (481 / 286 / 282); NEI sizes 258 / 17 / 7; 38 of 282 NEI identical to the random version; 0 empty; SHA-256 `5cf702c4ab8bcaf9c94b3bf7ae8d916a1d96804cc2c265a352c113577c196a65` |
| 64 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest` | 100 passed in 11.76s |
| 65 | `python -B -m vericite train-label --config configs/label_predictor_hard_nei.json` | exit 0, 4.86 min; per-epoch gold macro-F1 0.813 / 0.802 / 0.803 / **0.818** / 0.809; best epoch 4; peak 3,014 MiB (eval batch 16) |
| 66 | `python -B -m vericite evaluate-label --label-model phase5b_label_predictor_hard_nei_seed42 --name phase5b_label_evaluation_hard_nei_seed42` | exit 0; NLI-transfer results identical to run 53; fine-tuned gold macro-F1 0.818, selected 0.776; pipeline abstract-rationalized F1 0.707 (P 0.752, R 0.667) |
| 67 | per-pair comparison with run 53 | hard-NEI errors 13 → 10 of 16; real evidence called NEI 5 → 11 of 102 (selected), 5 → 20 of 114 (gold) → keep current model (D-036) |

## 2026-10-27 — Phase 6 (pipeline + validation evaluation)

| # | Command | Result |
|---|---|---|
| 68 | reload both checkpoints; rescore validation | selector max diff 0.0, F1 0.6175, threshold 0.15; label predictor reproduces 187/187 recorded predictions; processed files and 4 raw downloads verified |
| 69 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest tests/test_pipeline.py tests/test_text.py` | 18 passed |
| 70 | `python -B -m vericite evaluate-pipeline` | exit 0, 3 min 23 s. A oracle: rationalized F1 0.732 (= Phase 5 on all 12 official metrics); B BM25 top-3: 0.486 (P 0.402, R 0.614), hit_one@3 0.914; C1 HealthVer dev given evidence macro-F1: fine-tuned 0.574, NLI-transfer 0.480, TF-IDF 0.355, majority 0.145; C2 pipeline macro-F1 0.456, no evidence selected 1,588/1,917. Fingerprints: selector model.safetensors `c6472ba0bd701a91d1fdc2d87de9854127b9f2eebb4d4714c1bd2ea4d6b0cbb3`, label predictor `174a806c51ef5dc907744ebf84e845fa04ace6e2a53f766bae243b051f7c176f`, raw manifest `53a63e5183e3d425bb8a09497f6d23a63f746280b540cd2c18b724ffeb20e7bb`, code commit 10102ad + uncommitted Phase 6 files |
| 71 | second `evaluate-pipeline`; `sha256sum -c` | metrics.json `d4b0ef02ebb6be281b2eebd09cfede30e1062810b428d34c0ea9f58e8cd7e6a3`, predictions.jsonl `90d580c5ff10615fc6b0dab205687e9facd84c31c9ed1df35ac6aac85d008d15`: both OK (byte-identical) |
| 72 | worked example via `VeriCitePipeline.verify` (claim 242, doc 2212067) | sentences 3 (0.953) and 5 (0.823) kept; CONTRADICTS 0.9986; equals recorded prediction |
| 73 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest`; `vericite info` | 118 passed in 11.13s; heavy ML modules loaded: none |

## 2026-10-27 — Phase 7 (product scope; documentation only)

| # | Command | Result |
|---|---|---|
| 74 | `PYTHONPATH=. python -B smoke_pipeline.py cuda` / `cpu` (fresh processes, real checkpoints, validation claim 242 / abstract 2212067) | GPU: load 7.6 s, verify 0.43 s; CPU: load 5.7 s, verify 2.01 s; both CONTRADICTS 0.9986, evidence [3, 5], repeat identical; unrelated sentences → NEI `no_evidence_selected`. Without `PYTHONPATH=.` a script outside the repo fails with `No module named 'vericite'` (D-010) |
| 75 | Semantic Scholar Graph API via `urllib` (public identifiers only) | made-up DOI → HTTP 404 `"Paper with id DOI:… not found"`; `CorpusId:2212067` → 429, 429, then 200 with title "Molecular Systems Biology Peer Review Process File …", no DOI, no abstract; DOI written from memory (10.15252/msb.20145218) → 404 (inconclusive) |
| — | `pip list`; `pip index versions` | no UI/document library installed; available: streamlit 1.66.1, fastapi 0.162.0, uvicorn 0.54.0, python-multipart 0.0.32, pypdf 6.21.2, python-docx 1.2.0; stdlib `zipfile`+XML extracted DOCX paragraphs from an in-memory test file |
| 76 | `git diff --stat ddc09b8.. -- vericite tests configs scripts` | empty — no application code changed in Phase 7 |
| 77 | Semantic Scholar with the team's key from `.env` (`SEMANTIC_SCHOLAR_API_KEY`, 44 characters; value never printed), `x-api-key` header, 1.1 s between requests | 200, **429**, 200, then **429** for the made-up DOI → key accepted, still rate-limited at ~1 request/s. `.env` is git-ignored and was never committed |

## 2026-10-27 — Phase 8 (upload and text extraction, D1 fix)

| # | Command | Result |
|---|---|---|
| 78 | `pytest tests/test_pipeline.py` with the D1 fix; same test against the previous `pipeline.py` (git stash) | 15 passed; on the old code the new test fails with `SafetensorError: Error while deserializing header: header too large` |
| 79 | `python -B tests/fixtures/reports/build_fixtures.py` twice; `sha256sum -c` | `sample_report.docx: OK` (byte-identical rebuild); DOCX 2,185 B, PDFs 608 B and 568 B |
| 80 | `python -m vericite extract` on the three fixtures | TXT 5 blocks, MD 5 blocks (2 headings), DOCX 9 blocks (3 headings) with warnings `docx_footnotes_skipped`, `docx_tables_skipped`; all markers and DOIs unchanged |
| 81 | `python -m vericite extract greek.txt` (`TNF-α … 5 μg [1].`) via a pipe | **before fix:** exit 1, `UnicodeEncodeError: 'charmap' codec can't encode character '\u03b1'`; **after** UTF-8 output: exit 0, text correct |
| 82 | `pytest tests/test_extract.py` | 37 passed in 0.62s |
| 83 | `python -m vericite extract` on `sample_scanned_like.pdf` / a `.rtf` | exit 2, `pdf_not_supported: …` / `unsupported_format: …`, no traceback |
| 84 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest`; `vericite info` | **156 passed** in 11.88s; heavy ML modules loaded: none |

## 2026-10-27 — Phase 9 (citation and reference mapping)

| # | Command | Result |
|---|---|---|
| 85 | `split_sentences` on `claim [1]. …`, `claim.[1] …`, `claim. [1] …` | 1st correct; 2nd merged both claims into one sentence; 3rd moved `[1]` into the next sentence → a citation-aware splitter was needed (D-053) |
| 86 | `map_citations` on the Phase 8 fixtures | TXT and DOCX: 7 mapped pairs, DOIs normalised (`FAKE.0004` → `fake.0004`); MD (references 1–2 only): 2 mapped, `[2, 3]`→3 and `[4]` `marker_without_reference`, `[1-3]` `ambiguous_marker` |
| 87 | 7 scenario fixtures in `tests/fixtures/citations/` | first run showed one flaw: in `A. [1] B [2].` sentence A was marked UNCITED and the review row showed only B → fixed (both sentences shown, A not called uncited) |
| 88 | `pytest tests/test_citation_mapping.py` | 44 passed in 0.87s |
| 89 | mutation: `MAX_RANGE_SPAN` 20 → 50 | **not caught** (the 1–30 case was already caught by the missing-number rule) → added `test_range_span_limit_applies_even_when_every_reference_exists`; re-run: caught (1 failed); restored |
| 90 | mutation: ignore markers glued to a full stop | caught (2 failed); restored, `__pycache__` cleared, `python -B` |
| 91 | `python -m vericite parse-report tests/fixtures/reports/sample_report.txt` | 7 mapped, 1 uncited, 0 review, no warnings; worked example in PHASE_09.md |
| 92 | `CUDA_VISIBLE_DEVICES="" python -B -m pytest` | **201 passed** in 28.7–34.6s (was 11.9s: `--durations` shows the new tests take ≤ 0.4s; the time is PyTorch import/startup and machine load, not Phase 9 code) |

## 2026-10-27 — Phase 10 (paper lookup and abstract retrieval)

| # | Command | Result |
|---|---|---|
| 93 | read `api.semanticscholar.org/graph/v1/swagger.json` and `semanticscholar.org/product/api` (Python script over the JSON) | endpoints, fields, 404 and `total=0` behaviour, `x-api-key` header and rate-limit wording confirmed (D-056); first parse crashed (`AttributeError: 'list' object has no attribute 'get'`, non-operation keys under a path) → iterate only dict operations |
| 94 | `title_similarity` on hand-made title pairs | identical / case-punctuation-accents 1.000; 1 char 0.994; 1 word 0.924; 2 words 0.924; subtitle 0.839; same topic other paper 0.524; unrelated 0.164 → thresholds D-057 |
| 95 | `python -B -m pytest tests/test_lookup.py tests/test_config.py` (first run) | 6 failed, 49 passed. 2 real bugs: `with sqlite3.connect()` commits but does **not close** the connection → Windows `PermissionError [WinError 32]` when `clear-cache` deletes the file (fixed: `closing()`). 4 test bugs: the fake clock never advanced during sleeps, so throttle waits were mixed into back-off assertions (fixed: `FakeClock`) |
| 96 | `python -B -m pytest tests/test_lookup.py` | 50 passed, 1 skipped (live test) |
| 97 | 8 mutations, one at a time, then restored (`-B`, `__pycache__` cleared): 404/429 treated alike; cache read despite `--refresh`; blank abstract accepted; first plausible auto-picked when several; DOI title check removed; cache expiry removed; Phase 9 review rows overwritten; empty title search cached | all 8 caught (1 failed each) |
| 98 | added per-run memo + `test_duplicate_doi_in_two_references_is_fetched_once_even_without_cache`; stopped caching empty searches (cache docstring promised "never not-found") | 51 passed, 1 skipped |
| 99 | `python -m vericite parse-report tests/fixtures/reports/sample_report.docx` (pre-flight) | 7 mapped pairs, as in Phase 9 |
| 100 | live manual check (one request, team key from `.env`, not printed): `get_by_doi("10.18653/v1/N18-3011")` (DOI from the Semantic Scholar docs) | HTTP 200 on attempt 1: paperId `649def34f8be52c8b66281af98ae884c09aef38b`, "Construction of the Literature Graph in Semantic Scholar", 2018, abstract 697 characters; URL sent contained only the DOI and the field list |
| 101 | `python -m vericite lookup-report <scratch>/report.md --offline --abstracts <scratch>/abstracts.json` (synthetic report = `tests/test_lookup.py` REPORT; abstract file with one synthetic abstract) | exit 0; ref 1 resolved from `user_file` (2 sentences); refs 2, 4 `ABSTRACT_UNAVAILABLE`/`offline`; ref 3 `NEEDS_REVIEW`/`no_identifier`; 1 `UNCITED`; counts `abstract_unavailable: 2` |
| 102 | `python -m vericite lookup-report tests/fixtures/reports/sample_report.docx --offline` (empty cache) | 5 × `ABSTRACT_UNAVAILABLE`/`offline`, 2 × `NEEDS_REVIEW`/`no_identifier`; cache file created empty, then `clear-cache` → deleted |
| 103 | `python -B -m pytest` | **252 passed, 1 skipped** in 29.4s (skipped = live test, needs `VERICITE_LIVE_TESTS=1`) |

## 2026-10-27 — Phase 11 (report-check engine)

| # | Command | Result |
|---|---|---|
| 104 | pre-flight: `PROJECT_STATE.json`; `ls checkpoints/finetuned/`; `git status` | Phase 10 APPROVED, next 11; both Phase 6 checkpoint folders present; only the two state-file hash notes uncommitted |
| 105 | `sha256_of(model.safetensors)` for both checkpoints | `c6472ba0…cbb3` / `174a806c…176f` = Phase 6 fingerprints |
| 106 | `git diff ddc09b8 0436100 -- vericite/pipeline.py vericite/models/ vericite/text.py vericite/evaluation/rationale_threshold.py vericite/labels.py` | only the approved D1 change (`except Exception` → `PipelineLoadError`); inference path unchanged |
| 107 | `VeriCitePipeline.load(...)` + one `verify` on a toy claim, cuda and cpu | loads; threshold 0.15, max length 256; cuda load 14.8 s / verify 1.65 s; cpu 6.2 s / 0.61 s |
| 108 | `pytest tests/test_check_report.py` (first run) | 17 passed, 1 failed — test bug (my rewritten text left `[1, 2]` pointing at a missing reference); fixed with an explicit small report |
| 109 | `pytest tests/test_check_report.py` | **18 passed** in 46.8 s (integration smoke test with real checkpoints ≈ 20 s, CLI test ≈ 14 s) |
| 110 | 7 mutations of `check.py` (non-pending rows verified; wrong abstract chosen; pipeline-None branch removed; sharing removed; invalid-input check weakened; verdict overwritten; model status ignored) — fast tests only, `-B`, `__pycache__` cleared | all 7 caught; file restored (`diff` clean) |
| 111 | `python -m vericite check-report tests/fixtures/check/synthetic_report.md --offline --abstracts tests/fixtures/check/synthetic_abstracts.json --device cuda` and `--device cpu`, each twice | exit 0; 6 VERIFIED (SUPPORTS 4, CONTRADICTS 1, NEI 1 `no_evidence_selected`), 1 ABSTRACT_UNAVAILABLE, 1 NEEDS_REVIEW, 1 UNCITED; 5 model calls; repeat runs identical; cuda vs cpu same verdicts and evidence, max score difference 3.1e-7; wall 32.5 s (cuda) / 33.7 s (cpu) incl. loading and hashing. **Synthetic text — not an accuracy result** |
| 112 | `python -B -m pytest` | **270 passed, 1 skipped** in 55.6 s (skipped = live API test) |
| 113 | `sha256sum reports/generated/experiments/phase6_pipeline_evaluation/*` before and after the phase | unchanged (`8ee0dea6…`, `d4b0ef02…`, `90d580c5…`) |
| 114 | approval review (read-only): fingerprints, `pytest -rs`, `pytest tests/test_check_report.py -v`, Phase 6 hashes, manual step 1 re-run | all as before; integration test PASSED (ran); CLI rows/resolutions/models identical to run 111 except `checked_at` |
| 115 | review probe: `CUDA_VISIBLE_DEVICES=""` vs `-1` | `""` → `torch.cuda.is_available()` **True** (0 devices), GPU not hidden; `-1` → False. `check-report --device cuda` with `-1` → exit 3, cause "No CUDA GPUs are available" |

## 2026-10-27 — Phase 12 (local app; renumbered by D-062)

| # | Command | Result |
|---|---|---|
| 116 | pre-flight: `PROJECT_STATE.json`, `git status`, `grep P-14 docs/` | Phase 11 APPROVED, tree clean at `38e97b5`; **P-14 and P-17 not approved, phase numbers clash** → stopped and asked; team chose Streamlit, app = 12 / eval = 13, P-17 yes (D-061–D-063) |
| 117 | `pip install streamlit==1.66.1`; `pip freeze` before/after | only additions (streamlit, pandas, pyarrow, altair, uvicorn, starlette, …); torch 2.14.1, transformers 5.21.0, scikit-learn 1.9.1, sentencepiece 0.2.2 unchanged |
| 118 | read installed source `streamlit/web/server/server.py`, `runtime/memory_uploaded_file_manager.py` | uploads are held in an in-memory dict (`MemoryUploadedFileManager`) |
| 119 | `pytest tests/test_app.py` (first runs) | 1 test bug (block kind is `heading`, not `HEADING`); 1 real bug: Markdown export raised `KeyError: 'selector_sha256'` when model details are partial → `.get`; 1 test expectation wrong (fake pipeline answers NEI for an unknown claim — the chosen paper *was* verified) |
| 120 | `use_container_width` | deprecated in Streamlit 1.66 → `width="stretch"` |
| 121 | 7 mutations of app/lookup/check code | 4 caught, **3 survived**: (a) candidate choice could overwrite a Phase 9 review row of the same reference — no test; (b) path-in-cause test was vacuous (`json.dumps` doubles Windows backslashes); (c) "Look up again" leaving stale verdicts — no test. Tests added/fixed; re-run: all 3 caught |
| 122 | AppTest of the **unpatched page** with real checkpoints, CPU, Offline on, synthetic abstracts uploaded in the sidebar | preview "4 text blocks · 5 references · 8 cited sentence–reference pairs · 0 need review · 1 uncited sentences"; metrics SUPPORTS 4, CONTRADICTS 1, NEI 1, ABSTRACT_UNAVAILABLE 1, NEEDS_REVIEW 1, UNCITED 1 (same as Phase 11 run 111); 9 expanders; 3 download buttons. Synthetic text — not accuracy |
| 123 | start the server with the command printed by `python -m vericite app --dry-run --port 8599` plus `--server.headless true`; `GET /_stcore/health`, `GET /`, `netstat -ano` | health `ok` after 3.0 s; `/` HTTP 200; listening only on `127.0.0.1:8599`; stopped |
| 124 | real-model exports (CPU, synthetic fixture) via `logic.export_csv` / `export_markdown` | CSV row `b1-s1-r2`: CONTRADICTS, evidence "Systolic blood pressure fell by 8 mmHg …", raw CONTRADICTS 0.9985, source `user_file`, git `38e97b5-dirty`; Markdown with limitations, "No overall accuracy is computed", counts table |
| 125 | `python -B -m pytest` | **304 passed, 1 skipped** in 87.0 s (skipped = live API test; both real-model integration tests ran) |
| 126 | Phase 12 approval review (read-only) → `docs/PHASE_12_APPROVAL_REVIEW.md` | NEEDS FIXES: B1 (user name in exports after a model-load failure; vacuous test) + R1–R6 |
| 127 | fixes B1, R1–R6 (D-064). First attempt edited `logic.py` through a shell heredoc: `"\t"`/`"\r"` became raw control characters (SyntaxError) and one edit did not apply — the CLAUDE.md rule; repaired with a script file | fixed |
| 128 | `pytest tests/test_app.py tests/test_check_report.py -k "not integration"` | first 5 expected failures (old expectations), then 2 bugs in the new tests (paragraph index 0; replacement one character short) → **57 passed** |
| 129 | revert each fix in turn (B1, R1, R2, R3, R4 page, R4 export, R5, R6), `-B`, `__pycache__` cleared | each caught (1 failed); one intended control was a no-op (`set() or set(…)`) and was replaced by a real mutant (escaping set emptied → caught) |
| 130 | `VERICITE_CHECKPOINT_DIR=$HOME/vericite_b1_probe python -m vericite check-report … --offline --abstracts … --device cpu` | exit 3; cause "cannot load rationale selector: FileNotFoundError (vericite_selector.json)"; user name in JSON: False, in stderr: False |
| 131 | server start (serve check) | health `ok` after 3.0 s; `GET /` 200; listening only on `127.0.0.1` |
| 132 | `python -B -m pytest -rs` | **311 passed, 1 skipped** in 87.4 s (skipped = live API test) |

## 2026-10-27 — Fix after the team's first real ChatGPT report (D-066)

| # | Command | Result |
|---|---|---|
| 133 | team uploaded a ChatGPT vitamin D report (.txt) in the app | "0 references · 0 pairs · 7 need review", `no_reference_list` — "References" was inside the conclusion paragraph |
| 134 | reproduced with the same text (`parse-report` logic) | blocks: conclusion + "References" + entry 1 in one paragraph; heading only checked on first lines |
| 135 | fix + 3 tests; mutations (search removed / guard removed / kept text removed) | each caught after rewriting one test whose first version could not catch the guard (a later real heading masked it) |
| 136 | same report after the fix | 5 references (all DOIs, quoted titles), 7 mapped pairs, 7 uncited, no warnings |
| 137 | `python -m vericite check-report vitamin_d.txt` (live Semantic Scholar, 5 DOIs sent; real models, cuda) | ref 1 found with abstract (16 sentences); refs 2, 4, 5 found but **no abstract** in Semantic Scholar (`no_abstract_published`); ref 3 `rate_limited` (HTTP 429 after retries). 3 VERIFIED: SUPPORTS 1, NEI 2. Real output, one report — not an accuracy result |
| 138 | `python -B -m pytest` | **314 passed, 1 skipped** |

## 2026-10-27 — PubMed as second abstract source (D-067)

| # | Command | Result |
|---|---|---|
| 139 | read NCBI docs: Bookshelf NBK25497/NBK25499/NBK25500 (WebFetch and curl) | only a reCAPTCHA browser check — not readable; used the NLM Data Guide and PubMed Help instead (D-067); API-key option left unverified and unused |
| 140 | live: ESearch `"<doi>"[aid]` (retmode json) for the 4 vitamin D DOIs + `10.1234/fake.9999`; EFetch PMID 20460620 (retmode xml) | HTTP 200; `esearchresult.idlist` 1 PMID each (29279934, 37654099, 20460620, 24729336), `[]` for the fake DOI; EFetch: `PubmedArticle`, `ArticleTitle`, 8 labelled `AbstractText` parts, `ArticleId IdType="doi"` = 10.1001/jama.2010.594 |
| 141 | refactor: shared HTTP client to `vericite/lookup/http.py` | `pytest tests/test_lookup.py` 51 passed, 1 skipped (unchanged) |
| 142 | `pytest tests/test_pubmed.py` (first runs) | 1 test bug (unrouted requests in a full-report test), 1 test bug (URL-encoded `[aid]`) → **25 passed** |
| 143 | 6 mutations (several PMIDs accepted; DOI check off; title check off; "not found needs both" off; offline guard off; S2-failure fallback off) | 5 caught; **offline guard survived** (offline never reached PubMed in the test) → test rewritten with a cached paper without abstract; re-run: caught |
| 144 | `python -m vericite check-report vitamin_d.txt` (live S2 + PubMed, real models, cuda) | all 5 references RESOLVED: ref 1 abstract from Semantic Scholar (cache), refs 2, 4, 5 abstracts from PubMed (PMIDs 29279934, 20460620, 24729336), ref 3 paper + abstract from PubMed after S2 failure; **7 VERIFIED: SUPPORTS 4, CONTRADICTS 1, NEI 2** (was 3 verified). Ref 3 CONTRADICTS looks like a **model error**: evidence "decreased the odds … by 1% (OR=1.01 …) … not statistically significant" supports the claim. One report — not an accuracy result |
| 145 | `pmid` missing from provenance when the whole paper came from PubMed → added; `python -B -m pytest` | **339 passed, 1 skipped** |

## 2026-10-27 — Readable, verifiable Markdown export (D-068)

| # | Command | Result |
|---|---|---|
| 146 | team's export of the vitamin D report | hard to read: `\.`, `\-`, `\(`, `\[1\]` everywhere (over-escaping from D-064 R4), uncited sentences interleaved, codes like `evidence_selected` and `cache`, no links; ref 5 evidence was 3 sentences glued ("(4%).There is") |
| 147 | new `md()` + `export_markdown` + `reason_text`/`source_text`/`paper_links`; page row panel updated | first test run: 3 expected failures (old format), then one bug in my new test (`\<img` contains `<img`) → fixed to check for an unescaped `<` |
| 148 | `pytest tests/test_app.py tests/test_pubmed.py` | 64 + 27 passed (new tests: layout order, links, plain reasons, no escape noise; glued-sentence fix incl. an older cached copy) |
| 149 | real export of the vitamin D report (live lookups from cache, real models, cuda) | overview table; CONTRADICTS (ref 3) first, NEI next, SUPPORTS after; DOI / PubMed / Semantic Scholar links; "Abstract from: PubMed, PMID 37654099, …"; ref 5 evidence now sentences 16, 18, 21 (was one glued sentence 12); verdicts unchanged |
| 150 | `python -B -m pytest` | **341 passed, 1 skipped** |

## 2026-10-27 — Calibration (D-069)

| # | Command | Result |
|---|---|---|
| 151 | inspect `phase6_pipeline_evaluation/predictions.jsonl` | A (validation, cited) 118 rows with probabilities, B (BM25 top-3) 187, HealthVer dev 329 (nested under `pipeline`); file hash `90d580c5…` unchanged |
| 152 | `pytest tests/test_calibration.py` (first run) | 2 failed: fit returned T = 0.05 — NLL clamped the *output* probability at 1e-12, so the loss was flat for large 1/T and the golden-section search drifted to the edge. Fixed with log-sum-exp; 8 passed |
| 153 | `python -m vericite calibrate` (pre-registered pool A+B, n=215) | T = 10.65; out-of-fold ECE 0.485 → 0.042; HealthVer dev 0.303 → 0.188 (mean confidence 0.482 vs accuracy 0.657); rule passed |
| 154 | sensitivity: pools A and B separately; HealthVer dev at T = 1, 2.63, 10.65 | A: n=118, acc 0.788, T 2.63, OOF ECE 0.177 → 0.082; B: n=187, acc 0.439, T 13.50; HealthVer ECE 0.303 / 0.164 / 0.188 |
| 155 | team decision (asked): use pool A, disclose | `python -m vericite calibrate` → T = 2.627, `configs/calibration.json`, both studies in metrics.json |
| 156 | `python scripts/plot_reliability.py` | reliability_label_predictor.png/.svg/.csv; HealthVer stays below the diagonal (still overconfident) |
| 157 | real vitamin D report, real models + calibration | confidences: SUPPORTS 93 %, 92 %, 78 %, 67 %; CONTRADICTS (the model error) 71 %; NEI 63 %; one NEI without evidence has none. Raw scores were 0.90–1.00 for all |
| 158 | `python -B -m pytest` | **354 passed, 1 skipped** |

## 2026-10-27 — Demo features (D-070)

| # | Command | Result |
|---|---|---|
| 159 | HTML export of the vitamin D report (real models, calibration) + `html.parser` check | 28,979 bytes; all tags closed; 14 internal links, 0 broken; external links only doi.org, pubmed.ncbi.nlm.nih.gov, www.semanticscholar.org; no `<script>`, `src=` or `<link>` |
| 160 | app: highlighted view + HTML download; `pytest tests/test_app.py` | 3 expected failures (extra expander, new labels, 4th download button) → tests updated; 43 passed |
| 161 | `pytest tests/test_html_export.py` + 3 mutations (no escaping in the report view; first result instead of most serious; `esc` off) | 7 passed; all 3 mutations caught |
| 162 | `pytest tests/test_batch.py` (first run) | 2 test bugs: reference 5 (no identifier) is cited too (5 not 4; column renamed `refs_looked_up` → `refs_cited`); unrouted title search after a DOI 404 → 7 passed |
| 163 | `python -m vericite check-folder <scratch>/folder_demo` (sample_report.docx, synthetic_report.md, vitamin_d.txt; live lookups, real models) | exit 0; 3 of 3 checked; 12 export files + summary; vitamin D: 5 of 5 references found with abstract, SUPPORTS 4 / CONTRADICTS 1 / NEI 2; fixtures' invented DOIs: 4 not found, 3 lookups rate-limited (HTTP 429) — counted as `refs_lookup_failed`, not "not found" |
| 164 | `python -B -m pytest` | **368 passed, 1 skipped** |

## 2026-10-28 — Retraining (D-071), consistency warning (D-072), AI second check (D-073)

| # | Command | Result |
|---|---|---|
| 165 | per-sentence scores, vitamin D claim, Phase 5 model | sentence 8 alone CONTRADICTS (cal. 79 %), 9 CONTRADICTS 63 %, 10 SUPPORTS 84 %; all three CONTRADICTS 71 % |
| 166 | first measurement of non-significance wording (scratch script) | **wrong** — the regex `n\.?s\.?\b` had no leading word boundary and matched words ending in "-ns"; numbers below replace it |
| 167 | HealthVer train token lengths | median 63, p95 126, max 245; none over 256 |
| 168 | `python -m vericite evaluate-healthver-dev --label-model phase5_label_predictor_seed42` | given evidence 0.574, pipeline 0.456, 1,588 no evidence — identical to Phase 6 (code checked) |
| 169 | `build-mixed-label-data`; `train-label --config configs/label_predictor_mixed.json` | 11,639 examples; val macro-F1 epoch 1 0.861 / **2 0.870** / 3 0.850; best epoch 2; 44.3 min; peak 3,818 MiB |
| 170 | corrected measurement (consistency regex) | non-significance wording: SciFact val 9 pairs (3 wrong) vs 22/109 elsewhere; HealthVer dev 5 (3 wrong) vs 110/324; SciFact train 40, HealthVer train 134 |
| 171 | D-072 rules on 447 development verdicts | narrow rule 0 fires; SUPPORTS rule 0 fires (dropped); broad rule 5/11 wrong vs 51/143 overall (not used); vitamin D case flagged |
| 172 | `evaluate-label --label-model label_predictor_scifact_healthver_seed42` | gold F1 0.870; selected acc 0.797 F1 0.785; pipeline abstract-rationalized F1 **0.703** (Phase 5: 0.732) |
| 173 | `evaluate-healthver-dev --label-model label_predictor_scifact_healthver_seed42` | given evidence **0.831** (0.574); pipeline **0.497** (0.456); 1,588 no evidence |
| 174 | adoption rule | fails on SciFact (−0.029 > 0.01) → Phase 5 model kept |
| 175 | vitamin D case, both models | retrained model still CONTRADICTS (0.76; sentence 8 alone 0.89) |
| 176 | OpenAI spec: `curl` raw.githubusercontent.com/openai/openai-openapi/master/openapi.yaml, parsed with `yaml.safe_load` (`python -I`) | v2.3.0; POST /v1/responses; bearer auth; text.format json_schema strict; `store` default true; `output_text` SDK-only; gpt-4o-mini listed |
| 177 | `pytest tests/test_consistency.py tests/test_judge.py` + 3 judge mutations (quote check off, store true, send all rows) | 15 + 17 passed; all 3 caught |
| 178 | real AI second check on the vitamin D report (CPU, gpt-4o-mini, 4 doubtful rows, store=false) | misread CONTRADICTS → SUPPORTS (quotes found); NEI → SUPPORTS (quotes found); one AI CONTRADICTS blocked (quotes not found); only api.openai.com/v1/responses contacted |
| 179 | `python -B -m pytest` | 1 failed: Phase 12 test forbade "openai" anywhere → narrowed (only judge.py may contact api.openai.com; other names still forbidden) + new test: AI check off by default → **401 passed, 1 skipped** |
| 180 | D-074: app runs the second check automatically (scope from `.env`, default all); no switch, no key field; `tests/conftest.py` forces it off for tests | 3 expected test failures (old checkbox / wording) → rewritten; **404 passed, 1 skipped** |
| 181 | real run, vitamin D report, model (cuda) then OpenAI gpt-4o-mini on all 7 verified pairs | 7 requests; 5 agree; b2-s1-r3 CONTRADICTS → SUPPORTS, b3-s2-r1 NEI → SUPPORTS (quotes found) |

## 2026-10-28 — Combined system on development data (D-075)

| # | Command | Result |
|---|---|---|
| 182 | refactor: replacement rule moved to `judge.decide` (used by app and evaluation) | `pytest tests/test_judge.py` 20 passed |
| 183 | expected model-alone baseline from Phase 6 predictions (setting A) | accuracy 0.8021, macro-F1 0.799 |
| 184 | `python -m vericite evaluate-ai-check --healthver-sample 500` (cuda, gpt-4o-mini, 687 requests, answers saved) | exit 0; 0 failures; SciFact val model 0.802/0.799 (= Phase 6), +AI all 0.775/0.771, doubtful 0.781/0.778, AI alone 0.791/0.784, fixed 17 / broke 22; HealthVer dev sample model 0.610/0.472, +AI all 0.708/0.660, doubtful 0.706/0.656, AI alone 0.714/0.664, fixed 76 / broke 27; quote check blocked 11 (AI right 7) and 23 (AI right 12) |

## 2026-10-28 — Demo contradiction prompts (docs/DEMO_CONTRADICTION_PROMPTS.md)

| # | Command | Result |
|---|---|---|
| 185 | `python -m vericite lookup-report` on 12 trial DOIs, then `python -m vericite check-report <test report> --device cuda` (model alone, no AI check) on 11 hand-written contradicting and 12 faithful sentences | all 12 DOIs resolved with abstracts (Semantic Scholar 8, PubMed 4); 11/11 contradictions → CONTRADICTS (WHI sentence borderline: 0.50 vs SUPPORTS 0.45), 12/12 faithful → SUPPORTS. Demo set we wrote; not an evaluation |
| 186 | group prompt (docs/DEMO_CONTRADICTION_PROMPTS.md): hand-assembled report with its 11 sentences + 4 linking sentences, `check-report --device cuda` with `VERICITE_AI_CHECK=off` | exit 0; 11 VERIFIED, 4 UNCITED; [1] [4] [7] [8] [11] → CONTRADICTS (0.90–0.91), other 6 → SUPPORTS (0.86–0.95). Demo set we wrote; not an evaluation |
