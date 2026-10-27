# Phase 4 — Compute gate and rationale selector

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
Phase 3 `APPROVED` (D-023). Compute mode A (laptop only) with the D-003 gate, moved
to Phase 4 by D-019, fallback rule D-022. Processed data matched run 26. Laptop on AC
power; 2.8 GB system RAM free; GPU idle. Passed.

Mid-phase the team asked about free online GPUs; decided **D-025**: run the laptop
gate first. Kaggle/Colab were not used.

## The model, as if explaining to a classmate
Think of a careful reader who is handed one claim and **one sentence** from a paper's
abstract and asked: "Is this sentence the evidence for that claim — yes or no, and how
sure are you?" That is the whole job of the rationale selector.

- We start from a DeBERTa-v3-base model that has already learned general English
  reasoning (does sentence A support, contradict, or say nothing about sentence B?)
  from 764k examples (the D-021 checkpoint).
- We cut off its old 3-way answer layer and attach **one new output** that starts with
  random values. Its single number, squashed between 0 and 1 by a sigmoid, is the
  "evidence score".
- We show it 6,733 SciFact training pairs whose correct answer is known. For each
  batch it guesses, we measure how wrong it was (binary cross-entropy), and nudge its
  86 million trainable weights to be less wrong. Because only 1 in 8 sentences is real
  evidence, missing a real one costs ~7× more than a false alarm.
- After each pass over the data we test it on 163 **validation** claims it never
  trained on, pick the best score cut-off (threshold), and keep the version that
  scores best.
- At use time it scores every sentence of an abstract, keeps those above the threshold,
  and returns **at most the three best**.

