# Phase 3 — Evaluation code, baselines and BM25

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
Phase 2 `APPROVED` (D-016); blockers none; working tree clean at `f049c0c`. Processed
data matched the Phase 2 checksums (TEST_LOG run 26). Passed.

Scope differences from the saved plan, recorded as D-019: the team's prompt has no
compute gate, so the PyTorch install and smoke run move to Phase 4; zero-shot NLI was
allowed only with an approved checkpoint, and none exists, so it was **not run** (P-7).

## What was done
1. Read the official SciFact evaluation docs and code (`scifact` @ 68b98a5,
   `scifact-evaluator` @ 66feffc).
2. Ported, standard library only: the leaderboard pipeline metrics, rationale-selection
   metrics, abstract-retrieval hits, and label-prediction metrics
   (`vericite/evaluation/`). Metric names kept exactly as official.
3. 7 hand-calculated toy claims (`tests/fixtures/eval_toy/`, with the arithmetic in its
   README) covering correct/incorrect labels, missing evidence, partial evidence-set
   overlap, multiple evidence sets and sentences, gold NEI, the 3-sentence cap, and a
   4-sentence gold set. Claim 1 is the worked example from the official docs.
4. Ran the **unmodified official scripts** on the same toy files and compared: **30/30
   values match** (TEST_LOG run 27).
5. Baselines: majority class; TF-IDF + logistic regression for rationale selection and
   for labels; a TF-IDF pipeline on cited abstracts. Zero-shot NLI: not run (P-7).
6. BM25 (stdlib, k1 1.2, b 0.75) over all 5,183 abstracts.
7. Reproducible experiment folder with config, input checksums, git state, predictions
   and metrics. Byte-identical across re-runs and hash seeds.
8. `docs/EVALUATION.md` explaining every metric. 22 new tests (66 total). No model
   fine-tuned; nothing from the official dev split was opened.

## Toy checks vs real results
- **Toy checks** (correctness of code, *not* results): unit tests + reference comparison.
- **Real results**: the table below — our **validation split** (163 claims / 187
  claim–abstract pairs, carved from official train). Not the held-out dev split.

## Real baseline results — validation split, seed 42 (`reports/generated/experiments/phase3_baselines_seed42/`)

**Label prediction with gold evidence** (official unit: one (claim, cited abstract) pair; n = 187)
| Baseline | Accuracy | Macro-F1 | Macro-F1 w/o NEI | F1 SUPPORTS / CONTRADICTS / NEI |
|---|---|---|---|---|
| Majority class (always SUPPORTS) | 0.422 | 0.198 | 0.297 | 0.594 / 0.000 / 0.000 |
| TF-IDF + logistic regression | 0.540 | 0.504 | 0.435 | 0.500 / 0.369 / 0.642 |

**Rationale selection** (TF-IDF cosine + word overlap → logistic regression; ≤ 3
sentences; threshold 0.50 chosen on this same split, so **optimistic**)
| Precision | Recall | F1 |
|---|---|---|
| 0.282 | 0.495 | 0.360 |

**Full pipeline on the cited abstracts** (official leaderboard metrics; optimistic, as above)
| Metric | P | R | F1 |
|---|---|---|---|
| abstract_label_only | 0.521 | 0.325 | 0.400 |
| abstract_rationalized | 0.408 | 0.254 | 0.314 |
| sentence_selection | 0.339 | 0.302 | 0.319 |
| sentence_label | 0.211 | 0.188 | 0.199 |

**BM25 retrieval** over all 5,183 abstracts
| k | hit_one (official, 163 claims) | hit_all (official) | hit_one (103 claims with evidence) | hit_all (with evidence) |
|---|---|---|---|---|
| 1 | 0.859 | 0.822 | 0.777 | 0.718 |
| 3 | 0.914 | 0.902 | 0.864 | 0.845 |
| 5 | 0.926 | 0.920 | 0.883 | 0.874 |
| 10 | 0.957 | 0.945 | 0.932 | 0.913 |
| 20 | 0.975 | 0.963 | 0.961 | 0.942 |

The official hit rate counts the 60 validation claims without evidence as automatic
hits; the right-hand columns (our supplementary view) leave them out.

**What these say, plainly.** The TF-IDF label baseline beats "always SUPPORTS" clearly
(macro-F1 0.50 vs 0.20) but is weakest on CONTRADICTS (F1 0.37): counting words cannot
see that "raises" and "lowers" disagree. The rationale baseline finds about half the
gold evidence while most of what it picks is wrong (P 0.28). In the pipeline, only
~31 % of abstracts get both the right label and the right evidence. BM25 is strong on
SciFact because claims were written from the papers' own wording. These numbers are
the floor the DeBERTa models must beat in Phases 4–5.

