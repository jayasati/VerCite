# Phase 5 — Label predictor and the two-stage pipeline

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
Phase 4 `APPROVED` (D-029); selector checkpoint and compute decisions recorded
(D-026, D-030). **The Phase 4 selector was reloaded and re-scored**: identical scores
(max difference 0.0), F1 0.6175 — so Phase 5 builds on a reproducible artifact.
Processed data = run 26. Passed. (No assistant or UI exists or was touched; D-004.)

## The two models in plain language
- The **rationale selector** (Model 1) is a *highlighter*. It reads the claim and one
  abstract sentence at a time and answers "is this sentence relevant evidence?" It
  never decides whether the claim is true.
- The **label predictor** (Model 2) is the *judge*. It reads the claim together with the
  (up to 3) sentences the highlighter marked, and decides: SUPPORTS, CONTRADICTS, or
  NEI. It never sees the rest of the abstract.
- Splitting the job this way means the judge looks only at a few relevant sentences
  (short, focused input), and every verdict comes with the sentences that justify it,
  which a human can check.

## Contract (as built)
| Item | Value |
|---|---|
| Input | `[CLS] evidence sentences (abstract order) [SEP] claim [SEP]` (D-021 premise/hypothesis order) |
| Evidence | gold evidence (oracle mode) or 1–3 selector sentences (pipeline mode); empty evidence rejected — no selection ⇒ NEI without calling the model |
| Tokenizer limits | max length 256 (D-022); truncation cuts evidence, never the claim; longest training input 249 tokens, 0 truncated |
| Output | 3 probabilities (softmax, sum 1) + label = argmax |
| Canonical mapping | `vericite/labels.py`: SUPPORTS 0, NEI 1, CONTRADICTS 2 = the pretrained head's entailment/neutral/contradiction order (D-031); any other order is rejected on load |
| Backbone | D-021 checkpoint @ `6f5cf0a`, fp32; **pretrained 3-way head kept — nothing newly initialised** (load report: `new_parameters: []`) |
| Loss | plain cross-entropy, no class weights (D-031) |

Pretrained vs trained here: all 184.4 M weights came from the checkpoint; embeddings
frozen (98.4 M); 86,042,115 fine-tuned, including the reused head (D-022 reporting rule).

## Data
`train_label.jsonl`: 1,049 examples — SUPPORTS 481, CONTRADICTS 286, NEI 282 — checked
at load: every label known, no empty evidence, every NEI has 1–3 sampled sentences.
Validation: the 187 (claim, cited abstract) pairs of our validation split (79 / 35 / 73).

## Hyper-parameters (`configs/label_predictor.json`)
seed 42 · max length 256 · fp32 · embeddings frozen · gradient checkpointing ·
batch 8 × 2 (effective 16) · AdamW lr 2e-5, weight decay 0.01 · linear schedule, 10 %
warm-up · clip 1.0 · **5 epochs** (66 steps each), best by validation macro-F1 in
gold-evidence mode · evaluation batch 32.

## Runs
1. CPU tests on a tiny random DeBERTa (17 new).
2. Smoke test on real data (6 steps): memory on the 48 longest inputs 2,280 MiB; reload
   identical; labels after reload `{0: SUPPORTS, 1: NEI, 2: CONTRADICTS}`; no weights kept.
3. **One** training run, 4.75 min.
4. One evaluation run (`evaluate-label`, 45 s): both modes, both models, full pipeline.

## Training per epoch (validation, gold evidence)
| Epoch | Accuracy | Macro-F1 | F1 SUP / CON / NEI |
|---|---|---|---|
| 1 | 0.840 | 0.836 | 0.855 / 0.822 / 0.831 |
| 2 | 0.818 | 0.816 | 0.824 / 0.805 / 0.818 |
| **3 (kept)** | **0.872** | **0.866** | **0.877 / 0.835 / 0.886** |
| 4 | 0.861 | 0.855 | 0.868 / 0.821 / 0.876 |
| 5 | 0.866 | 0.861 | 0.870 / 0.831 / 0.881 |

Training loss fell from 1.43 to ≈ 0.01–0.04 by epoch 5 (memorising 1,049 examples) while
validation stayed at 0.82–0.87.

## Results — OUR validation split (not held-out; epoch chosen on it)

### A. Label prediction with GOLD evidence (187 pairs, same inputs for every row)
| Model | Accuracy | Macro-F1 | Macro-F1 w/o NEI | F1 SUP / CON / NEI |
|---|---|---|---|---|
| Majority (always SUPPORTS) — Phase 3 | 0.422 | 0.198 | 0.297 | 0.594 / 0.000 / 0.000 |
| TF-IDF + logistic regression — Phase 3 | 0.540 | 0.504 | 0.435 | 0.500 / 0.369 / 0.642 |
| NLI-transfer (checkpoint, no SciFact training) | 0.642 | 0.641 | 0.621 | 0.509 / 0.732 / 0.680 |
| **Fine-tuned label predictor** | **0.872** | **0.866** | **0.856** | **0.877 / 0.835 / 0.886** |

