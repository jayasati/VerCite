# Phase 6 — Approval review

*Prepared 2026-10-27 at the team's request, from the actual repository (commit `ddc09b8`).
Phase 6 status is unchanged: **COMPLETED_WAITING_FOR_APPROVAL**. No code was modified for
this review. Every number below was produced by a command shown here or recorded in
`docs/TEST_LOG.md`.*

> Note on process: after an earlier "Phase 6 approved" message, Claude Code had marked
> Phase 6 approved (D-039) and drafted a Phase 7 product spec. When the team asked for this
> review instead, both were undone: the state is back to COMPLETED_WAITING_FOR_APPROVAL,
> D-039 is removed, and the draft spec was moved out of the repository (kept in Claude
> Code's scratch folder for Phase 7).

---

## 1. Phase 6 objectives and acceptance criteria (from the team's Phase 6 prompt)

**Goal:** connect the two models into one local, deterministic verification pipeline and
evaluate it on validation data before the final held-out evaluation.

**Pipeline required:** (1) receive claim + cited abstract; (2) use supplied sentences or a
sentence splitter; (3) score each sentence with the selector; (4) keep sentences above the
validation-tuned threshold, max 3; (5) none pass → NEI with `no_evidence_selected`, no
invented evidence; (6) else label predictor on claim + selected evidence; (7) return label,
probabilities, evidence text and evidence sentence IDs.

**Tasks:** small module without frameworks · two labelled modes, oracle and BM25 · validation
split only, official SciFact dev locked · two-stage pipeline + HealthVer cross-domain ·
predicted-evidence vs gold-evidence kept separate · official F1 + stage metrics, per-class
and confusion matrices · record checkpoints, data version, code version, seeds, config,
commands · deterministic tests (no evidence, one sentence, three sentences, malformed input,
model-loading failure) · optional experiments only if time allows.

**Acceptance:** local end-to-end example returns a valid label and evidence; all tests pass;
outputs reproducible from recorded commands/config; validation and HealthVer clearly
labelled, not presented as hidden-test results; unavailable cross-domain results marked
NOT RUN.

## 2. Commit `ddc09b8`

`ddc09b8cc4f62ca34f5400570792425615ab95b9` — "Add Phase 6 two-model pipeline and its
validation" — 2026-10-27 17:14 (+05:30) — 15 files, +764 / −96.
The current working tree's code, tests and configs are **identical** to this commit
(`git diff --stat ddc09b8 -- vericite tests configs` is empty).

## 3. Files

| File | New/changed | Purpose |
|---|---|---|
| `vericite/pipeline.py` | new (89 lines) | `VeriCitePipeline`: composes the two models; `verify()`; result dataclasses; `PipelineLoadError` |
| `vericite/pipeline_experiment.py` | new (188) | `python -m vericite evaluate-pipeline`: settings A, B, C1, C2; writes metrics, predictions, config |
| `vericite/text.py` | new (32) | rule-based sentence splitter for text that is not pre-split (HealthVer) |
| `tests/test_pipeline.py` | new (99) | 14 pipeline tests on tiny offline models |
| `tests/test_text.py` | new (20) | 4 splitter tests |
| `vericite/__main__.py` | changed (+3) | adds the `evaluate-pipeline` command |
| `docs/PHASE_REPORTS/PHASE_06.md` | new | phase report |
| `docs/DECISIONS.md` | changed | D-037 (re-sequencing; HealthVer dev now, test locked), D-038 (pipeline contract, settings) |
| `README.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/TEST_LOG.md`, `docs/PROJECT_STATE.*`, `docs/NEXT_PHASE_PROMPT.md` | changed | documentation and state |

Models used (not in Git by design, D-002/D-021): selector
`checkpoints/finetuned/phase4_rationale_selector_seed42/` (`model.safetensors` SHA-256
`c6472ba0bd701a91d1fdc2d87de9854127b9f2eebb4d4714c1bd2ea4d6b0cbb3`) and label predictor
`checkpoints/finetuned/phase5_label_predictor_seed42/` (`174a806c51ef5dc907744ebf84e845fa04ace6e2a53f766bae243b051f7c176f`).

## 4. What was built, in simple language

Think of two specialists working in sequence:

1. **The highlighter (rationale selector, Phase 4).** It reads the claim and *one*
   abstract sentence at a time and gives a score from 0 to 1: "how likely is this sentence
   the evidence?". It never decides true or false.
2. **The rule in between.** Keep the sentences scoring at least **0.15**, and at most the
   best **three**. If none qualify, stop: the answer is **NEI** with the reason
   `no_evidence_selected`. No evidence is invented and the second model is not even called.
3. **The judge (label predictor, Phase 5).** It reads the claim plus only the kept
   sentences (in the order they appear in the abstract) and answers **SUPPORTS**,
   **CONTRADICTS** or **NEI**, with a score for each.

`VeriCitePipeline.verify(claim, sentences)` does exactly this and returns the label, the
reason, the three scores, and the kept sentences with their positions and selector scores.
It rejects bad input (empty claim, empty or non-text sentences) with an error, and
`VeriCitePipeline.load(...)` reports a missing model by name.

Phase 6 then measured this pipeline in four labelled settings: the claim's cited abstracts
(A), abstracts found by BM25 search (B), and HealthVer dev with given evidence (C1) or
through the full pipeline (C2).

## 5. Tests actually performed (commands and outputs from this review)

| Command (repo root) | Output |
|---|---|
| `CUDA_VISIBLE_DEVICES="" python -B -m pytest -q -p no:warnings` | `118 passed in 11.32s` |
| `... pytest -v tests/test_pipeline.py tests/test_text.py` | `18 passed in 8.63s` — names below |
| `python -B -m vericite evaluate-pipeline` (re-run from committed code) | `real 3m27.004s`; then `sha256sum -c`: `metrics.json: OK`, `predictions.jsonl: OK` against the values recorded in Phase 6 (TEST_LOG run 71) |
| fresh-process smoke test, GPU and CPU (`PYTHONPATH=. python -B smoke_pipeline.py cuda/cpu`) | see §6–7 |
| corrupted-checkpoint probe (4 KB random `model.safetensors`) | **not wrapped**: raw `SafetensorError` — see §9 |

Phase 6 tests (all PASSED):
`test_no_evidence_selected_returns_nei_without_calling_the_label_predictor` ·
`test_one_sentence_abstract_gives_one_evidence_sentence` ·
`test_at_most_three_evidence_sentences_in_reading_order` · `test_results_are_deterministic` ·
`test_malformed_input_is_rejected` ×7 (empty claim, blank claim, `None` claim, empty list,
a string instead of a list, an empty sentence, a non-string sentence) ·
`test_missing_checkpoint_raises_a_clear_load_error` · `test_missing_label_checkpoint_is_named` ·
`test_saved_pipeline_reloads_with_identical_results` · 4 splitter tests (sentence ends,
abbreviations/initials, decimals, whitespace).

Earlier Phase 6 runs (TEST_LOG 68–73): both checkpoints reloaded and reproduced their
Phase 4/5 records; first `evaluate-pipeline` run; second run byte-identical.

## 6. Can both checkpoints be loaded? — **Yes**

Fresh Python process, real checkpoints, both devices (this review session):

| | GPU (RTX 3050) | CPU (Ryzen 5 5600H) |
|---|---|---|
| `VeriCitePipeline.load(...)` | 9.4 s, no error | 6.8 s, no error |
| Selector threshold read from checkpoint | 0.15 | 0.15 |
| Label names | SUPPORTS / NEI / CONTRADICTS | same |

Also verified in Phase 6 (run 68): the selector reproduces its Phase 4 validation scores
exactly (max difference 0.0, F1 0.6175) and the label predictor reproduces all 187
recorded Phase 5 predictions.

## 7. Do the two models work together on a real claim and abstract? — **Yes**

Real validation example (claim 242, abstract 2212067), fresh process:
claim *"Cellular clocks are not predictive of mitosis timing in NIH 3T3 cells."* → selector
keeps sentences **3 (0.953)** and **5 (0.823)**; all others score 0.013–0.018 → label
predictor: **CONTRADICTS 0.9986** (SUPPORTS 0.0008, NEI 0.0006). Gold label: CONTRADICTS.
Same result on GPU and CPU (scores differ by ≤ 2 × 10⁻⁷), identical when repeated.
Two unrelated sentences ("The weather in Paris was mild…") → **NEI, `no_evidence_selected`,
no probabilities, no evidence** — the "no invented evidence" rule works on the real models.

## 8. Validation metrics and threshold evidence (none are held-out results)

**Threshold choice (Phase 4, our validation split, 163 claims).** The selector's threshold
was chosen by trying 0.05–0.95 in steps of 0.05 and keeping the best rationale-selection F1
(`reports/generated/figures/threshold_sweep.csv` / `.png`):

| Threshold | 0.05 | 0.10 | **0.15** | 0.20 | 0.25 | 0.30 | 0.40 | 0.50 | 0.70 | 0.95 |
|---|---|---|---|---|---|---|---|---|---|---|
| Precision | 0.489 | 0.530 | **0.578** | 0.593 | 0.619 | 0.621 | 0.644 | 0.649 | 0.698 | 0.787 |
| Recall | 0.772 | 0.708 | **0.663** | 0.614 | 0.594 | 0.559 | 0.520 | 0.485 | 0.401 | 0.238 |
| F1 | 0.599 | 0.606 | **0.618** | 0.603 | 0.606 | 0.589 | 0.575 | 0.555 | 0.509 | 0.365 |

**Phase 6 results** (`reports/generated/experiments/phase6_pipeline_evaluation/metrics.json`):

| Setting | Data | Key result |
|---|---|---|
| A oracle | our validation split, 187 (claim, cited abstract) pairs | official abstract-rationalized F1 **0.732** (P 0.745, R 0.719); label-only 0.804; sentence selection 0.610; sentence label 0.573; label macro-F1 0.799; confusion `[[61,6,12],[1,29,5],[9,4,60]]` — identical to Phase 5 on all 12 official metrics |
| B BM25 top-3 | our validation split, 489 pairs | abstract-rationalized F1 **0.486** (P 0.402, R 0.614); hit_one@3 0.914; label macro-F1 0.654; 93 of 395 not-evidence abstracts wrongly given a verdict |
| C1 given evidence | HealthVer **dev**, 1,917 pairs | macro-F1 fine-tuned **0.574** vs NLI-transfer 0.480, TF-IDF 0.355, majority 0.145 |
| C2 full pipeline | HealthVer **dev**, 1,917 pairs | macro-F1 **0.456**; no evidence selected for 1,588 snippets |

Baseline context (same splits, earlier phases): selector F1 0.618 vs TF-IDF 0.360; gold-evidence
label macro-F1 0.866 vs TF-IDF 0.504; oracle pipeline 0.732 vs TF-IDF pipeline 0.314.

## 9. Gaps, defects and deviations (honest list)

**Defect (minor, found in this review):**
- **D1 — corrupted checkpoint not wrapped.** `PipelineLoadError` is documented as "missing
  or cannot be loaded", but `VeriCitePipeline.load` only wraps `OSError`, `ValueError`,
  `KeyError`. A corrupted `model.safetensors` raises a raw
  `safetensors._safetensors_rust.SafetensorError` ("header too large"). Effect: a less
  friendly error message; no result is affected. Fix: catch all exceptions during loading
  and re-raise as `PipelineLoadError`, plus one test. Not fixed (review only).

**Incomplete / not done (within Phase 6 scope):**
- **G1 — no baseline in the open-retrieval (B) and HealthVer-pipeline (C2) settings.** The
  TF-IDF pipeline was only run in the oracle setting (Phase 3), so B and C2 have no
  same-setting baseline. Optional per task 9; noted.
- **G2 — gold-evidence SciFact label results are not re-computed in the Phase 6 output.**
  They exist from Phase 5 (`phase5_label_evaluation_seed42`); Phase 6 adds selected-evidence
  and HealthVer given-evidence results. Kept separate as required, but split across two folders.
- **G3 — HealthVer cross-domain weakness:** the SciFact-tuned selector rejects 83 % of
  HealthVer snippets (C2 0.456 < C1 0.574). Reported, deliberately not re-tuned.
- **G4 — single seed;** thresholds/epochs chosen on the same validation split (optimistic).

**Missing artifacts / reproducibility risks:**
- **R1 — checkpoints exist only on this laptop** (2 × 712 MiB, git-ignored by design). A
  teammate cannot run the pipeline without copying them or retraining (~15 min + ~5 min GPU).
  No backup is recorded yet.
- **R2 — the first Phase 6 run used uncommitted code** (config: commit `10102ad` + uncommitted
  changes). Resolved by this review: re-running from committed `ddc09b8` reproduced both
  output files byte for byte. The re-run's config still says `uncommitted_changes: true`
  because two state documents differ (commit-hash notes), not code.
- **R3 — CPU vs GPU:** scores differ by ~10⁻⁷; a sentence scoring almost exactly 0.15 could
  flip. Byte-identical reproduction is only claimed on the same device type.
- **R4 — the package is not installed** (D-010): `vericite` imports only when commands run
  from the repository root (seen in this review's smoke test).

**Deviations from the original plan (all recorded as decisions):**
- Phase numbering changed (D-037): this phase became "pipeline + validation"; demo commands
  and the final evaluation moved later.
- HealthVer: **dev** used now; **test** locked for the final evaluation (D-037), stricter
  than the prompt required.
- The official SciFact dev split remains unopened (D-005) — as required.

## 10. Manual testing without Claude Code (Windows, PowerShell)

Prerequisites: Python 3.11, Git, an NVIDIA GPU optional (CPU works, slower).
```powershell
git clone <repo> VerCite; cd VerCite
py -3.11 -m venv .venv; .venv\Scripts\Activate.ps1
python -m pip install "torch==2.14.1" --index-url https://download.pytorch.org/whl/cu130   # GPU; on CPU-only: pip install torch==2.14.1
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m vericite download          # ~17 MB, checksum-verified
python -m vericite prepare
```
**Checkpoints:** copy `checkpoints\finetuned\phase4_rationale_selector_seed42\` and
`checkpoints\finetuned\phase5_label_predictor_seed42\` from the laptop that trained them
(check with `certutil -hashfile checkpoints\finetuned\phase4_rationale_selector_seed42\model.safetensors SHA256`
→ `c6472ba0…cbb3`, and `…phase5…\model.safetensors` → `174a806c…176f`), **or** retrain with
a GPU: `python -m vericite train-rationale` then `python -m vericite train-label`
(retrained models may differ slightly; numbers below then won't match exactly).

**Step 1 — tests (no GPU, no checkpoints needed):** `python -m pytest`
→ expected `118 passed` (1 test is skipped if the pretrained checkpoint was never downloaded).

**Step 2 — one real example:** run `python`, then paste:
```python
from pathlib import Path
from vericite.data.scifact import load_corpus
from vericite.pipeline import VeriCitePipeline
p = VeriCitePipeline.load(Path("checkpoints/finetuned/phase4_rationale_selector_seed42"),
                          Path("checkpoints/finetuned/phase5_label_predictor_seed42"), device="cpu")
abstract = load_corpus(Path("data/raw/scifact/data/corpus.jsonl"))[2212067].sentences
r = p.verify("Cellular clocks are not predictive of mitosis timing in NIH 3T3 cells.", list(abstract))
print(r.label, r.reason, [e.sentence_id for e in r.evidence], r.probabilities)
print(p.verify("Drug X lowers blood pressure.", ["The weather was mild.", "People enjoyed music."]).to_dict())
```
Expected: `CONTRADICTS evidence_selected [3, 5] {... 'CONTRADICTS': 0.9986...}` and then
`{'label': 'NEI', 'reason': 'no_evidence_selected', 'probabilities': None, ...}`.

**Step 3 — full evaluation (GPU ~3.5 min; CPU slower, not measured):**
`python -m vericite evaluate-pipeline`, then open
`reports\generated\experiments\phase6_pipeline_evaluation\metrics.json` and check
A `abstract_rationalized_f1` ≈ 0.732, B ≈ 0.486, C1 fine-tuned `macro_f1` ≈ 0.574, C2 ≈ 0.456.
On the same GPU type, `certutil -hashfile ...\metrics.json SHA256` should equal
`d4b0ef02…7e6a3`.

**Step 4 — try a failure:** rename the selector folder and repeat Step 2's `load` → expected
`PipelineLoadError: cannot load rationale selector from …`.

## 11. Ten likely viva questions

1. **Why two models instead of one?** The selector narrows an abstract to ≤ 3 relevant
   sentences; the predictor judges only those. Each task is simpler, input stays short, and
   every verdict comes with evidence a human can check.
2. **What happens if no sentence passes the threshold?** NEI with reason
   `no_evidence_selected`, no evidence, no probabilities, and the label model is not called —
   proven by a test with a call counter and by the real-model smoke test.
3. **Where does 0.15 come from?** A sweep of 19 thresholds on our validation split; 0.15
   gave the best rationale-selection F1 (0.618). It is optimistic because it was chosen and
   scored on the same split.
4. **Why is the oracle score 0.732 but open retrieval only 0.486?** With BM25 the pipeline
   also sees abstracts the claim never cited and gives some of them a verdict (93 of 395),
   so precision drops from 0.745 to 0.402 while recall stays at 0.614.
5. **Why does the full pipeline do worse than the label predictor alone on HealthVer?** The
   threshold was tuned on SciFact abstracts where most sentences are not evidence;
   HealthVer snippets are already evidence, but the selector rejects 83 % of them.
6. **How do you know the results are reproducible?** The evaluation was run three times —
   twice during Phase 6 and once from the committed code in this review — and produced
   byte-identical `metrics.json` and `predictions.jsonl` each time.
7. **Is the pipeline module consistent with your earlier evaluation code?** Yes: setting A
   reproduces all 12 official Phase 5 pipeline metrics exactly, even though it goes through
   the new `VeriCitePipeline.verify` instead of the Phase 5 code.
8. **Why didn't you evaluate on the SciFact dev or HealthVer test sets?** They are held out
   for the final evaluation so the reported final numbers are not influenced by any choice
   made while developing. Only our validation split and HealthVer dev were used.
9. **Are the probabilities trustworthy confidence values?** No — they are uncalibrated
   softmax scores (e.g. 0.9986 is not a 99.86 % chance). This is a stated limitation.
10. **What is the weakest part of Phase 6?** Cross-domain evidence selection (C2), the
    precision loss in open retrieval, and a small error-handling gap: a corrupted
    checkpoint raises a raw library error instead of `PipelineLoadError` (D1).

## 12. Recommendation: **READY FOR TEAM APPROVAL**

Evidence:
- Every Phase 6 acceptance criterion is met: real end-to-end example ✓ (§7); all tests pass
  ✓ (118, §5); reproducible ✓ (third byte-identical run, from committed code, §5); every
  result labelled with its split and setting ✓ (§8); no cross-domain result missing (HealthVer
  dev run; test deliberately locked) ✓.
- Both checkpoints load in a fresh process on GPU and CPU and give the same answer (§6–7).
- All 7 pipeline steps and all 9 tasks are implemented; the one optional gap (G1) is
  documented.

Conditions the team should accept knowingly (none blocks approval):
1. **D1** (corrupted-checkpoint error type) — small fix + test, recommended as the first task
   of the next phase.
2. **R1** — back up the two checkpoint folders before relying on them further.
3. G1–G4 and R2–R4 stay documented limitations.