## Contract (as built)
| Item | Value |
|---|---|
| Input | one claim + one abstract sentence, text `[CLS] sentence [SEP] claim [SEP]` (D-021 premise/hypothesis order) |
| Tokenizer | `DebertaV2Tokenizer` (fast, SentencePiece vocabulary 128,100), max length **256** (D-022), truncation `only_first` = cut the sentence, never the claim; truncates 2/6,733 train, 0/1,693 validation inputs |
| Model input shape | `input_ids`, `attention_mask`, `token_type_ids`: (batch, ≤ 256), padded per batch |
| Output shape | logits (batch, 1) → squeezed to (batch,); probability = sigmoid(logit) ∈ [0, 1] |
| Prediction | per abstract: sentences with probability ≥ threshold, best first, **at most 3** |
| Backbone | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` @ `6f5cf0a`, loaded in fp32 |
| Pretrained vs new | pretrained: embeddings (frozen), 12 encoder layers, pooler; **newly initialised: `classifier.weight`, `classifier.bias` only** (confirmed by the load report and a test) |
| Loss | `BCEWithLogitsLoss(pos_weight = 7.1810)` = 5,910 negatives / 823 positives in `train_rationale.jsonl` (D-024) |

## Compute gate (D-003, D-026)
| Configuration | Peak GPU memory | s / step | Projected 3 epochs | Result |
|---|---|---|---|---|
| fp32, frozen embeddings, **no** gradient checkpointing | 4,374 MiB (above the 4,095 MiB card; Windows spilled into shared RAM) | 0.907 | 21.2 min | **FAIL** (memory) |
| fp32, frozen embeddings, **gradient checkpointing** | 2,532 MiB | 0.632 | 13.9 min | **PASS** |

Gradient checkpointing recomputes intermediate values in the backward pass instead of
storing them: less memory, same maths. Mixed precision was not used, so no stability
test was needed (D-026). Usable GPU memory is ~3.2 GB, not 4 GB.

## Hyper-parameters actually used (`configs/rationale_selector.json`)
seed 42 · max length 256 · fp32 · embeddings frozen (98,382,336 weights) · trainable
86,040,577 of 184,422,913 · gradient checkpointing on · batch 8, gradient accumulation 2
(effective 16) · AdamW, learning rate 2e-5, weight decay 0.01 · linear schedule with
10 % warm-up · gradient clipping 1.0 · 3 epochs, 421 optimiser steps each · evaluation
batch 32 · threshold grid 0.05–0.95 step 0.05 (same code as the Phase 3 baseline).

## Runs, in order
1. CPU unit tests on a tiny random DeBERTa (11 tests).
2. Gate ×2 (above). No weights kept.
3. Smoke test on real data (8 steps, 10 validation claims): losses 1.51 → 0.98, all
   finite; save → reload gave identical scores; checkpoint deleted. No accuracy claimed.
4. **One** training run (`python -m vericite train-rationale`), seed 42. No other seeds
   or runs.

## Actual results — OUR validation split (163 claims, 1,693 sentences; not held-out)
| Epoch | Threshold | Precision | Recall | F1 | Elapsed |
|---|---|---|---|---|---|
| **1 (kept)** | **0.15** | **0.578** | **0.663** | **0.618** | 5.0 min |
| 2 | 0.10 | 0.534 | 0.708 | 0.609 | 10.0 min |
| 3 | 0.05 | 0.568 | 0.624 | 0.594 | 15.0 min |

**Compared with the Phase 3 TF-IDF baseline on the same split and the same threshold
procedure: F1 0.618 vs 0.360, precision 0.578 vs 0.282, recall 0.663 vs 0.495.** The
neural selector is clearly better. Both numbers are optimistic in the same way (the
threshold, and here also the epoch, were chosen on this split); the unbiased number
comes once from the held-out dev split in Phase 7.

Training time 15.0 min (3 epochs incl. validation and saving). Peak GPU memory during
training 3,482 MiB — higher than the gate's 2,532 MiB because validation uses batches
of 32 and saving runs alongside; still under the 3,686 MiB limit. GPU reached ~88 °C.

Threshold sweep figure: `reports/generated/figures/threshold_sweep.png` (+ `.svg`, and
`.csv` with all 19 rows). Recall falls and precision rises as the threshold grows;
F1 peaks at 0.15 and is fairly flat between 0.05 and 0.25 (0.599–0.618).

Selected sentences per abstract (validation, 118 abstracts with ≥ 1 selection):
1 → 44, 2 → 34, 3 → 40.

## Things to know (honest notes)
1. **Overfitting after epoch 1.** F1 fell in epochs 2–3 while training loss kept
   falling, so the model began memorising. Keeping the best validation epoch handled
   it. The learning-rate schedule was set for 3 epochs, so the kept model stopped
   mid-schedule. Trying fewer epochs would be a new run and is **not** done without
   the team's decision.
2. **Selection on validation.** Both threshold and epoch were picked on validation —
   allowed by the rules, but it makes the 0.618 slightly optimistic.
3. **Selected evidence is longer than gold evidence.** The selector returns 2–3
   sentences for 63 % of abstracts, while gold evidence is 1 sentence 93 % of the time.
   The label predictor will therefore see longer evidence in use than its SUPPORTS /
   CONTRADICTS training examples, and D-015 matched NEI lengths to gold lengths. This
   is the D-015 follow-up check; raised as **P-10** for Phase 5.
4. **Tokenizer saved as `tokenizer.json` only** (no `spm.model` copy) in the fine-tuned
   folder; reloading it was tested and gives identical scores.
5. GPU training is not guaranteed bit-identical on a re-run (CUDA kernels); **inference
   is**: reloaded scores matched the training-time scores to 0.0 difference, twice.

## Artifacts (outside Git)
| Path | Size |
|---|---|
| `checkpoints/finetuned/phase4_rationale_selector_seed42/` (model.safetensors 737,716,196 B, tokenizer.json 8,340,125 B, configs, `vericite_selector.json` with threshold 0.15) | 746,058,284 B (712 MiB) |
| `checkpoints/pretrained/DeBERTa-v3-base-mnli-fever-anli@6f5cf0a/` (read-only) | ~380 MB |
| `reports/generated/experiments/phase4_rationale_selector_seed42/` (config, train_log, metrics, validation probabilities and predictions) | ~182 KB |
| `reports/generated/figures/threshold_sweep.{png,svg,csv}` | 106 KB / 65 KB / 0.5 KB |

## Tests (77 total, CPU)
`tests/test_rationale_model.py` (11): input order; truncation keeps the claim; output
shape (batch,) and range [0, 1]; positive weight; training steps change weights with
finite loss; validation evaluation with the official metric; at most three, best
first, none above an impossible threshold; reproducible scores; save → reload gives
identical scores; only the classifier is newly initialised and weights are fp32;
refusal to write into `checkpoints/pretrained/`.

## Acceptance checks
| Check | Result |
|---|---|
| Training and validation scripts run on a tiny fixture | ✔ tiny-model tests + real-data smoke test |
| Real checkpoint saved and reloadable | ✔ reload reproduces scores (diff 0.0) and F1 0.6175 |
| Validation P/R/F1 by Phase 3 metric code | ✔ `rationale_selection_metrics` |
| Threshold and checkpoint selection on validation only | ✔ dev split never opened |
| ≤ 3 sentences, reproducible scores | ✔ max 3 per abstract; identical scores across runs |
| No fabricated scores; T4 claims | ✔ all numbers from logs; no T4 run took place |

## Changed files
New: `vericite/models/__init__.py`, `pretrained.py`, `rationale.py`;
`vericite/train_rationale.py`; `vericite/evaluation/rationale_threshold.py`;
`configs/rationale_selector.json`; `scripts/plot_threshold_sweep.py`;
`tests/test_rationale_model.py`; `docs/PHASE_REPORTS/PHASE_04.md`.
Modified: `vericite/__main__.py` (`gate`, `smoke-rationale`, `train-rationale`),
`vericite/baselines.py` and `vericite/baseline_experiment.py` (shared helpers moved
out; outputs byte-identical, run 35), `requirements.txt` (torch, transformers,
sentencepiece), `requirements-dev.txt` (matplotlib), `README.md`, `CLAUDE.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (D-024–D-027, P-10), `docs/TEST_LOG.md`,
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **Why weight the positive class by about 7?** Only 823 of 6,733 sentences are
   evidence. Unweighted, the model scores well by saying "not evidence" to almost
   everything. Weighting each positive by #negatives/#positives makes both classes
   count equally in the loss. The weight came from training data only.
