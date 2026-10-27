# Next phase prompt — Phase 3: BM25, baselines, compute gate

*Run only after the team approves Phase 2. Not executed automatically.*

Read `CLAUDE.md`, `README.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/DATA.md`
and `docs/PHASE_REPORTS/PHASE_02.md`. Inspect `git status`. Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 2 must be marked APPROVED in the project state. If not, stop.
- No uncommitted user changes your work could overwrite.
- If `data/processed/scifact/` is missing, run `python -m vericite download` and
  `python -m vericite prepare`, and confirm the processed-file SHA-256s match TEST_LOG
  run 26.

GOAL
Establish honest reference points before any neural training, and measure whether
DeBERTa-v3-base can be trained on this laptop.

TASKS
1. BM25 over the SciFact corpus, standard library only (justify any dependency).
   Evaluate retrieval recall@k (k = 1, 3, 5, 10) of the cited docs on our
   **validation** split only.
2. Simple baselines on **validation** only:
   - rationale: word-overlap (or TF-IDF) score with a threshold tuned on validation,
     top ≤ 3 sentences; report sentence-level precision/recall/F1;
   - label: majority class, plus one simple non-neural baseline; report accuracy and
     macro-F1 on gold evidence.
   Write metric JSON to `reports/generated/`; record numbers only as observed.
3. Compute gate (D-003): install CUDA-enabled PyTorch and `transformers` in `.venv`,
   with written reasons and pinned versions; confirm `torch.cuda.is_available()`.
   Run a ≤ 50-step smoke training of DeBERTa-v3-base on a slice of
   `train_rationale.jsonl`: frozen embeddings, mixed precision, gradient checkpointing,
   max length 256 (try 128 if needed). Record peak VRAM, seconds/step and the
   projected full-epoch time. Apply the pass/fail rule exactly as written in D-003;
   if it fails, repeat for DeBERTa-v3-small and report it as a deviation.
   The smoke run is not a model: report no accuracy from it and do not keep weights.
4. Tests for BM25 ranking and metric functions on tiny fixtures.
5. Do NOT touch the official dev split. Do NOT fully train either model.

CLOSEOUT
Write `docs/PHASE_REPORTS/PHASE_03.md` (changed files, commands, actual outputs,
gate decision, plain-language explanation, 5 viva Q&A); update TEST_LOG, PROJECT_STATE
(.md/.json → COMPLETED_WAITING_FOR_APPROVAL), DECISIONS, ARCHITECTURE; write but do not
run NEXT_PHASE_PROMPT.md for Phase 4. Suggest a commit message; do not commit. Stop.
