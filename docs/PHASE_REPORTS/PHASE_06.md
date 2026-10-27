# Phase 6 — The two-model pipeline, validated (open retrieval + HealthVer dev)

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
Phase 5 `APPROVED` (D-034). **Both checkpoints reloaded and reproduced their records**:
selector scores max difference 0.0, F1 0.6175, threshold 0.15; label predictor reproduced
all 187 recorded predictions with the canonical labels. Processed data and all four raw
downloads checksum-verified. Passed.

Plan changes (D-037): this team prompt is "connect and validate the pipeline", so the demo
commands move to **Phase 7** and the final held-out evaluation to **Phase 8**. HealthVer is
evaluated on its **dev** split now; **HealthVer test stays locked** for Phase 8, like the
official SciFact dev split (still unopened).

## The pipeline (`vericite/pipeline.py`, `VeriCitePipeline.verify`)
Plain Python, no framework; deterministic (eval mode, no sampling).
1. Input: a claim and the abstract's sentences (SciFact: as supplied; other text:
   `vericite/text.py` sentence splitter). Malformed input → `ValueError`.
2. The rationale selector scores every sentence.
3. Keep sentences with score ≥ **0.15** (the validation-tuned threshold), best 3 at most.
4. None kept → **NEI**, reason `no_evidence_selected`, no evidence, no probabilities, and
   the label predictor is not called.
5. Otherwise the label predictor reads the kept sentences in reading order.
6. Output: label, reason, probabilities (SUPPORTS / NEI / CONTRADICTS), evidence sentence
   IDs, evidence text, selector scores. Missing checkpoints → `PipelineLoadError` naming
   which model.

## Worked example (ACTUAL run, our validation split: claim 242, abstract 2212067)
Claim: *"Cellular clocks are not predictive of mitosis timing in NIH 3T3 cells."*

| # | Selector score | Sentence (start) |
|---|---|---|
| 0 | 0.013 | Circadian cycles and cell cycles are two fundamental periodic processes… |
| 1 | 0.013 | Consequently, coupling between such cycles can lead to synchronization. |
| 2 | 0.013 | Here, we estimated the mutual interactions between the two oscillators… |
| **3** | **0.953 ← kept** | …both oscillators tick in a 1:1 mode-locked state, with cell div[ision]… |
| 4 | 0.013 | In principle, such synchrony may be caused by either unidirectional… |
| **5** | **0.823 ← kept** | …our data combined with stochastic modeling unambiguously show that the rev[erse]… |
| 6 | 0.018 | Moreover, temperature, genetic, and pharmacological perturbations… |
| 7 | 0.014 | These findings have implications for circadian function… |

Two sentences pass 0.15 → the label predictor reads sentences 3 + 5 + the claim →
**CONTRADICTS** (P = 0.9986; SUPPORTS 0.0008, NEI 0.0006). Gold label: CONTRADICTS. The
abstract shows the clocks are locked to cell division — the opposite of "not predictive".
The result is identical to the recorded prediction.

## Results (validation / HealthVer DEV — none of these is a held-out test result)
Run: `python -m vericite evaluate-pipeline` (3 min 23 s, RTX 3050). Training seeds of both
models 42; inference has no randomness. Checkpoint, data and code fingerprints in
`reports/generated/experiments/phase6_pipeline_evaluation/config.json` and TEST_LOG run 70.

### A. SciFact validation, oracle (each claim's cited abstracts; 187 pairs)
| Official metric | P | R | F1 |
|---|---|---|---|
| abstract label-only | 0.818 | 0.789 | 0.804 |
| **abstract rationalized** | 0.745 | 0.719 | **0.732** |
| sentence selection | — | — | 0.610 |
| sentence label | — | — | 0.573 |
Stage: rationale selection P 0.578 / R 0.663 / F1 0.618. Label per (claim, abstract):
accuracy 0.802, macro-F1 0.799 (F1 SUP 0.813, CON 0.784, NEI 0.800). 69 pairs no evidence
selected. **Identical to Phase 5 on all 12 official metrics** — the pipeline module and the
Phase 5 evaluation code agree.

### B. SciFact validation, open retrieval (BM25 top-3 over all 5,183 abstracts; 489 pairs)
| Official metric | P | R | F1 |
|---|---|---|---|
| abstract label-only | 0.425 | 0.649 | 0.514 |
| **abstract rationalized** | 0.402 | 0.614 | **0.486** |
| sentence selection | — | — | 0.417 |
| sentence label | — | — | 0.387 |
Retrieval hit_one@3 0.914, hit_all@3 0.902 (official definition). Rationale selection
F1 0.422 (P 0.331, R 0.579). Label per retrieved pair: accuracy 0.769, macro-F1 0.654;
confusion (rows true S, C, N): `[[48, 6, 9], [1, 26, 4], [64, 29, 302]]` — 93 of 395
not-evidence abstracts wrongly got a verdict. 302 pairs no evidence selected.

### C1. HealthVer dev, given evidence (label predictor on the whole snippet; 1,917 pairs)
| Model (all trained on SciFact only) | Accuracy | Macro-F1 | F1 SUP / CON / NEI |
|---|---|---|---|
| Majority (always SUPPORTS) | 0.278 | 0.145 | 0.435 / 0.000 / 0.000 |
| TF-IDF + logistic regression | 0.382 | 0.355 | 0.263 / 0.313 / 0.489 |
| NLI-transfer (no SciFact training) | 0.592 | 0.480 | 0.346 / 0.385 / 0.710 |
| **Fine-tuned label predictor** | **0.623** | **0.574** | **0.537 / 0.476 / 0.710** |
Fine-tuned confusion (rows true S, C, N): `[[279, 47, 207], [58, 157, 176], [170, 65, 758]]`.
True labels: SUPPORTS 533, CONTRADICTS 391, NEI 993.