2. **Which parts of the model were trained from scratch?** Only the final output
   layer (768 weights + 1 bias). The encoder and pooler came from the NLI checkpoint and
   were fine-tuned; the word embeddings were frozen.
3. **Why did you keep epoch 1, not epoch 3?** Validation F1 was highest after epoch 1
   (0.618) and dropped afterwards while training loss kept falling — a sign of
   overfitting. Keeping the best validation epoch is a standard guard.
4. **Your first gate failed. Why was it acceptable to continue?** It failed on memory,
   not on the model. Gradient checkpointing reduces memory by recomputing values
   instead of storing them; the maths and the model are unchanged, so it is not a
   design change. It was in the approved plan and was re-measured before training.
5. **Is 0.618 the model's true quality?** It's an optimistic estimate: the threshold
   and epoch were chosen on the same validation data. The honest estimate comes from
   the held-out dev split, used once at the end with everything frozen.

## Suggested commit message (not committed)
```
Add Phase 4 rationale selector (DeBERTa-v3 NLI checkpoint, laptop GPU)

Pinned read-only pretrained checkpoint, single-logit selector with weighted
BCE, gate (pass with gradient checkpointing: 2.5 GB, ~14 min), smoke test,
one training run (best epoch 1, validation F1 0.618 vs TF-IDF 0.360),
reload-verified checkpoint outside Git, threshold-sweep figure, 11 new
tests (D-024..D-027).
```