## Precision, recall, F1 and why there are label and evidence metrics
See `docs/EVALUATION.md` for the full version. In short: precision = how much of what
we picked was right; recall = how much of what we should have picked we found; F1 =
their harmonic mean, high only when both are high. SciFact scores the label *and* the
evidence because a correct label with wrong evidence is right by luck — and VeriCite
shows the evidence to users, so the evidence must be right too. The gap between
`abstract_label_only` (0.400) and `abstract_rationalized` (0.314) above is exactly the
"right verdict, wrong reason" share.

## Problems found
1. The official `label_prediction.py` crashes with scikit-learn 1.9 (`.round()` on a
   Python float). It pins 0.22.2, which has no Python 3.11 build; the comparison used
   1.5.2. The script itself was not modified.
2. The official evaluator's own test fixture (`gold_small.jsonl`) is the first 10
   claims of the official dev split — our held-out set — so it was deliberately not
   used. Equivalence is therefore shown on our toy cases only.
3. Two official implementations differ: the paper library always caps at 3 sentences,
   the leaderboard evaluator uses max(3, shortest gold set). We port the leaderboard one.
4. The official retrieval hit rate counts evidence-free claims as hits (inflates it);
   we report a supplementary view.

## Acceptance checks
| Check | Result |
|---|---|
| Unit tests cover metric edge cases | ✔ 12 metric tests (partial sets, cap, all-NEI, ordering, illegal label, conflicting gold, zero-division, …) |
| Toy predictions give hand-calculated outcomes | ✔ all toy expectations asserted exactly |
| Official-evaluator comparison recorded with command and output | ✔ TEST_LOG run 27, 30/30 match |
| Baselines run on a small fixture without GPU | ✔ `tests/test_baselines.py`; real run 5 s on CPU |
| No held-out score produced or used | ✔ `claims_dev.jsonl` referenced only by `prepare.py` (integrity check); config states the split |

## Changed files
New: `vericite/evaluation/__init__.py`, `scifact_metrics.py`, `classification.py`;
`vericite/retrieval/__init__.py`, `bm25.py`; `vericite/baselines.py`,
`vericite/baseline_experiment.py`; `scripts/compare_reference_metrics.py`;
`requirements.txt`; `tests/test_scifact_metrics.py`, `test_bm25.py`,
`test_baselines.py`; `tests/fixtures/eval_toy/` (README + 6 files);
`docs/EVALUATION.md`, `docs/PHASE_REPORTS/PHASE_03.md`.
Modified: `vericite/__main__.py` (`baselines`), `README.md`, `CLAUDE.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (D-019, D-020, P-7), `docs/TEST_LOG.md`,
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/NEXT_PHASE_PROMPT.md`.
Generated, git-ignored: `reports/generated/experiments/phase3_baselines_seed42/`.
Outside the repo (scratch, not committed): reference clones and a reference venv.

## Five viva questions with answers
1. **Why not just report accuracy?** Accuracy treats every prediction alike, so a model
   that always says SUPPORTS scores 42 % here while never detecting a contradiction.
   Macro-F1 averages each class's F1, so the rare CONTRADICTS class counts equally; the
   majority baseline drops to 0.20.
2. **What does `abstract_rationalized` require that `abstract_label_only` doesn't?**
   That one complete gold evidence set is among the first three sentences we pick. It
   checks the reason, not just the verdict.
3. **Why does a sentence get no credit if we pick only part of its evidence set?**
   Some evidence needs two sentences together (e.g. a method and a result). Half of it
   doesn't justify the verdict, so SciFact gives credit only for complete sets.
4. **How do you know your metric code is correct?** Two independent checks: tests
   against answers we calculated by hand, and running the original SciFact scripts on
   the same inputs — 30 of 30 numbers identical. Limitation: shown on toy data only.
5. **Why are the rationale and pipeline baseline scores called optimistic?** The
   threshold was chosen to maximise F1 on the same validation split it is scored on. A
   fair score needs data not used for choosing — that is the held-out dev split, used
   once in Phase 7.

## Suggested commit message (not committed)
```
Add Phase 3 evaluation code, baselines and BM25

Port the official SciFact metrics (leaderboard pipeline, rationale,
retrieval, label prediction), verified against the unmodified official
scripts on hand-calculated toy data (30/30 match). Add stdlib BM25,
majority and TF-IDF + logistic-regression baselines with a reproducible
experiment folder, validation split only (D-019, D-020).
```
