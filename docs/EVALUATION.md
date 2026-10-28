# Evaluation — what our numbers mean

All metric code is in `vericite/evaluation/`, ported from the official SciFact code
(sources and commits in `scifact_metrics.py`). Correctness evidence: hand-calculated
unit tests (`tests/test_scifact_metrics.py`) and an exact comparison with the official
scripts on the same toy data (TEST_LOG run 27).

## Precision, recall, F1 in one paragraph
Imagine VeriCite marks some items as "found" (sentences picked as evidence, or
abstracts it gave a label to). **Precision** = of what we marked, how much was right.
**Recall** = of what we should have found, how much we did find. They pull against
each other: marking everything gives high recall but terrible precision; marking only
the single surest item gives high precision but poor recall. **F1** is their harmonic
mean, `2·P·R / (P + R)`. It is high only when *both* are high, so it cannot be gamed
by optimising one side. A useful shortcut: `F1 = 2·correct / (retrieved + relevant)`.

## The four official pipeline metrics
| Metric | A predicted abstract/sentence is correct if… |
|---|---|
| `abstract_label_only` | the abstract is a gold evidence abstract and the label (SUPPORT/CONTRADICT) is right |
| `abstract_rationalized` | …and one whole gold evidence set is inside the first 3 predicted sentences (more if the shortest gold set is longer) |
| `sentence_selection` | the sentence belongs to a gold evidence set and **every** sentence of that set was also predicted |
| `sentence_label` | sentence_selection is satisfied and the abstract's label is right |

NEI is predicted by leaving the abstract out. Abstracts whose gold label is NEI are
not "relevant", so predicting NEI for them costs nothing and predicting a label for them
costs precision.

## Why the task has both label and evidence metrics
A verifier that says "SUPPORTS" for the wrong reason is right by luck, and a user who
checks the shown evidence would find nonsense. `abstract_label_only` measures *the
verdict*; `abstract_rationalized` and the sentence metrics measure *whether the verdict
is backed by the right sentences*. The gap between label-only and rationalized scores
is the share of "right answer, wrong reason". For VeriCite this matters doubly: the
product shows the evidence sentences to the user, so the evidence must be right.

## Module metrics (for developing each model separately)
- **Rationale selection** P/R/F1 (`rationale_selection_*`): sentence-level, label
  ignored, same "whole gold set" rule.
- **Label prediction** with gold evidence: accuracy, per-class P/R/F1, macro-F1
  (average of the three class F1s, so the rare CONTRADICTS class counts as much as the
  common ones), macro-F1 without NEI, confusion matrix. Unit: one (claim, cited
  abstract) pair, as in the official script.
- **Abstract retrieval**: `hit_one` (≥1 gold abstract in the top k), `hit_all` (all of
  them). The official script counts claims with no gold abstract as hits; we also
  report a supplementary version without those claims.

## Known differences from the original code
- The SciFact paper library (`verisci/evaluate/lib/metrics.py`) always truncates to
  3 sentences; the leaderboard evaluator (which we port) allows more when the shortest
  gold set is longer. Toy claim 4 shows the case.
- The reference comparison used scikit-learn 1.5.2 rather than the pinned 0.22.2 (no
  Python 3.11 build exists). Our label metrics do not use scikit-learn at all.
- Equivalence is shown on toy cases only. The evaluator's own test fixture is the
  first 10 claims of the official dev split (our held-out set), so it was not used.

## Calibration of the label predictor (D-069; development data only)
A model is *calibrated* when, among predictions made with 80 % confidence, about 80 % are right. We measure
this with the **expected calibration error (ECE)**: put predictions into 10 bins by their top score; ECE is the
weighted average gap between accuracy and mean confidence in each bin (0 = perfect). The raw label predictor is
badly overconfident (mean top score about 95 %). One temperature T = 2.63, fitted on SciFact validation pairs of a
claim and its cited paper, reduces ECE from 0.177 to 0.082 out-of-fold and from 0.303 to 0.165 on HealthVer dev
(never used for fitting). Verdicts do not change. On HealthVer the model remains overconfident after scaling
(82 % mean confidence vs 66 % accuracy). The pool was chosen after a first, pre-registered pool gave T = 10.6 —
see D-069; the final held-out evaluation (Phase 13) reports ECE with the frozen T.