Fine-tuned confusion (rows true S, C, N; columns predicted S, C, N):
`[[68, 8, 3], [0, 33, 2], [8, 3, 62]]`.

### B. Label prediction with SELECTED evidence (Phase 4 selector, threshold 0.15; same 187 pairs)
| Model | Accuracy | Macro-F1 | Macro-F1 w/o NEI | F1 SUP / CON / NEI |
|---|---|---|---|---|
| NLI-transfer | 0.695 | 0.696 | 0.678 | 0.591 / 0.765 / 0.733 |
| **Fine-tuned** | **0.802** | **0.799** | **0.799** | **0.813 / 0.784 / 0.800** |

69 of 187 pairs got no selected sentence → NEI without a model call (57 of them truly NEI).

### C. Full pipeline on the cited abstracts — official SciFact metrics (F1)
| Pipeline | abstract label-only | abstract rationalized | sentence selection | sentence label |
|---|---|---|---|---|
| TF-IDF selector + TF-IDF labels — Phase 3 | 0.400 | 0.314 | 0.319 | 0.199 |
| Neural selector + NLI-transfer | 0.656 | 0.612 | 0.531 | 0.503 |
| **Neural selector + fine-tuned** | **0.804** | **0.732** | **0.610** | **0.573** |
(abstract rationalized, fine-tuned: P 0.745, R 0.719.)

### Attribution (D-022)
NLI-transfer vs fine-tuned share the same starting weights, the same head, inputs,
tokenizer and decision rule — so their difference (gold mode 0.641 → 0.866) is the effect
of SciFact fine-tuning **plus** choosing the best of 5 epochs on this same split (some
optimism). Pipeline rows B/C share the same selector. Versus Phase 3, *both* stages changed.

## What D-030 measured (gold vs selected evidence)
Fine-tuned macro-F1 drops 0.866 → 0.799 with selected evidence. Breaking it down:
- 12 true SUPPORTS/CONTRADICTS pairs got **no** selected sentence → forced NEI.
- On the 118 pairs that got a selection: 105 correct with gold → 93 with selected.
- **Longer selected evidence did not hurt:** accuracy by number of selected sentences
  1 / 2 / 3 = 0.73 / 0.79 / 0.85. The length mismatch feared in P-10 is not visible.
- **The real weakness is "hard NEI":** of 16 truly-NEI pairs where the selector did pick
  sentences, the label predictor called **13** SUPPORTS or CONTRADICTS. It was trained only
  on NEI with *random* sentences (easy), never on plausible-but-insufficient ones.
  → raised as **P-12** (no change made; needs a team decision).
Small counts: these are indications, not established effects.

## Neutral vs NEI (required discussion)
The untrained NLI model answers "neutral" for most supporting evidence (it got only 27 of
79 SUPPORTS right; 48 became NEI): NLI "entailment" demands strict logical implication,
while scientific support is often indirect (a reported effect size, a population detail).
Fine-tuning taught the model SciFact's looser notion of support (68/79). The reverse also
holds: NLI "neutral" includes merely topical sentences, while SciFact NEI is about whether
the abstract establishes the claim — the hard-NEI errors above sit exactly on this border.

## Addendum — P-12 hard-NEI run (D-035, D-036)
The team chose one extra label run. Only the NEI training evidence changed: the claim's most
similar sentences (BM25) of each NEI abstract instead of random ones (train split only). Keep
rule fixed before the run: replace the model only if pipeline abstract-rationalized F1 > 0.732.

| Validation (same 187 pairs, same selector) | Current (random NEI) | Hard NEI |
|---|---|---|
| Gold evidence macro-F1 | **0.866** | 0.818 |
| Selected evidence macro-F1 | **0.799** | 0.776 |
| Pipeline abstract-rationalized F1 | **0.732** | 0.707 |
| Hard-NEI cases wrongly given a verdict (of 16) | 13 | **10** |
| Real SUPPORTS/CONTRADICTS called NEI (selected / gold) | **5 / 5** | 11 / 20 |

**Result: the current model stays.** Hard-NEI training fixed 3 hard cases but made the model
over-cautious, rejecting real evidence. Hard NEI remains a stated limitation.

## Problems recorded (not hidden)
1. **Memory near the limit:** peak 3,662 MiB during validation (batches of 32 long inputs),
   24 MiB under D-003's 3,686 MiB. Training batches peaked lower. Recommendation for any
   future run: evaluation batch 16. No failure occurred.
2. **Memorisation:** training loss ≈ 0 by epoch 5; validation flat — best epoch kept.
3. **Over-confidence:** a synthetic example scored 1.00 / 0.00 / 0.00. Probabilities are
   not calibrated (stated limitation).
4. **Hard NEI** (above, P-12).
5. **Optimism:** epoch chosen on validation; dev used once in Phase 7.
6. Class imbalance did not need weights: CONTRADICTS (smallest class) has the highest
   recall (0.943); its weakness is precision (0.750), which weighting would worsen.
