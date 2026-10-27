# Next phase prompt — Phase 4: compute gate, then rationale selector

*Run only after the team approves Phase 3. Not executed automatically.*

Read `CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/DATA.md`,
`docs/EVALUATION.md` and `docs/PHASE_REPORTS/PHASE_03.md`. Inspect `git status`. Do not
rely on chat history.

PRE-FLIGHT GATE
- Phase 3 must be marked APPROVED in the project state. If not, stop.
- No uncommitted user changes your work could overwrite.
- Processed files must match TEST_LOG run 26 checksums (regenerate with
  `download` + `prepare` if missing).
- Never open the official dev split.

PART A — COMPUTE GATE (D-003, moved here by D-019). Stop after Part A if it fails and
report; do not silently switch models.
1. Install CUDA-enabled PyTorch and `transformers` (plus only what they strictly need)
   into `.venv`, pinned, with a written reason per package in `requirements.txt`.
   Confirm `torch.cuda.is_available()` and the GPU name.
2. Smoke run: ≤ 50 optimisation steps of the D-021 checkpoint (loaded as float32) as a (claim, sentence) binary
   classifier on a slice of `train_rationale.jsonl`, with frozen embeddings, mixed
   precision, gradient checkpointing, max length 256 (128 if needed). Record peak VRAM,
   seconds/step, and projected time for one epoch over all 6,733 examples.
3. Apply D-003 exactly: pass if peak VRAM < 3.6 GB and projected full training ≤ 3 h;
   otherwise follow D-022: stop before full training, record hardware, memory, runtime
   and errors, report alternatives, and wait for a team decision. Report no accuracy from the smoke run; delete its weights.

PART B — RATIONALE SELECTOR (only if the gate passes)
4. Train the selector on `train_rationale.jsonl` only, one seed, pre-declared
   hyper-parameters written to the experiment config before training. Handle the
   12 % positive rate explicitly (state how).
5. Score `validation_rationale.jsonl`; choose the threshold on validation with the
   same grid as the Phase 3 baseline; select ≤ 3 sentences per abstract.
6. Evaluate with the ported `rationale_selection_metrics`, compare with the Phase 3
   TF-IDF baseline (F1 0.360) on the same split, and say plainly whether it is better.
7. Save checkpoint (git-ignored), config, predictions, metrics and training log in
   `reports/generated/experiments/<name>/`. Report the actual selected-sentence count
   distribution (needed to revisit D-015).
8. Tests for any new data-collation / selection code on tiny fixtures (CPU only).
9. NLI-transfer baseline (D-021): download the pinned checkpoint once into
   `checkpoints/pretrained/` (verify SHA-256), run it unchanged on the 187 validation
   label inputs exactly as D-021's protocol says, and test that its weights are
   unchanged afterwards. The rationale selector in Part B starts from the same
   checkpoint (new 2-way head) and is saved under `checkpoints/finetuned/`.
10. Do NOT train the label predictor (Phase 5). Do NOT use the dev split.

CLOSEOUT
Write `docs/PHASE_REPORTS/PHASE_04.md` (gate numbers, training settings, actual
results, plain-language explanation, 5 viva Q&A); update TEST_LOG, PROJECT_STATE
(.md/.json → COMPLETED_WAITING_FOR_APPROVAL), DECISIONS, ARCHITECTURE; write but do not
run NEXT_PHASE_PROMPT.md for Phase 5. Suggest a commit message; do not commit. Stop.