### C2. HealthVer dev, full pipeline (snippet → sentences → selector → label; 1,917 pairs)
Accuracy 0.595, macro-F1 **0.456** (F1 SUP 0.396, CON 0.255, NEI 0.716). The selector
selected **no** sentence for **1,588** of 1,917 snippets → NEI. Snippets split into
1 / 2 / 3 / 4 / 6 / 7 sentences: 1,410 / 344 / 117 / 23 / 4 / 19.

## What the results say
- **Oracle → open retrieval** (0.732 → 0.486): recall holds up (0.719 → 0.614), precision
  falls (0.745 → 0.402). The cost is verdicts on retrieved abstracts the claim never cited.
- **SciFact → HealthVer** (gold evidence 0.866 → given evidence 0.574): a large domain gap
  (COVID-era health claims, different annotation style), yet the fine-tuned model still
  beats every baseline including NLI-transfer.
- **The selector is the cross-domain bottleneck:** HealthVer snippets already *are*
  evidence, but the SciFact-tuned selector at 0.15 rejects 83 % of them, so the full
  pipeline (0.456) scores below the label predictor alone (0.574). The threshold was tuned
  on SciFact abstracts, where most sentences are not evidence.

## Limitations
Abstracts only; biomedical training data; uncalibrated probabilities (0.9986 above is not
a 99.86 % chance); single seed; thresholds and epochs chosen on the same validation split
(optimistic for A/B); HealthVer snippets are not abstracts, and the sentence splitter is
simple; HealthVer dev results are cross-domain *development* numbers, not the final test.

## Required vs optional (task 9)
Done (core): pipeline module, oracle and BM25 settings, HealthVer cross-domain, stage and
official metrics, tests. Not added (optional): other retrieval depths, threshold re-tuning
for HealthVer (would need a decision and must not use HealthVer test), extra seeds.

## Tests (118 total, CPU)
`tests/test_pipeline.py` (14): no evidence → NEI with `no_evidence_selected` and no
label-model call (call counter); one-sentence abstract → one evidence sentence; ≤ 3 evidence
sentences in reading order; determinism; 7 malformed-input cases; missing selector and
missing label checkpoints → named `PipelineLoadError`; save → reload identical.
`tests/test_text.py` (4): sentence ends, abbreviations/initials, decimals, whitespace.

## Acceptance checks
| Check | Result |
|---|---|
| End-to-end local example returns a valid label and evidence | ✔ worked example above (CONTRADICTS, sentences 3 and 5) |
| All tests pass | ✔ 118 passed |
| Reproducible from recorded commands/config | ✔ second run byte-identical (`metrics.json`, `predictions.jsonl`) |
| Validation / HealthVer clearly labelled, not hidden-test | ✔ every setting named; notes in metrics.json |
| Unavailable cross-domain result marked NOT RUN | n/a — HealthVer dev available and run; HealthVer test deliberately locked (D-037) |

## Changed files
New: `vericite/pipeline.py`, `vericite/pipeline_experiment.py`, `vericite/text.py`,
`tests/test_pipeline.py`, `tests/test_text.py`, `docs/PHASE_REPORTS/PHASE_06.md`.
Modified: `vericite/__main__.py` (`evaluate-pipeline`), `README.md`, `CLAUDE.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (D-037, D-038), `docs/TEST_LOG.md`,
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **What happens when the selector finds no evidence?** The pipeline answers NEI with
   reason `no_evidence_selected`, returns no evidence and no probabilities, and never calls
   the label predictor — it does not invent evidence. A test proves the predictor is not called.
2. **Why is open retrieval so much worse than the oracle setting?** BM25 brings in abstracts
   the claim never cited; the pipeline sometimes gives them a verdict (93 of 395), which costs
   precision (0.745 → 0.402) even though recall stays reasonable.
3. **Why does the full pipeline do worse on HealthVer than the label predictor alone?**
   The selector's 0.15 threshold was tuned on SciFact abstracts; HealthVer snippets are
   already evidence, and the selector rejects 83 % of them, turning them into NEI.
4. **Are the HealthVer numbers your final cross-domain result?** No — they are on HealthVer
   *dev*. HealthVer *test* is locked and will be used once in the final phase, like SciFact dev.
5. **How do you know the pipeline module is correct?** Its oracle setting reproduces all 12
   official Phase 5 pipeline metrics exactly, a second run is byte-identical, and 18 tests
   cover its edge cases.

## Suggested commit message (not committed)
```
Add Phase 6 two-model pipeline and its validation

VeriCitePipeline composes selector and label predictor (NEI with
no_evidence_selected when nothing passes the threshold; named load errors),
a simple sentence splitter, and evaluate-pipeline: SciFact validation oracle
(reproduces Phase 5: rationalized F1 0.732) and BM25 top-3 open retrieval
(0.486), HealthVer dev given evidence (macro-F1 0.574) and full pipeline
(0.456). Byte-identical re-run; 18 new tests (D-037, D-038).
```