7. **The Phase 4 commit is incomplete (D-033).** An unanchored `.gitignore` rule `models/`
   hid the code folder `vericite/models/`, so commit `0782156` lacks the model code. Fixed
   by anchoring the rule; `tests/test_repo_hygiene.py` now guards it; the next commit adds
   the files. Nothing was lost.

## Artifacts (outside Git)
| Path | Size |
|---|---|
| `checkpoints/finetuned/phase5_label_predictor_seed42/` (+ `vericite_label.json`: mapping, epoch 3, seed, pretrained revision) | 746,064,610 B (712 MiB) |
| `reports/generated/experiments/phase5_label_predictor_seed42/` (config, train log, metrics, gold-mode predictions) | small |
| `reports/generated/experiments/phase5_label_evaluation_seed42/` (both modes, both models, pipeline, per-pair predictions) | small |

## Tests (100 total, CPU)
`tests/test_label_model.py` (17): mapping is one-to-one over exactly three labels; matches
the pretrained NLI order; swapped order rejected; real downloaded config checked;
evidence-then-claim input; truncation keeps the claim; empty evidence and > 3 sentences
rejected; training-data checks (empty, 4-sentence NEI, unknown label); probabilities 3
columns summing to 1; pretrained head kept and renamed, fp32; training steps on the
fixture; validation with official label metrics; checkpoint reload identical with exactly
the three labels; no-selection ⇒ NEI without calling the model; gold/selected modes keep
pairs aligned; pipeline rows omit NEI and use official labels; NLI-transfer inference
leaves weights unchanged. Shared tiny-model helpers moved to `tests/conftest.py`.
`tests/test_repo_hygiene.py` (2): no source/test/config/doc file is git-ignored; weights,
data, reports, `.venv`, `.env` stay ignored.

## Acceptance checks
| Check | Result |
|---|---|
| Training and validation run on a tiny fixture | ✔ |
| Real checkpoint reloads, exactly three labels | ✔ reload reproduces all 187 predictions; `id2label` = the canonical three |
| Macro-F1 and per-class F1 by validated metric code | ✔ `label_metrics` (matched official script, Phase 3) |
| No dev-split examples used | ✔ |
| Label mapping covered by tests | ✔ 4 tests |
| Nothing blocked; no invented results | ✔ every number from the logs above |

## Changed files
New: `vericite/models/label.py`, `vericite/train_label.py`, `vericite/label_experiment.py`,
`vericite/training_utils.py`, `vericite/evaluation/label_inputs.py`,
`configs/label_predictor.json`, `tests/test_label_model.py`, `tests/conftest.py`,
`tests/test_repo_hygiene.py`, `docs/PHASE_REPORTS/PHASE_05.md`; and, newly visible to Git,
`vericite/models/__init__.py`, `pretrained.py`, `rationale.py` (Phase 4 code, D-033).
Modified: `.gitignore` (anchored rules, D-033), `vericite/labels.py` (canonical mapping), `vericite/__main__.py` (`smoke-label`,
`train-label`, `evaluate-label`), `vericite/train_rationale.py` (shared helpers;
`logits_fn`), `vericite/baseline_experiment.py` (shared gold inputs; outputs identical,
run 47), `tests/test_rationale_model.py` (shared helpers), `README.md`, `CLAUDE.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (D-031, D-032, P-12), `docs/TEST_LOG.md`,
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **Why two models instead of one?** The selector narrows a 5–25 sentence abstract to
   ≤ 3 relevant sentences; the label predictor judges only those. Each job is simpler, the
   input stays short, and the verdict comes with checkable evidence.
2. **How do you know SUPPORTS and CONTRADICTS can't be swapped?** One canonical mapping,
   equal to the pretrained head's order; loading any checkpoint with another order raises
   an error; four tests cover it, including the real downloaded config.
3. **Why didn't you use class weights?** The imbalance is mild (1.7:1) and validation
   showed the smallest class, CONTRADICTS, already has the highest recall (0.94); its
   problem is false alarms, which weighting would increase.
4. **Why is the score lower with selected evidence?** 12 supported/contradicted
   abstracts got no selected sentence, and on NEI abstracts the selector sometimes picks
   plausible sentences that fool the judge (13 of 16). More sentences did not hurt.
5. **How much of the improvement is due to fine-tuning?** The NLI-transfer baseline uses
   the same weights, head, inputs and rules without SciFact training: 0.641 → 0.866 macro-F1.
   Part of the gap is optimism from choosing the epoch on the same validation data.

## Suggested commit message (not committed)
```
Add Phase 5 label predictor and two-stage pipeline evaluation

Canonical label mapping tied to the pretrained NLI head, label predictor
(kept 3-way head, plain cross-entropy), one 5-epoch run (best epoch 3,
gold-evidence macro-F1 0.866), evaluation in two separate modes (gold vs
selected evidence) against NLI-transfer, and the full pipeline with official
metrics (abstract rationalized F1 0.732 vs TF-IDF 0.314). 19 new tests
(D-031, D-032). Fix .gitignore that hid vericite/models/ and add the
missing Phase 4 model code (D-033).
```
