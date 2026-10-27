# Next phase prompt — Phase 5: label predictor + pipeline

*Run only after the team approves Phase 4 and answers P-10. Not executed automatically.*

Read `CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/DATA.md`,
`docs/EVALUATION.md` and `docs/PHASE_REPORTS/PHASE_04.md`. Inspect `git status`. Do not
rely on chat history.

PRE-FLIGHT GATE
- Phase 4 must be APPROVED in the project state, and P-10 must have a recorded answer.
  Otherwise stop.
- No uncommitted user changes your work could overwrite.
- Processed files match TEST_LOG run 26; the Phase 4 selector checkpoint exists and
  its `vericite_selector.json` names threshold 0.15. Never open the official dev split.

GOAL
Train the label predictor and evaluate the full two-stage pipeline on OUR validation split.

MODEL CONTRACT
Input: claim + evidence sentences (joined in abstract order) as
`[CLS] evidence [SEP] claim [SEP]`, max length 256, truncation `only_first` (D-021, D-022).
Output: probabilities over SUPPORTS / CONTRADICTS / NEI; prediction = argmax.
Backbone: the D-021 checkpoint, loaded in fp32, **keeping its pretrained 3-class head**
with mapping entailment→SUPPORTS, neutral→NEI, contradiction→CONTRADICTS (D-022).
Loss: cross-entropy; any class weighting decided from training data only and recorded.

TASKS
1. NLI-transfer baseline first (D-021 protocol): the pinned checkpoint, unchanged, on the
   187 validation (claim, abstract) inputs from `oracle_label_inputs`; test that its
   weights are unchanged afterwards.
2. Re-measure memory with the label config (longer inputs than the selector); D-003/D-022
   rules apply; gradient checkpointing allowed as in D-026.
3. Train on `train_label.jsonl` only, one seed, hyper-parameters in
   `configs/label_predictor.json`, best epoch by validation macro-F1. Save under
   `checkpoints/finetuned/`; never into `checkpoints/pretrained/`.
4. Evaluate on validation with the Phase 3 code, all side by side, same 187 inputs:
   majority, TF-IDF, NLI-transfer, fine-tuned — accuracy, macro-F1, per-class F1,
   confusion matrix. Then the full pipeline (Phase 4 selector → label predictor) on the
   cited abstracts with the official pipeline metrics, next to the Phase 3 TF-IDF
   pipeline. Apply the P-10 answer; report gold-evidence vs selected-evidence results.
5. Report which components were pretrained vs newly initialised, and do not attribute
   all differences to fine-tuning (D-022). Discuss neutral vs NEI.
6. Tests (CPU, tiny model) for formatting, label mapping, output shape, checkpoint reload,
   pipeline assembly (≤ 3 sentences, NEI = document omitted in official format).
7. Do NOT touch the dev split or HealthVer (Phase 7). Do NOT launch extra seeds before
   the first run is inspected.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_05.md` (contract, hyper-parameters, seed, duration, actual
results, plain-language explanation, 5 viva Q&A); update TEST_LOG, PROJECT_STATE
(.md/.json → COMPLETED_WAITING_FOR_APPROVAL), DECISIONS, ARCHITECTURE; write but do not
run NEXT_PHASE_PROMPT.md for Phase 6. Suggest a commit message; do not commit. Stop.
