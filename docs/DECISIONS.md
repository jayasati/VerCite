# VeriCite — Decisions

Each entry: date, context, chosen option, reason, consequences. Never silently reverse
an entry; add a new one that supersedes it.

## D-001 — Project memory lives in `VerCite/` (2026-10-27)
- **Context:** The working folder `VerCite/` was empty. The research assistant appears
  to be a separate repository.
- **Chosen:** Keep VeriCite's project-memory documents in `VerCite/`. Make no changes
  to any other repository during Phase 0.
- **Reason:** This is the folder the team pointed at. Writing into another repository
  without confirmation could damage working code.
- **Consequences:** Whether the ML code also lives here or inside the assistant repo is
  still open (Q2 in PROJECT_STATE.md). **Resolved by D-004:** no assistant; all code here.

## D-002 — Add `.gitignore` before any code (2026-10-27)
- **Context:** Datasets, weights and secrets must never be committed.
- **Chosen:** Create a `.gitignore` now covering data, checkpoints, envs, secrets.
- **Reason:** Cheap, and it prevents mistakes from the first `git add`.
- **Consequences:** None to code. `git init` has **not** been run; the team decides.
  **Superseded by D-007:** `git init` was run.

## D-003 — Compute mode A: laptop only (2026-10-27, team approved)
- **Context:** PHASE_00 §7. The laptop has an RTX 3050 Laptop GPU (4 GB).
- **Chosen:** Option A. No Kaggle/Colab/cloud GPU.
- **Reason:** Small datasets, one reproducible environment, measured gate.
- **Consequences:** Phase 2 runs a go/no-go smoke test (peak VRAM < 3.6 GB, projected
  ≤ 3 h per model). If it fails, use DeBERTa-v3-small and report it as a deviation.
  One seed per model; no hyper-parameter sweeps. Option B would need a new decision.
  **Gate timing superseded:** moved to Phase 3 by D-009, then to the start of Phase 4 by
  D-019. The pass/fail rule itself is unchanged.
  **Fallback superseded by D-022:** no automatic switch to DeBERTa-v3-small; stop and escalate.

## D-004 — Standalone verifier; no research-assistant integration (2026-10-27, team)
- **Context:** The plan included API/UI integration with an existing assistant. The
  team said: "dont consider autoresearch ai, we are not making any assistant, we are
  only focusing on verifier".
- **Chosen:** VeriCite is a standalone verifier in `VerCite/`. No code from, and no
  changes to, `../autoresearch-ai` or `../CiteTrace`. The integration phase is removed.
- **Reason:** Team decision; it also removes the domain-mismatch and
  sentence-to-abstract-mapping risks from PHASE_00 §3.
- **Consequences:** Supersedes brief scope item 6 and the "preserve the existing
  assistant" invariant. Input to VeriCite is always (claim sentence, abstract text)
  supplied by the user or a dataset. How it is demonstrated (CLI only, or a minimal
  local API/page) is open — P-5.

## D-005 — Held-out split = official SciFact dev (2026-10-27, team approved)
- **Context:** Official SciFact test labels are believed to be unpublished.
- **Chosen:** Official **dev** split is the final held-out set, untouched until the
  final evaluation phase. Validation = claim-level split carved from official
  **train** with a fixed seed.
- **Consequences:** Phase 1 must verify from the downloaded files that the test split
  lacks labels and record it. If it does have labels, raise it with the team before
  changing anything.
  **Done in Phase 2** (moved by D-009): 0 of 300 test rows have labels; D-005 stands.

## D-006 — Python 3.11 venv for VeriCite (2026-10-27, team delegated the choice)
- **Chosen:** Python 3.11.9 via the standard `py -3.11` launcher, stdlib `venv`, at
  `VerCite/.venv` (git-ignored).
- **Reason:** Installed and proven with torch + transformers on this laptop (the
  sibling project's venv); needs no extra tool (the only `uv` found is bundled inside
  Langflow, so not relied on). Default Python 3.14 is too new for reliable torch wheels.
- **Consequences:** CUDA-enabled torch is installed in Phase 2, not Phase 1.
  **Superseded:** the torch install moves with the compute gate, now the start of
  Phase 4 (D-009, D-019). No torch was installed in Phases 2–3.

## D-007 — Git initialised, no remote (2026-10-27, team approved)
- **Chosen:** `git init -b main` in `VerCite/`. No remote configured (none given).
- **Consequences:** Commits are made only when the team asks.

## D-008 — No fixed calendar deadline; phase gates stay (2026-10-27, team)
- **Context:** Team: "we are using claude code so it will be much faster".
- **Chosen:** No fixed week plan. Phases still run one at a time with approval.
- **Reason / caveat:** Claude Code speeds up writing code. It does not shorten GPU
  training time, dataset surprises, or the time the team needs to understand the
  code for the viva. Those set the real pace.

## D-009 — Phase 1 is foundation only; data moves to Phase 2 (2026-10-27, team)
- **Context:** The Phase 1 prompt the team ran says "Do not download full datasets".
  The plan in PHASE_00 §11 had data download in Phase 1.
- **Chosen:** Follow the team's prompt. Revised plan:
  1 foundation · 2 data (download, loaders, train/val split, stats) ·
  3 example builders, BM25, baselines, **compute gate** · 4 rationale selector ·
  5 label predictor + pipeline · 6 `predict` CLI demo · 7 final evaluation.
- **Consequences:** The compute gate in D-003 now happens in Phase 3, not Phase 2.
  Verifying that SciFact test labels are absent (D-005) happens in Phase 2.

## D-010 — Minimal foundation choices (2026-10-27, Phase 1)
- **Chosen:** No installable package; run from the repo root with `python -m vericite`.
  `pyproject.toml` holds only pytest settings. Settings come from env vars, then a
  `.env` file (read by ~15 lines of stdlib code), then defaults. One dev dependency:
  `pytest`. A `.gitattributes` keeps LF line endings.
- **Reason:** Smallest thing that works. `python-dotenv` was not needed for a
  KEY=VALUE reader; packaging/`pip install -e .` adds steps a new member can get wrong.
- **Consequences:** Commands must be run from the repository root (documented in
  README). Revisit only if a later phase needs installation.

## D-011 — Phase 2 includes example building (2026-10-27, team prompt)
- **Context:** D-009 put example builders in Phase 3. The team's Phase 2 prompt asks for
  them now.
- **Chosen:** Follow the prompt. Phase 2 = download, loaders, split, both example
  builders. Phase 3 = BM25, baselines, compute gate. Supersedes that part of D-009.

## D-012 — Validation split design (2026-10-27, Phase 2)
- **Chosen:** Split official SciFact train only. Group claims connected through shared
  cited docs (union-find), shuffle groups with `random.Random(seed)`, fill validation
  to `round(0.2 × claims)`. Seed 42 (`VERICITE_SEED`). Validation NEI sampling uses
  seed + 1 so the two sides use independent random streams.
- **Reason:** 809 train claims form 490 groups (largest has 8 claims); a plain
  claim-level split would put the same abstract on both sides.
- **Result (observed):** 646 train / 163 validation claims; 0 shared claims, 0 shared docs.

## D-013 — Example design and HealthVer use (2026-10-27, Phase 2)
- **Chosen:** (a) Rationale examples: every sentence of every cited abstract, label 1
  if in any gold evidence set. (b) Label examples: one per gold evidence set for
  SUPPORTS/CONTRADICTS (sets are minimal and almost all ≤ 3 sentences, matching the
  ≤ 3-sentence selector cap; one set has 4 and is kept as gold); one per NEI
  (claim, doc) with 1–3 sampled sentences, never empty. (c) HealthVer: evaluation of
  the label predictor only, never training. It has no sentence rationales.
- **Consequences:** Which HealthVer split is the cross-domain test set is decided in
  the evaluation phase (proposed: `healthver_test.csv`).

## D-014 — SciFact `cross_validation/` folds are never used (2026-10-27, Phase 2)
- **Context:** Every fold contains all 300 official dev claims (observed).
- **Chosen:** Never read them. Documented in DATA.md and DATA_MANIFEST.md.

## D-015 — NEI evidence length follows gold evidence lengths (2026-10-27, team: "go with option b")
- **Context (was P-6):** With uniform 1/2/3-sentence NEI sampling, train NEI sizes were
  92/95/95 while SUPPORTS/CONTRADICTS evidence was 1 sentence in 717 of 767 cases, so
  "longer evidence ⇒ NEI" was a learnable shortcut.
- **Chosen:** Option (b). For each NEI example draw the number of sentences k ∈ {1,2,3}
  with odds equal to the gold evidence-set sizes of **our train split** (sets longer
  than 3 count as 3), limited to the abstract's length; then sample k distinct
  sentences. Same odds for train and validation, so validation never shapes training
  data. Still 1–3 sentences, still never empty, still seeded.
- **Refines** the approved NEI rule; does not replace it.
- **Observed:** train weights {1: 717, 2: 45, 3: 5}; train NEI sizes 266/14/2;
  validation NEI sizes 67/6/0. Rationale files and split.json unchanged.
- **Consequence:** After Phase 4, compare against the trained selector's real output
  lengths; switching to those would need a new decision.

## D-016 — Phase 2 approved (2026-10-27, team)

## D-017 — Phase 6 adds "verify a report" (2026-10-27, team: "yes add verify report to phase 6")
- **Context:** The team wants to give VeriCite a generated report (e.g. from ChatGPT) and
  check its citations. The trained pipeline only judges one (sentence, abstract) pair,
  so a report needs steps before and after it.
- **Chosen:** Phase 6 delivers a command `python -m vericite verify-report <report>`:
  1. Input: a plain-text report with numbered citation markers like `[3]`, plus a
     reference list giving a DOI per number.
  2. Split the report into sentences; link each sentence to the markers it contains.
     Plain Python (regex), no language model.
  3. Fetch each cited paper's abstract by DOI from the Semantic Scholar API over the
     standard library (`urllib`), cache it locally (git-ignored), and split it into
     sentences. An offline option lets the user supply abstracts in a file (for tests,
     demos without internet, and papers the API cannot resolve).
  4. Run the trained pipeline on every (sentence, cited abstract) pair.
  5. Output one row per pair: sentence, reference, verdict, evidence sentences, score;
     printed and saved under `reports/generated/`.
- **Outcomes beyond the three labels** (these are not NEI):
  `CITATION_NOT_FOUND` (the DOI does not resolve; possibly fabricated),
  `NO_ABSTRACT` (the paper exists but has no abstract available). Sentences without any
  citation marker are listed as uncited, not judged.
- **Not included:** language-model claim splitting, full-text or PDF reading, titles-only
  reference matching (may be considered in Phase 6 as a separate decision), any web UI
  (P-5 stays open).
- **Honesty rule:** there is no labelled dataset of ChatGPT reports, so Phase 6 reports
  no accuracy figure for report verification. It is tested with unit tests (fixtures,
  no network) and a documented manual demo. Accuracy claims come only from SciFact and
  HealthVer evaluation.
- **Data sent outside:** only DOIs are sent to Semantic Scholar, never report text.
- **Consequences:** Phase 6 grows (report parsing, abstract fetching and sentence
  splitting, output). Training phases (3–5) are unchanged. New limitations: compound
  sentences are judged as a whole; abstracts we split ourselves may be split less cleanly
  than SciFact's.

## D-018 — Stretch goal: `--search` for uncited sentences (2026-10-27, team: "add option 2 as stretch goal")
- **Context:** A report with no citations would only get "uncited — not checked" for
  every sentence (D-017 default).
- **Chosen:** Default stays as D-017: uncited sentences are listed, not judged. As a
  **stretch goal**, built in Phase 6 only after the citation path works and is tested,
  `verify-report --search` may: search the Semantic Scholar API with the uncited
  sentence's text, take the top 3–5 papers with abstracts, run the pipeline on each,
  and report what was found.
- **Rules:**
  - Opt-in only. Without `--search`, nothing but DOIs leaves the laptop (D-017).
    With it, the text of uncited sentences is sent to Semantic Scholar; the
    command and README must say so.
  - Results are labelled **search-based** and shown separately from verified
    citations. Wording: "found support in …", "found contradiction in …",
    "no relevant evidence found". "Nothing found" never means "false".
  - A simple rule skips sentences that make no checkable claim (e.g. no content beyond
    framing); its exact form is decided in Phase 6.
  - No accuracy figure is claimed for search mode. The measurable version of the same
    idea is the BM25 open-retrieval evaluation on SciFact (Phases 3 and 7).
- **Consequences:** If time runs short, the stretch goal is dropped without affecting
  the rest of the project; that outcome must be recorded, not hidden.

## D-019 — Phase 3 scope: evaluation first, compute gate moves to Phase 4 (2026-10-27, team prompt)
- **Context:** The team's Phase 3 prompt asks for metric porting, toy checks, baselines
  and simple BM25, and does not mention the compute gate (D-003, D-009 placed it in Phase 3).
- **Chosen:** Follow the prompt. The compute gate (CUDA PyTorch install + smoke run)
  moves to the start of Phase 4, before any training. No PyTorch installed in Phase 3.
- **Dependency added:** `scikit-learn==1.9.1` (with numpy, scipy) for the TF-IDF +
  logistic-regression baselines, reason in `requirements.txt`. Metric and data code
  remain standard-library only.

## D-020 — Evaluation and baseline details (2026-10-27, Phase 3)
- Metrics: port the **leaderboard** evaluator (`scifact-evaluator` @ 66feffc), plus the
  module evaluators from `scifact` @ 68b98a5. Metric names kept exactly as official.
- Label-prediction unit: one (claim, cited abstract) pair with oracle evidence (union of
  gold sets; NEI uses its sampled sentences), as in official `label_prediction.py`.
- Rationale baseline threshold: grid 0.05–0.95, chosen by rationale-selection F1 **on
  our validation split** (the only split allowed for tuning). Scores at that threshold
  are therefore optimistic; flagged wherever reported.
- BM25: k1 = 1.2, b = 0.75 (textbook defaults, not tuned), document = title + abstract,
  lowercase alphanumeric tokens, no stop-word list.
- Experiments write to `reports/generated/experiments/<name>/` (git-ignored) with
  config, input checksums, git state, predictions and metrics.

## D-021 — Pretrained checkpoint: `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` (2026-10-27, team; resolves P-7)
- **Chosen:** This checkpoint is (1) the **NLI-transfer baseline** (used as-is, no SciFact
  training) and (2) the **initial weights** for both fine-tuned VeriCite models. The
  architecture is unchanged: DeBERTa-v3-base, 12 layers, hidden size 768, 512 positions.
  Only the starting weights change, from plain `microsoft/deberta-v3-base` (implied by
  the original plan) to the same model already fine-tuned on NLI.
- **Verified 2026-10-27** (Hugging Face API, `config.json`, model card; no weights downloaded):
  - Pinned revision `6f5cf0a2b59cabb106aca4c287eed12e357e90eb` (last modified 2024-04-11).
  - `model.safetensors` 368,877,646 bytes, SHA-256
    `06d6fd89edd4f97816831626daafbdb0b029cf63bae8edc0bccab1d64e2e7707`;
    `spm.model` SHA-256 `c679fbf93643d19aab7ee10c0b99e460bdbc02fedf34b92b05af343b4af586fd`.
    Weights are stored as float16 (`torch_dtype: float16`).
  - `DebertaV2ForSequenceClassification`; labels `0 entailment, 1 neutral, 2 contradiction`.
  - Input: `tokenizer(premise, hypothesis)` → `[CLS] premise [SEP] hypothesis [SEP]`.
    Tokenizer `DebertaV2Tokenizer` (SentencePiece); the card says to install
    `sentencepiece`. `model_max_length` is unset (≈ infinite), so we must set it.
  - Training data: MultiNLI, FEVER-NLI, ANLI (763,913 pairs). **No SciFact.**
  - Licence: model **MIT**. Training data includes ANLI, which is **CC BY-NC 4.0**
    (non-commercial; facebookresearch/anli README + LICENSE). Fine for this academic
    project; recorded as a limitation; weights are never committed or redistributed.
- **How the baseline receives claim and evidence:** premise = the evidence sentences,
  joined in abstract order; hypothesis = the claim. `entailment → SUPPORTS`,
  `contradiction → CONTRADICTS`, `neutral → NEI`. Prediction = argmax of the 3 logits.
  Truncation `only_first` (cut evidence, never the claim) at a fixed max length.
  Called "NLI transfer (no SciFact training)", not "zero-shot", because the model *was*
  trained on 764k NLI pairs, just not on SciFact.
- **No SciFact training for the baseline:** loaded read-only, `model.eval()`, inside
  `torch.no_grad()`; the baseline code has no optimiser. A test checks that its weights
  are byte-identical before and after an evaluation run.
- **Separate copies:**
  - pretrained: `checkpoints/pretrained/DeBERTa-v3-base-mnli-fever-anli@6f5cf0a/`,
    downloaded once at the pinned revision (only `config.json`, `model.safetensors`,
    tokenizer files), SHA-256 verified, never written to again;
  - fine-tuned: `checkpoints/finetuned/<experiment>/`, each with a config naming the
    base revision and checksum. Training code refuses to save into `checkpoints/pretrained/`.
  - All under `checkpoints/` (git-ignored).
- **Identical evaluation protocol** (NLI-transfer baseline vs fine-tuned models):
  1. Same split: our validation split during Phases 4–5; the held-out dev split once,
     in Phase 7, for both.
  2. Same inputs: the same 187 (claim, cited abstract) pairs from
     `oracle_label_inputs` (gold evidence; NEI's sampled sentences), same order; in
     pipeline evaluation, the same selected sentences.
  3. Same text format, tokenizer, max length and truncation rule; same inference
     precision.
  4. Same decision rule: argmax over the 3 classes, same label mapping, no per-class
     thresholds or calibration for either (if ever added, tuned on validation for both).
  5. Same metric functions (`label_metrics`, the official pipeline metrics), plus the
     confusion matrix; also shown next to the majority and TF-IDF baselines.
  6. Each run records checkpoint revision + SHA-256, code commit, max length and
     precision in its experiment config.
- **Fine-tuning detail that follows from this:** the label predictor keeps the 3-way
  NLI head and the mapping above, so it starts from a meaningful classifier. The
  rationale selector needs 2 outputs (evidence / not), so its head is new and randomly
  initialised; only the body comes from the checkpoint.
- **Consequences:** Phase 4 installs `torch`, `transformers` and `sentencepiece`
  (reasons in requirements.txt). Gate memory is unchanged (same architecture). Weights
  must be explicitly loaded as float32 for training, since they are stored as float16.

## D-022 — Gate failure = stop and escalate; method rules for D-021 (2026-10-27, team; resolves P-8)
- **Supersedes D-003's fallback.** If the Phase 4 GPU trial fails, there is **no**
  automatic switch to DeBERTa-v3-small. Instead: (1) stop Phase 4 before full training;
  (2) record hardware, memory, runtime and error details; (3) report the feasibility
  issue and the alternatives; (4) get an explicit team decision before changing the
  checkpoint, architecture or experimental design. Reason: an unverified fallback would
  give the baseline and fine-tuned models different starting weights, so differences
  could not be attributed to SciFact fine-tuning. D-003's pass/fail thresholds stay.
- **Method rules:**
  - Rationale selector: newly initialised 2-class output layer; body keeps the
    checkpoint weights. Label predictor: keeps the pretrained 3-class output layer.
  - Neutral and NEI are related but not equivalent; the evaluation must discuss this.
  - One explicitly configured maximum sequence length for the rationale selector, the
    label predictor and the NLI-transfer baseline; value fixed in Phase 4 (planned 256)
    and recorded in every experiment config, with the share of truncated inputs.
  - Training weights loaded in 32-bit precision (checkpoint stores float16).
  - `sentencepiece` is an explicit dependency.
  - Checkpoint record: identifier `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`,
    revision `6f5cf0a2b59cabb106aca4c287eed12e357e90eb`, `model.safetensors`
    368,877,646 bytes (≈ 369 MB), tokenizer `DebertaV2Tokenizer` (SentencePiece
    `spm.model`, 2,464,616 bytes), vocabulary 128,100, `do_lower_case: false`,
    special tokens `[CLS] [SEP] [PAD] [UNK] [MASK]`, `model_max_length` unset in the
    checkpoint (we set it). Details in D-021.
  - ANLI's non-commercial licence is respected: academic use only; weights are never
    committed or redistributed.
- **Reporting rule:** every result names which parts were pretrained and which were
  randomly initialised, and differences between the NLI-transfer baseline and the
  fine-tuned models are not attributed solely to fine-tuning (e.g. the selector's new
  output layer, and the choice of threshold, also differ).

## D-023 — Phase 3 approved (2026-10-27, team)

## D-024 — Rationale selector head is ONE logit with binary cross-entropy (2026-10-27, team Phase 4 prompt)
- **Context:** D-022 said "newly initialised 2-class output layer"; the team's Phase 4
  model contract says "one binary classification output" and "binary cross-entropy".
- **Chosen:** One output (a logit); probability = sigmoid(logit); loss =
  `BCEWithLogitsLoss` with `pos_weight` = #negative / #positive in
  `train_rationale.jsonl` (≈ 7.18). Refines, does not reverse, D-022: the head is still
  new and randomly initialised, the body (and the pooler layer) keep the checkpoint
  weights. A test checks that only `classifier.weight` and `classifier.bias` are new.
- **Also fixed in Phase 4:** shared max length 256 (truncates 2/6,733 train and 0/1,693
  validation rationale inputs; 0 label inputs); fp32 weights and maths; embeddings
  frozen (Phase 0 Option A plan). Hyper-parameters in `configs/rationale_selector.json`.

## D-025 — Laptop gate first (2026-10-27, team; resolves P-9)
- **Context:** Mid-Phase 4 the team asked about free online GPUs (Kaggle, Colab).
- **Chosen:** Run the D-003 gate on the laptop first. If it passes, train on the laptop
  (compute mode A unchanged). If it fails, stop per D-022; a free cloud T4 is then the
  obvious alternative, needing its own decision.

## D-026 — Compute gate result: PASS with gradient checkpointing (2026-10-27, Phase 4)
- **Measured** (`python -m vericite gate`, fp32, frozen embeddings, batch 8 × 2, max length 256,
  peak memory measured on the 48 longest training inputs and 30 random steps):
  - without gradient checkpointing: peak reserved **4,374 MiB** (> 4,095 MiB card; Windows
    spilled into shared system memory), 0.907 s/step, projected 21.2 min → **fails** D-003 memory;
  - with gradient checkpointing: peak reserved **2,532 MiB**, 0.632 s/step, projected
    **13.9 min** for 3 epochs → **passes** D-003 (< 3,686 MiB, ≤ 180 min).
- **Chosen:** train with gradient checkpointing on. It recomputes activations during the
  backward pass instead of storing them; it does not change the model, the maths or the
  experiment, so D-022's stop-and-escalate rule (for changes of checkpoint, architecture or
  design) did not apply. It was part of the approved Option A recipe (PHASE_00 §7).
  Mixed precision was **not** used, so no stability test was needed.
- **Usable GPU memory** on this laptop is ~3.2 GB (`mem_get_info` free 3,299 MiB), not 4 GB.

## D-027 — matplotlib as a dev-only dependency for report figures (2026-10-27, team request "make the plot")
- `matplotlib==3.11.2` in `requirements-dev.txt`; used only by `scripts/` figure scripts,
  never by the `vericite` package. PNG/SVG work in Word, PowerPoint and Google Slides.
  Figures go to `reports/generated/figures/` (git-ignored, regenerable).

## D-028 — Real-report evaluation set built by the team (2026-10-27, team: "yes add P-11 to the plan")
- **Why:** SciFact measures the core skill, but nothing yet measures VeriCite on real
  AI-generated reports (the use case of D-017). Without it, the project's usefulness on
  real reports is untested.
- **Chosen:** The team generates 3+ biomedical reports with ChatGPT using one fixed prompt,
  splits them into ~50+ (cited sentence, reference) items, and two members label every
  item **independently** against the cited abstract; a third adjudicates disagreements.
  Procedure, labels and file formats: `annotation/GUIDE.md`.
- **Labels:** SUPPORTS, CONTRADICTS, NEI (incl. partial support), CITATION_NOT_FOUND,
  WRONG_PAPER, NO_ABSTRACT. The last three match D-017 report outcomes; WRONG_PAPER is
  new (DOI resolves to a different paper than the one cited).
- **Rules:** labels are frozen by a Git commit **before** VeriCite is run on them;
  labellers never see VeriCite output; the set is never used for training or tuning;
  VeriCite runs on it once, in Phase 7, with all settings frozen.
- **Phase 7 reports:** inter-labeller agreement (raw %, Cohen's kappa); VeriCite vs
  adjudicated labels; citation-lookup outcomes; limitations (small sample, 3 topics,
  one generator, abstracts only).
- **Consequences:** Phase 6's `verify-report` must also detect WRONG_PAPER (DOI resolves
  but title differs) — a small addition to D-017. Team effort ≈ 1 + 0.5 + 2×2 + 1 hours.

## D-029 — Phase 4 approved (2026-10-27, team)

## D-030 — Label predictor trains on data as is; measure the evidence-length effect (2026-10-27, team; resolves P-10)
- **Context:** The Phase 4 selector returns 1/2/3 sentences for 44/34/40 validation
  abstracts (63 % with 2–3), while gold evidence sets are 1 sentence 93 % of the time.
- **Chosen:** Option (a). Train the label predictor on `train_label.jsonl` unchanged
  (gold evidence; NEI lengths per D-015). Phase 5 reports results **both** with gold
  evidence and with selector-chosen evidence, on the same validation claims, so the size
  of any length mismatch effect is measured before anything is changed.
- **Consequences:** Any later change to the training data (e.g. training on
  selector-chosen evidence) needs a new decision based on those Phase 5 numbers.

## D-031 — Label predictor contract, canonical mapping and loss (2026-10-27, Phase 5)
- **Canonical mapping** (`vericite/labels.py`, the only definition): SUPPORTS = 0,
  NEI = 1, CONTRADICTS = 2 — identical to the pretrained head's order (entailment 0,
  neutral 1, contradiction 2; D-021), so the kept head means the same thing. Loading any
  checkpoint whose order differs raises an error; tests cover the mapping, a swapped
  order, and the real downloaded config.
- **Input:** `[CLS] evidence sentences (abstract order) [SEP] claim [SEP]`, max 256,
  truncation cuts evidence only. Empty evidence is rejected; inference takes 1–3
  sentences. In the pipeline, an abstract with no selected sentence is NEI without
  calling the model.
- **Loss:** plain cross-entropy, **no class weights**: training labels are SUPPORTS 481 /
  CONTRADICTS 286 / NEI 282 (max ratio 1.7:1). Weights would be considered only if the
  validation per-class F1 justifies it, by team decision after inspecting this run.
- **Training:** same recipe as Model 1 (fp32, frozen embeddings, gradient checkpointing,
  batch 8 × 2, lr 2e-5, warm-up 10 %), 5 epochs because the set is small (66 steps per
  epoch), best epoch by validation macro-F1 in gold-evidence mode. Memory measured on the
  longest label inputs: 2,280 MiB (overall 3,108 MiB with a reload copy) — within D-003.
- **Evaluation:** two modes always reported separately — gold evidence vs Phase 4
  selector evidence (D-030) — with the NLI-transfer baseline under the same protocol.

## D-032 — Phase 5 outcome notes (2026-10-27, Phase 5)
- Class weights were **not** added after inspection: CONTRADICTS has the highest recall
  (0.943) and lowest precision (0.750); weighting would increase false CONTRADICTS.
- Memory: validation peak 3,662 MiB (limit 3,686). Any future label run uses evaluation
  batch 16. Not a gate failure.
- D-030 answered: longer selected evidence did not hurt (accuracy 0.73 / 0.79 / 0.85 for
  1 / 2 / 3 sentences); the measured weaknesses are missed selections (12) and "hard NEI"
  (13 of 16). No training-data change made (see P-12).

## D-033 — .gitignore hid the model code; anchored rules + regression test (2026-10-27, Phase 5)
- **Found:** the Phase 0 `.gitignore` rule `models/` (meant for top-level weight folders)
  is unanchored, so Git also ignored the **code** folder `vericite/models/`. The Phase 4
  commit `0782156` therefore lacks `vericite/models/__init__.py`, `pretrained.py` and
  `rationale.py`: a fresh clone of that commit cannot run. The files were never lost
  (they exist in the working tree). My staging checks only looked for data/weights wrongly
  *included*, never for code wrongly *excluded*.
- **Fixed:** `/checkpoints/`, `/models/`, `/runs/`, `/wandb/` anchored to the repo root.
  A sweep found no other ignored source, test, config or doc file.
  `tests/test_repo_hygiene.py` fails if any source/test/config/doc file is ignored, and
  checks that weights, data, reports, `.venv` and `.env` stay ignored; with the old rule
  restored it fails and names exactly the four model files.
- **Consequence:** history is not rewritten; the next commit adds the missing files and
  the fix. Until then the committed repository is incomplete — commit soon.

## D-034 — Phase 5 approved; commit before the P-12 run (2026-10-27, team)

## D-035 — P-12: one label-predictor run with "hard NEI" (2026-10-27, team chose "P-12 only"; recorded BEFORE the run)
- **Change (only this):** in OUR TRAIN split, each NEI example's evidence = the k sentences of
  its NEI abstract most similar to the claim (BM25 within the abstract, ties by position),
  in reading order; k drawn with the D-015 odds; never empty. File
  `train_label_hard_nei.jsonl` (`python -m vericite build-hard-nei`): 1,049 examples,
  481 / 286 / 282; NEI sizes 258 / 17 / 7; 244 of 282 NEI examples differ from the random
  version. All Phase 2 files unchanged (byte-identical, re-checked).
- **Unchanged:** validation data, hyper-parameters, seed, epoch selection by gold-mode
  macro-F1 (`configs/label_predictor_hard_nei.json` differs from the Phase 5 config only in
  experiment name, training file, and validation batch 16 per D-032).
- **Keep rule:** the new model replaces the current label predictor only if its validation
  **pipeline abstract-rationalized F1** (same selector, same 187 pairs) is **higher than 0.732**;
  a tie keeps the current one. Both models' full results are reported either way.
- **Honesty note:** comparing two models on validation and keeping the better adds a little
  more optimism; the held-out dev split, used once in Phase 7, gives the unbiased number.

## D-036 — P-12 result: keep the current label predictor (2026-10-27, by the D-035 rule)
- **Hard-NEI run** (`phase5b_label_predictor_hard_nei_seed42`, 4.86 min, best epoch 4,
  peak 3,014 MiB): validation pipeline abstract-rationalized F1 **0.707 < 0.732** → by the
  pre-declared rule the current model `phase5_label_predictor_seed42` stays.
- **Why it lost (trade-off):** hard-NEI cases wrongly given a verdict 13 → 10 of 16
  (better), but real SUPPORTS/CONTRADICTS called NEI rose 5 → 11 of 102 with selected
  evidence and 5 → 20 of 114 with gold evidence (much worse): the model became
  over-cautious. Gold-mode macro-F1 0.866 → 0.818; selected-mode 0.799 → 0.776.
- **Kept for the record:** its checkpoint (746 MB) and both evaluation folders; the NLI-transfer
  results were identical in both evaluations (same inputs and protocol confirmed).
- **Consequence:** hard NEI remains a reported limitation. A milder variant (e.g. mixing
  random and hard NEI) would be a new experiment and a new decision; not planned.

## D-037 — Phase re-sequencing; HealthVer dev now, HealthVer test locked (2026-10-27, team Phase 6 prompt)
- **Context:** The team's Phase 6 prompt is "compose the two models into one pipeline and
  evaluate on validation (oracle + BM25) and HealthVer". The saved plan had Phase 6 = demo.
- **Chosen:** Phase 6 = pipeline + validation evaluation; **Phase 7 = demo commands**
  (`predict`, `verify-report`, stretch `--search`; P-5 still decides on a web page);
  **Phase 8 = final evaluation** (official SciFact dev once, **HealthVer test** once, the
  real-report set D-028). D-013 left the HealthVer split open; now: **dev** for development
  numbers, **test** locked like SciFact dev. Never tune on HealthVer.

## D-038 — Pipeline contract and Phase 6 evaluation settings (2026-10-27, Phase 6)
- `VeriCitePipeline.verify(claim, sentences)` (no framework): selector → threshold 0.15 →
  best ≤ 3 → label predictor; none kept → NEI with reason `no_evidence_selected` and no
  label-model call; malformed input → `ValueError`; missing checkpoint → `PipelineLoadError`.
- Settings, each labelled in every output: A oracle (cited abstracts), B BM25 top-3
  (k = 3 pre-set; hit_one@3 0.914 in Phase 3), C1 HealthVer dev given evidence, C2 HealthVer
  dev full pipeline. HealthVer snippets are split by `vericite/text.py` (simple rule-based).
- No re-tuning for HealthVer (the selector's low acceptance there is reported, not fixed).

## D-039 — Phase 6 approved (2026-10-27, team, after reviewing docs/PHASE_06_APPROVAL_REVIEW.md)
- Accepted with open items: D1 (corrupted checkpoint raises raw `SafetensorError`, not
  `PipelineLoadError`) to fix with a test early in the next code phase; R1 back up checkpoints.

## D-040 — VeriCite is a standalone upload-and-check application (2026-10-27, team Phase 7 prompt)
- **Context:** The team made the product explicit: a user writes a report in ChatGPT or another
  tool, saves it as a file, and uploads it into VeriCite for citation checking.
- **Chosen:** A standalone local app run from this repository with one documented command. No
  integration with the former research assistant or any other project: no hooks, chat
  endpoint, shared database, plugin or dependency on another repository. No API server of our
  own is needed (the UI calls `check_report` directly); the only external service is the
  Semantic Scholar API for paper lookup.
- **History preserved:** D-004 had already dropped assistant integration (superseding the
  Phase 0 plan of an endpoint + panel in `../autoresearch-ai`). This decision **supersedes**
  D-017's input format (report + separate references CSV → references parsed from the uploaded
  file) and D-037's phase plan from Phase 7 onward (see D-047). P-5 (web page or not) is
  replaced by P-14 (which UI library).

## D-041 — MVP input formats (2026-10-27, Phase 7)
TXT, Markdown, DOCX (standard library: `zipfile` + XML, body paragraphs only; tables, footnotes,
endnotes, comments and text boxes not read, with a warning). Selectable-text PDF **excluded with
current dependencies**; supportable with `pypdf` if P-13 is approved. Scanned PDF / OCR and all
other formats unsupported and rejected with a message. Limits: 5 MB file, 200,000 characters.
Details: `docs/PRODUCT_SPEC.md` §3.

## D-042 — MVP citation style (2026-10-27, Phase 7)
Numeric brackets `[1]`, `[1, 2]`, ranges `[1-3]`/`[1–3]` and mixes, expanded only when
unambiguous (integers, start ≤ end, span ≤ 20, all numbers in the list); numbered reference
list under a References/Bibliography/Sources/Works cited heading; DOI found anywhere in an
entry. Author–year, superscripts, footnotes: report warning + `NEEDS_REVIEW`, never guessed.
Markers are removed before the sentence reaches the model. Details: PRODUCT_SPEC §4.

## D-043 — Verdicts vs processing statuses; edge cases (2026-10-27, Phase 7)
Verdicts (model ran): SUPPORTS, CONTRADICTS, NEI. Statuses: VERIFIED, CITATION_NOT_FOUND,
ABSTRACT_UNAVAILABLE, NEEDS_REVIEW, UNCITED, VERIFICATION_ERROR — exactly one per row; a verdict
only with VERIFIED. CITATION_NOT_FOUND only after an HTTP 404 "not found" answer, worded
"could not be found — possibly fabricated, please check"; network errors and HTTP 429 never
produce it. D-028 labels map as NO_ABSTRACT ≙ ABSTRACT_UNAVAILABLE, WRONG_PAPER ≙ NEEDS_REVIEW
(`title_mismatch`). 13 edge cases: PRODUCT_SPEC §6.

## D-044 — Result contract (2026-10-27, Phase 7)
`ReportCheck` (report file name only, file type, time, version, model checksums, threshold,
warnings, counts, rows) and one `ClaimCitationResult` per (sentence, reference) or uncited
sentence (location, claim sentence, model text, marker, reference number, bibliography text,
paper, retrieval status, abstract provenance, status, verdict, verdict reason, evidence, raw
scores, review reason). Verdict fields are copied from `VerificationResult.to_dict()`.
Details: PRODUCT_SPEC §7.

## D-045 — Privacy and local storage (2026-10-27, Phase 7)
Local only (bind 127.0.0.1). The uploaded report is never written to disk; results stay in
memory until the user exports them. Only DOIs leave the laptop (titles only if P-15). One
SQLite cache `<data_dir>/cache/papers.sqlite` (git-ignored) with paper metadata and abstracts
only; cleared by `python -m vericite clear-cache` or a button. No telemetry (Streamlit usage
statistics off if P-14). Logs hold counts and codes, never report sentences. An optional
Semantic Scholar API key is read from `SEMANTIC_SCHOLAR_API_KEY` (environment or the
git-ignored `.env`; the team added one on 2026-10-27), never stored in the repository or logged.
The `.env` currently also holds unrelated keys copied from another project (OpenAI, Tavily,
database); VeriCite never reads them — the team is advised to remove them.

## D-046 — The pipeline call contract later phases must use (2026-10-27, Phase 7)
`vericite.pipeline.VeriCitePipeline.load(selector_dir, label_dir, device)` and
`.verify(claim, sentences) -> VerificationResult`; non-SciFact text split with
`vericite.text.split_sentences`; threshold and max length read from the checkpoint JSON files;
device chosen by the caller (CUDA if available, else CPU); commands run from the repository
root. Known gap D1 (corrupted checkpoint not wrapped) is fixed first in Phase 8. Full trace:
PHASE_07.md §1.

## D-047 — Phase 8–13 plan (2026-10-27, Phase 7; supersedes D-037 from Phase 7 on)
8 report reading & citation mapping · 9 paper lookup & abstracts · 10 report-check engine &
export · 11 **final held-out evaluation** (SciFact dev, HealthVer test, D-028 set — once, frozen)
· 12 standalone app (Streamlit if P-14) · 13 hardening, documentation, release. The final
evaluation comes before the UI so the science is frozen first. No model training planned.
Acceptance tests per phase: PHASE_07.md §6.

## D-048 — Phase 7 approved (2026-10-27, team)

## D-049 — PDF stays excluded (2026-10-27, team; resolves P-13)
- **Chosen:** no `pypdf`; `.pdf` uploads are rejected with a clear message and the documented
  reason: reading PDF text needs a library that is not among the approved dependencies, and
  even then page layout (columns, hyphenation, headers) makes citation parsing unreliable.
  The user is asked to save the report as DOCX, Markdown or TXT instead (ChatGPT exports
  these). Scanned PDFs / OCR remain out of scope. Supersedes the "if P-13" parts of D-041.

## D-050 — Phase 8 = upload and text extraction + D1 fix; citation mapping moves to Phase 9 (2026-10-27, team Phase 8 prompt)
- **Context:** D-047 put report reading *and* citation mapping in Phase 8. The team's Phase 8
  prompt limits it to file upload and text extraction (structured text + preview, no citation
  parsing, no lookup, no models). The team also chose to include the D1 fix here.
- **Chosen:** Phase 8 = extraction + D1. Citation and reference mapping becomes Phase 9;
  the later D-047 phases each move one step (10 paper lookup, 11 engine & export, 12 final
  held-out evaluation, 13 app, 14 hardening/release) unless the team merges phases later.
  Recorded here so the shift is not silent.

## D-051 — Extraction design (2026-10-27, Phase 8)
- `extract_upload(filename, data)` works on bytes in memory: no temporary files, nothing
  written. The file name is reduced to its last component and used only for the extension and
  display. DOCX via standard library with a 20 MB uncompressed limit and DOCTYPE rejection.
- Each block keeps `text` exactly as extracted (only `\r\n` → `\n`) and a `normalized_text`
  that only collapses whitespace. Markdown syntax is **not** stripped (refines D-041, which said
  link targets would be removed: stripping `[text](url)` could destroy markers like `[1](…)`).
- DOCX tables, footnotes and text boxes are skipped with explicit warnings; no page numbers
  exist for supported formats. No new dependency was added in Phase 8.
- D1 fixed: `VeriCitePipeline.load` wraps every loading failure in `PipelineLoadError`.

## D-052 — Phase 8 approved (2026-10-27, team)
- An early demo frontend (Streamlit: report preview + claim/abstract verify) was discussed and
  chosen in principle, then **stopped by the team before anything was installed or built**.
  P-14 therefore stays open; no UI work is approved.

## D-053 — Citation and reference mapping rules (2026-10-27, Phase 9)
- **Markers:** a bracket holding only 1–3 digit numbers with commas and/or one dash per part —
  `[1]`, `[1, 2]`, `[1-3]`, `[1–3]`, `[1, 3-4]`. So `[2024]`, `[1.2]`, `[n=12]` are not
  citations, and a bracket glued to a word on both sides (`x[1]=3`) is treated as code.
  Ranges expand only if start ≤ end, the span is ≤ 20, and (when a numbered list exists) every
  number is in it; otherwise the whole marker is `NEEDS_REVIEW` / `ambiguous_marker` — never
  half-expanded.
- **Sentences:** a citation-aware splitter (the general `vericite/text.py` splitter
  mis-attributes markers placed after a full stop): `claim [1].` and `claim.[1]` belong to the
  claim; `claim. [1] Next` is `ambiguous_sentence_attribution` (review), the review row shows both
  candidate sentences, and the earlier sentence is not called UNCITED.
- **Matching:** only by the numeric key; one row per (sentence, reference number); repeated
  numbers in a sentence → one row + `duplicate_marker` warning. Review reasons:
  `no_reference_list`, `unsupported_reference_format`, `marker_without_reference`,
  `duplicate_reference_number`, `empty_reference`, `ambiguous_marker`,
  `ambiguous_sentence_attribution`, `unsupported_citation_style`.
- **Reference list:** the last heading named References / Reference list / Bibliography /
  Sources / Works cited / Literature cited (with `#`, `**`, numbering or a colon), or such a first
  line of a text block; ends at the next heading. Entries `[n]`, `n.`, `n)`; other lines continue
  the previous entry; raw text kept exactly. DOI found anywhere (balanced parentheses kept,
  trailing punctuation dropped), normalised to lower case for lookup. Title only when marked by
  quotes, Markdown italics or "(YYYY). Title." — otherwise `None`.
- **Status at this stage:** `None` = mapped, waiting for lookup; `NEEDS_REVIEW`; `UNCITED` (a
  sentence of ≥ 4 words ending in . ! ? with no citation; titles and fragments skipped).
  A reference **without a DOI stays mapped** here — `no_identifier` is decided by paper lookup
  (Phase 10), where P-15 (title lookup) applies.
- **Report warnings:** `no_reference_list`, `unsupported_reference_format`,
  `unnumbered_reference_lines`, `marker_without_reference`, `duplicate_reference_number`,
  `empty_reference`, `reference_numbering_gap`, `duplicate_reference` (same DOI twice),
  `uncited_reference`, `duplicate_marker`, `unsupported_citation_style`,
  `ambiguous_sentence_attribution`.

## D-054 — Title-based paper lookup when a reference has no DOI (2026-10-27, team; resolves P-15, approved in principle)
- **Scope:** used only in paper lookup (Phase 10); Phases 8 and 9 are unchanged.
- **Rules (from the team's decision):**
  1. DOI lookup always comes first.
  2. Without a DOI, look up by title **only if** Phase 9 extracted the title reliably
     (`ReferenceEntry.title` set from quotes, Markdown italics or "(YYYY). Title.").
  3. Request title, DOI, year, authors, abstract and URL of candidate papers where available.
  4. Validate each candidate against the reference's own metadata (title similarity, and year
     and author names when the reference contains them).
  5. Never accept a weak or ambiguous match automatically.
  6. Several plausible candidates → `NEEDS_REVIEW` (`ambiguous_match`), candidates listed.
  7. No reliable title (and no DOI) → `NEEDS_REVIEW` (`no_identifier`).
  8. Never invent or "repair" titles, DOIs or publication details (no AI guessing).
  9. Send **only the extracted title** to Semantic Scholar — never report text, claim sentences,
     other reference entries or the whole reference list. (Year/author checks happen locally.)
  10. External API use and privacy are documented (PRODUCT_SPEC §8–§9, README).
  11. Tests use mocked API responses only; the suite never needs the network.
  12. Failed requests (network error, timeout, HTTP 429/5xx) stay separate from papers that
      genuinely cannot be found: only a successful "no match" answer can lead to
      `CITATION_NOT_FOUND`; failures give `ABSTRACT_UNAVAILABLE` (`network_unavailable` /
      `rate_limited`).
- **Exact similarity thresholds** for "confident" vs "weak" matches are set and justified in
  Phase 10 with test cases, and recorded as a decision there.
- **Privacy consequence:** for references without a DOI, the paper's title (public bibliographic
  information, not the user's writing) is sent to Semantic Scholar. Supersedes the "titles only if
  P-15" wording in D-045 and PRODUCT_SPEC.

## D-055 — Phase 9 approved (2026-10-27, team)

## D-058 — Phase 10 approved (2026-10-27, team)

## D-056 — Paper lookup: one provider, documented endpoints only, success-only cache (2026-10-27, Phase 10)
- **Provider:** Semantic Scholar Academic Graph API only (no fallback; a second source stays P-16).
  Read from the official sources on 2026-10-27, not from memory:
  `https://api.semanticscholar.org/graph/v1/swagger.json` and `https://www.semanticscholar.org/product/api`.
- **Endpoints used:**
  `GET /graph/v1/paper/DOI:<doi>?fields=…` (one paper; HTTP 404 when unknown) and
  `GET /graph/v1/paper/search?query=<title>&limit=5&fields=…` (`{total, offset, next, data}`;
  documented "total=0 … data is a list of 0 papers" when nothing matches).
  `/paper/search/match` is **not** used: it returns only the single best match, so ambiguity
  (D-054 rule 6) could not be seen.
- **Fields:** `paperId,title,abstract,year,authors,externalIds,url` (D-054 rule 3).
- **Key:** optional `SEMANTIC_SCHOLAR_API_KEY` (environment, then `.env`), sent only as the
  documented `x-api-key` header; never in URLs, output, logs or the cache (tested).
- **Rate limits (documented):** keyless requests share 1000 req/s among all unauthenticated users;
  "the introductory rate limit for an API key is 1 RPS"; "requests may also be further throttled
  during periods of heavy use". So: at least 1.1 s between requests; at most 4 attempts on
  timeout/network error/429/5xx with back-off 2, 4, 8 s or `Retry-After` (capped at 30 s); other
  HTTP errors are not retried. Timeout 20 s.
- **Outcomes kept apart:** found / not found (DOI 404, or a successful search with no usable
  candidate) / failed (`network_unavailable`, `rate_limited`, `service_error`,
  `malformed_response`). Only "not found" can give `CITATION_NOT_FOUND`; failures give
  `ABSTRACT_UNAVAILABLE` and are retried on the next run.
- **Cache:** SQLite `<data_dir>/cache/papers.sqlite` (git-ignored), keys `doi:<lower doi>` /
  `title:<normalised title>`, 30-day expiry, stores only successful answers that found something
  (never failures, never not-found, never keys, headers or report text). `--refresh` bypasses it;
  `clear-cache` deletes it. Within one run each key is asked once (duplicates share the answer).
- **Offline:** `--offline` sends nothing (cache and `--abstracts` file only); `--abstracts` file
  entries are marked `source: user_file`.
- **Statuses when DOI and title disagree:** DOI found but its title clearly differs from the
  reference → `NEEDS_REVIEW` (`title_mismatch`); DOI unknown but the title matches a paper →
  `NEEDS_REVIEW` (`doi_not_found_title_matched`), never silently swapped.

## D-057 — Title-match thresholds (2026-10-27, Phase 10; required by D-054)
Similarity = `difflib.SequenceMatcher` ratio of the two normalised titles (NFKD, accents removed,
lower case, only letters/digits, spaces collapsed). Measured on hand-made title pairs (TEST_LOG run 94):

| Pair | Similarity |
|---|---|
| identical; differing only in case/punctuation/accents | 1.000 |
| one character changed | 0.994 |
| one word changed / two words changed | 0.924 / 0.924 |
| subtitle added | 0.839 |
| same topic, different paper | 0.524 |
| unrelated | 0.164 |

- **CONFIDENT ≥ 0.97** — only typo-level differences are accepted automatically, and only if it is
  the *only* plausible candidate, its year is within ±1 of the cited year and no author
  disagreement is found (any returned surname in the reference counts as agreement; unknown is allowed).
- **PLAUSIBLE ≥ 0.90** (and no year conflict) — could be the cited paper; if not confident, or if
  there are two or more, → `NEEDS_REVIEW` `ambiguous_match` with all plausible candidates listed.
- **WEAK ≥ 0.75** — shown for review (`ambiguous_match`), never auto-picked; below 0.75 a candidate
  is ignored, and if none remain → `CITATION_NOT_FOUND` (`title_not_found`).
- **DOI hit check:** with a reliable cited title, the returned title must reach WEAK (0.75); without
  one, ≥ 50% of the returned title's 4+-letter words must appear in the reference text; otherwise
  `title_mismatch`.
- **Consequence (deliberately conservative):** an added subtitle (0.839) or one changed word (0.924)
  goes to review rather than being accepted. Wrong acceptance would verify a claim against the wrong
  abstract; review only costs the user a click.

## D-059 — Report-check engine design (2026-10-27, Phase 11)
- **One orchestrator:** `vericite/report/check.py` `check_mapping(mapping, resolver, pipeline, models)`
  takes the parsed report (Phase 9 `ReportMapping`), runs paper lookup (Phase 10 `lookup_mapping`),
  then `verify_rows`, and returns a `ReportCheck`. File reading stays in the CLI
  (`extract_upload` + `map_citations`), model loading in `load_models`, formatting in `to_dict()`.
- **Exactly the Phase 6 models:** `load_models` uses `VeriCitePipeline.load` on
  `phase4_rationale_selector_seed42` / `phase5_label_predictor_seed42` (names imported from
  `pipeline_experiment`), records their SHA-256 (equal to the Phase 6 fingerprints), threshold 0.15,
  ≤3 evidence sentences, max length 256 and the device. Nothing in the ML path is re-implemented.
- **What the model sees:** only rows whose status is still `None` after lookup; input = the claim
  with markers removed + the sentences of that row's one abstract, exactly as split in Phase 10.
  Never several abstracts at once. `[1, 2]` → two separate runs.
- **Statuses added for this step:** `VERIFIED` (model ran); `VERIFICATION_ERROR` with reason
  `model_unavailable` (checkpoints/torch missing or `PipelineLoadError`), `invalid_input` (empty claim
  text or abstract sentence; checked before any call) or `unexpected_error (<ExceptionType>)` (that
  row only; the rest continue). A model never substitutes for a missing one: no checkpoints → no verdicts.
- **Shared result for identical inputs:** a dict keyed by the full input (claim text, tuple of
  abstract sentences) within one run; same claim + same abstract → one call, result copied to each row.
  No cache across runs (model outputs are not stored on disk).
- **Scores:** `scores` = `VerificationResult.probabilities` unchanged (softmax of the label model on the
  selected evidence); `null` when no evidence was selected or no verdict. The output carries
  `score_note`: raw, not calibrated, not a probability of truth. The word "confidence" is not used.
- **Audit fields:** `checked_at` (UTC), `vericite_version`, `git_commit` (short hash or null),
  `models`, `model_calls`, `references`, `resolutions` (incl. abstract text and provenance).
- **CLI:** `python -m vericite check-report <file> [--offline] [--abstracts f] [--refresh]
  [--device cpu|cuda] [--output f.json]`; exit 0 done, 2 unreadable file, 3 done but models not
  installed (message on stderr). JSON only: the team's Phase 11 prompt did not ask for CSV, so CSV
  export is left to the app phase (Phase 13) and noted as open.

## D-060 — Phase 11 approved (2026-10-27, team)
- After a read-only approval review (verdict READY FOR TEAM APPROVAL): all 12 checks passed; 270 passed /
  1 skipped (live API); the real-checkpoint integration test ran and passed; Phase 6 outputs unchanged;
  CLI output reproduced. Seven small open items recorded in `PROJECT_STATE.json`
  (`open_items_from_phase11_review`), not fixed in this approval.

## D-061 — Local app with Streamlit (2026-10-27, team; resolves P-14)
- **Chosen by the team** at the start of Phase 12: Streamlit (Phase 7's recommendation) over a
  standard-library web page. `streamlit==1.66.1` added to `requirements.txt` with its reason; the
  install added only new packages (pip freeze before/after: torch, transformers, scikit-learn,
  sentencepiece unchanged).
- **Shape:** `vericite/app/logic.py` (plain functions: upload, preview tables, lookup, candidate choice,
  verification, summary, filters, row details, CSV/Markdown/JSON export, cache housekeeping) and
  `vericite/app/streamlit_app.py` (a thin page that only calls them). Start: `python -m vericite app`.
- **Local only:** `--server.address 127.0.0.1`, `--browser.gatherUsageStats false` in the command and in
  `.streamlit/config.toml`; upload limit 5 MB (same as the extractor). No accounts, no cloud, no chat,
  no other project.
- **Uploads stay in memory:** Streamlit's server stores uploads in `MemoryUploadedFileManager`
  (checked in the installed source, `streamlit/web/server/server.py`); VeriCite never writes them.
  Results exist only in the session until downloaded. The paper cache is the only file written.
- **Results shown** with one "Result" value per row: the verdict (SUPPORTS / CONTRADICTS / NEI) when
  the model ran, otherwise the status; `NEEDS_REVIEW` with reason `unsupported_citation_style` is shown
  as `UNSUPPORTED_CITATION_STYLE` (display only; the stored status is unchanged). NEI is the
  "not enough information" verdict. Counts only — no overall accuracy or report score.
- **Exports:** CSV (UTF-8 with BOM so Excel shows Greek letters; one row per sentence-reference pair or
  uncited sentence), a readable Markdown summary, and the full JSON. No API key, no cache path, no
  machine path.
- **Models** are loaded once per app run and device (`st.cache_resource`); a failed load is not
  cached, and the other steps' results stay on the page.
- **Phase 11 review items fixed here** (they affect what is exported): #1 `git_commit` now ends in
  `-dirty` when tracked files have uncommitted changes; #2 a model-load failure no longer puts the
  absolute checkpoint path in results (`<checkpoint_dir>`); #6 unused import removed. `check.py` also gains
  `verify_mapping` (verification on an already looked-up mapping) and `default_device`; Phase 11
  behaviour is unchanged (its tests pass unmodified).

## D-062 — Phase renumbering: app = Phase 12, final held-out evaluation = Phase 13 (2026-10-27, team)
- The team's Phase 12 prompt builds the app; the plan (D-050) had Phase 12 = final evaluation.
  Chosen: follow the prompt. **12 app · 13 final held-out evaluation (SciFact dev, HealthVer test,
  D-028 set; once, frozen) · 14 hardening, documentation, release.** The app reads no held-out data,
  so the order does not affect the evaluation.

## D-063 — Users may choose among lookup candidates (2026-10-27, team; resolves P-17)
- For references in `NEEDS_REVIEW` with candidates (`ambiguous_match`, `title_mismatch`,
  `doi_not_found_title_matched`), the app lists them; the default is "Keep for review". A chosen paper
  goes through the normal abstract handling (no abstract → `ABSTRACT_UNAVAILABLE`) and is then verified
  like any resolved pair. Its provenance records `selected_by: user`, `candidate_index`,
  `review_reason_before`; tables and exports show "paper chosen by: you (candidate choice)".
- Implementation: `vericite/lookup/resolve.py` `select_candidate`; resolutions keep the full candidate
  records (`candidate_papers`, from the same lookup — no new request). Only that reference's
  lookup-review rows change; Phase 9 review rows never do (tested).

## D-064 — Phase 12 approval-review fixes (2026-10-27, team: "fix B1 and R1-R6")
- **B1** A model-load failure is reported as "cannot load <model>: <ErrorType> (<file name>)" (or "no usable
  CUDA GPU; try the cpu device"); the chained error text, which repeated the path in escaped form with the
  Windows user name, is no longer used (`check.load_failure_cause`). Tests now check for the user name itself.
- **R1** Summary counts every row: pairs + cited sentences without a single reference (`ambiguous_marker`,
  author-year) + uncited = rows; the extra group is named in the page and the Markdown export.
- **R2** Upload change detection uses Streamlit's `file_id`, not name + size.
- **R3** CSV text cells starting with `=`, `+`, `-`, `@`, tab or carriage return get a leading `'`.
- **R4** All report, reference and paper text shown with Markdown (page, expander labels, radio labels,
  errors, Markdown export) is escaped character by character (`logic.md`): no links, remote images, math,
  headings or tables can come from a report. The paper link is shown only for semanticscholar.org URLs.
- **R5** `git_commit` marks `-dirty` for untracked (not git-ignored) files too.
- **R6** Changing a candidate choice clears earlier results until Verify is pressed again.

## D-065 — Phase 12 approved (2026-10-27, team)
- Approved after the approval review and its fixes (D-064); suite 311 passed / 1 skipped (live API).
- Approved **before** the manual real-browser run; that run stays a pending manual check for a teammate.

## D-066 — Reference heading inside a paragraph (2026-10-27, bug fix after a team test)
- **Found by the team:** a ChatGPT report pasted into a .txt file had "References" on the line right
  after the conclusion (no blank line), so it sat inside a paragraph. Only a paragraph's first line was
  checked, so no reference list was found: 0 references, every citation `NEEDS_REVIEW` (`no_reference_list`).
- **Fix (`references.find_section_start`, `mapping.body_blocks`):** a reference heading may also be a line
  inside a paragraph, but only when a numbered entry follows directly (so a stray "Sources" line in the
  text is not a heading); the lines above it stay report text and keep their citations; offsets unchanged.
  Tests: 3 new in `test_citation_mapping.py` (each needed: removing the search, the guard or the kept text
  fails a test). Changes a Phase 9 rule (D-053) in a way that only adds recognised cases.

## D-067 — PubMed as the second abstract source (2026-10-27, team: "add PubMed as second abstract source"; resolves P-16)
- **Why:** on the team's first real ChatGPT report, Semantic Scholar had the papers but no abstract for 3 of 5
  references (JAMA, Cochrane) and rate-limited a 4th, so only 1 reference could be verified.
- **Sources read, not memory:** NLM Data Guide `dataguide.nlm.nih.gov/eutilities/utilities.html` (base URL;
  ESearch db+term, retmode json; EFetch db+id, retmode xml; "do not post more than three URL requests per
  second"; tool/email optional) and PubMed Help (field `[aid]` includes DOIs; quote the DOI; no "doi.org/").
  The NCBI Bookshelf pages answered only with a browser check, so the API-key option was **not** verified and
  is not used. Response shapes observed live (TEST_LOG run 140).
- **When PubMed is asked (by DOI only):** (1) Semantic Scholar found the paper but has no abstract;
  (2) Semantic Scholar does not know the DOI; (3) Semantic Scholar failed. Never for title-only references.
- **Acceptance:** exactly one PMID for the DOI, the record's own DOI equal to it, and (when filling an abstract)
  its title close to the known one (similarity >= 0.75, D-057). Several PMIDs or a different DOI = not found.
- **Statuses:** `CITATION_NOT_FOUND` now needs "not found" from **both** sources; if one says not found and the
  other fails, the row is `ABSTRACT_UNAVAILABLE` with the failure reason (retry later). A PubMed failure while
  filling an abstract is reported the same way.
- **Abstract text:** the `AbstractText` parts in order, without their labels (CONTEXT, RESULTS, …); labels are
  kept in provenance `abstract_sections`. Provenance: `provider: pubmed`, `pmid`, `source` (`pubmed_api` or
  `cache`), `metadata_provider` when the paper came from Semantic Scholar.
- **Limits and privacy:** >= 0.4 s between PubMed requests; same retry rules (vericite/lookup/http.py, shared
  with Semantic Scholar); successes cached under `pubmed:doi:<doi>`; `tool=vericite`, **no e-mail address** is
  sent. Only DOIs (search) and the PMID PubMed returned (fetch) go to NCBI. Offline mode asks nothing.
- **Code:** `vericite/lookup/pubmed.py` (new), `vericite/lookup/http.py` (shared client code moved out of
  `semantic_scholar.py`, behaviour unchanged), `resolve.py` (`complete_abstract`, `_pubmed_paper`;
  `select_candidate(..., resolver)` fills a chosen candidate's abstract too).

## D-068 — Readable, verifiable Markdown export (2026-10-27, team: output "should be more readable and more verifiable")
- **Layout:** title, limitations, an "At a glance" table (one line per sentence–reference pair: sentence,
  citation, result), then "Check these first" (CONTRADICTS, not found, review, NEI, unavailable, errors),
  then "Supported", then uncited sentences as one list, then "About this check" (score note, models).
- **Verifiable:** each pair shows the sentence as a quote, the reference as written, the paper found with
  links **built by VeriCite from identifiers** (doi.org, PubMed by PMID, Semantic Scholar by paper id —
  never URLs from the report), where the abstract came from in words ("PubMed, PMID …, retrieved …, from
  the local cache"), the evidence sentences as quotes with their numbers, and the raw scores.
- **Plain language:** reason codes (`no_abstract_published`, `evidence_selected`, …) are replaced by sentences
  (`logic.reason_text`, reusing the Phase 9 `REVIEW_TEXT`); internal codes no longer appear. The page's row
  panel uses the same texts, source names and links.
- **Escaping narrowed (refines D-064 R4):** only `\ ` `` ` `` `* _ ~ < > | $` and the `](` sequence are
  escaped. `[1]`, brackets, full stops, colons and hyphens stay readable; no link, image, HTML, table or math
  can still be injected (tests check for a working `](` link and an unescaped `<`).
- **PubMed glued sentences:** some PubMed abstracts lack the space after a full stop ("(4%).There is"), which
  merged several sentences into one evidence "sentence". A space is added only after . ! ? that follows a
  lower-case letter, digit, `)`, `%` or `]` and precedes a capitalised word; numbers like 0.95 and "U.S." are
  untouched. Applied when parsing PubMed and again when an abstract is used, so older cached copies are fixed.

## D-069 — Calibrated confidence by temperature scaling (2026-10-27, team: "do this ... in order")
- **What:** one temperature T divides the label model's logits before the softmax (computed from the stored
  softmax: softmax(log p / T)). The top label never changes, so **verdicts are unchanged**; only the
  confidence shown changes. No retraining; the Phase 6 pipeline (D-046) is untouched — scaling is applied
  afterwards in `report/check.py` and stored separately (`calibrated_scores`; raw `scores` unchanged).
- **Data (development only):** Phase 6 outputs of the SciFact **validation** split and HealthVer **dev**.
  SciFact dev and HealthVer test stay locked (D-005, D-037).
- **Rule fixed before the numbers were seen:** use in the app only if the out-of-fold ECE (5 folds grouped by
  claim) improves and HealthVer dev ECE does not get worse.
- **Disclosure — pool changed after seeing results:** the pool fixed in advance was settings A+B (215 pairs; B =
  BM25-retrieved, mostly uncited abstracts, 44 % accuracy). It passed the rule (out-of-fold ECE 0.485 → 0.042,
  HealthVer dev 0.303 → 0.188) but gave T = 10.6, squeezing every confidence into about 33–60 % and making
  HealthVer dev underconfident (mean confidence 48 % vs 66 % accuracy). The team then chose pool A only (claim vs
  its **cited** paper, 118 pairs, 79 % accuracy) — the situation the app is used in: **T = 2.63**, out-of-fold
  ECE 0.177 → 0.082, HealthVer dev 0.303 → 0.165 (passes the rule). Both results are kept in
  `reports/generated/experiments/calibration_label_predictor/metrics.json`; Phase 13 measures the frozen T on
  held-out data, which is the unbiased test of this choice.
- **Bound to the model:** `configs/calibration.json` (committed) holds T, the label model's SHA-256 and the
  measured ECE; it is applied only when the loaded label model has that SHA-256 and `use_in_app` is true.
- **Shown as:** "confidence 92 % (calibrated)" next to a verdict (page, CSV `calibrated_confidence`, Markdown),
  with the measured ECE in "About this check"; raw scores stay visible and labelled "not calibrated". No
  confidence for NEI without selected evidence (the label model did not run). The limitations notice says
  confidence can still be too high on other kinds of claims (HealthVer dev: 82 % mean confidence vs 66 %
  accuracy after scaling).
- **Commands:** `python -m vericite calibrate`; figure `python scripts/plot_reliability.py`
  (reports/generated/figures/reliability_label_predictor.png).

## D-070 — Demo features: highlighted report, one-file HTML export, folder check (2026-10-27, team)
- **Highlighted report** (`logic.highlighted_blocks`, `html_export.report_view`): the report's own text with each
  cited sentence coloured by its result and numbered like the result rows; a sentence citing several papers takes
  the most serious of its results; uncited sentences get a dotted underline. Positions come from the Phase 9
  character offsets, so the shown text is exactly the extracted text (tested). In the app it is drawn with
  `st.html` (Streamlit sanitises with DOMPurify and runs no JavaScript) after our own escaping.
- **HTML export** (`vericite/app/html_export.py`): one file, inline CSS, light and dark colours, no scripts and no
  external resources; overview table, highlighted report, cards per pair (claim, reference, paper with links,
  abstract source, verdict and calibrated confidence, evidence, raw scores), uncited list, "About this check".
  Every report/paper text is HTML-escaped; links are built from identifiers and percent-encoded. Results are
  written as words, never colour alone. Clicking a highlighted sentence jumps to its card (`#pair-n`).
- **Folder check** (`python -m vericite check-folder <folder>`, `vericite/app/batch.py`): every .txt/.md/.docx
  (not recursive), one model load, one shared resolver (a DOI cited in several reports is looked up once); four
  exports per report (names include the file type so `a.md` and `a.txt` do not collide) plus `summary.csv` and
  `summary.md` with result counts and reference outcomes per report (`refs_cited`, found with abstract, not found,
  wrong paper, need review, no abstract, lookup failed) and a TOTAL row. A failing file never stops the others.
  Default output `reports/generated/batch/<folder>` (git-ignored). Exit 0 / 2 (no reports, bad abstracts file) /
  3 (no models).
- **Not verified in a real browser:** the in-app jump from a highlighted sentence to its row (`#pair-n` anchors
  before each expander); the exported HTML's jumps are checked by parsing (every link has a target).

## D-071 — Label predictor retrained on SciFact + HealthVer train: NOT adopted (2026-10-28, team: "do 1 2 and 4")
- **Training:** SciFact train label examples (1,049, unchanged) + all HealthVer **train** pairs (10,590; HealthVer
  NEI snippets exempt from the SciFact-only D-015 rule via `source: healthver`); Phase 5 settings, 3 epochs, epoch
  chosen on SciFact validation (gold evidence): epoch 1 0.861, **epoch 2 0.870**, epoch 3 0.850 (overfitting, so more
  epochs were not tried); 44 min on the laptop GPU, peak 3,818 MiB. Checkpoint
  `checkpoints/finetuned/label_predictor_scifact_healthver_seed42` (kept, not used).
- **Adoption rule fixed before training:** SciFact validation pipeline abstract-rationalized F1 may drop by at most
  0.01 **and** HealthVer dev pipeline macro-F1 must rise by at least 0.02.
- **Result:**

  | | Phase 5 model | Retrained |
  |---|---|---|
  | SciFact val, gold evidence macro-F1 | 0.866 | 0.870 |
  | SciFact val, selected evidence macro-F1 | 0.799 | 0.785 |
  | **SciFact val, pipeline abstract-rationalized F1** | **0.732** | **0.703 (−0.029)** |
  | HealthVer dev, given evidence macro-F1 | 0.574 | 0.831 (+0.257) |
  | **HealthVer dev, pipeline macro-F1** | **0.456** | **0.497 (+0.041)** |

  The SciFact condition fails (−0.029 > 0.01), so **the Phase 5 model stays in use** (calibration, error rates and
  Phase 13 unchanged). The HealthVer gain is large but mostly out of reach in the pipeline because the selector
  (trained on SciFact) chooses no evidence for 1,588 of 1,917 HealthVer dev pairs.
- **The reported vitamin D error is not fixed by retraining:** the retrained model still says CONTRADICTS (0.76,
  was 0.94); sentence 8 alone is still CONTRADICTS 0.89. D-072 (warning) and D-073 (AI second check) address it.
- **Code kept:** `python -m vericite build-mixed-label-data`, `configs/label_predictor_mixed.json`,
  `python -m vericite evaluate-healthver-dev --label-model <name>` (reproduces Phase 6 exactly for the old model).

## D-072 — Statistical consistency warning (2026-10-28, team: "do 1 2 and 4 in order")
- **Why:** the model called "no statistically significant reduction in falls" CONTRADICTED by "decreased the odds
  ... by 1% ... not statistically significant" (team's vitamin D report). Scored alone, that sentence gives
  CONTRADICTS 79 %, while "no significant effect on ... falls" gives SUPPORTS 84 %: the model follows the word
  "decreased", not the statistics.
- **Measured first (corrects an earlier figure):** my first count of non-significance wording used a regex that also
  matched words ending in "-ns" (patie**ns**…) and was inflated (51 → **9** SciFact validation pairs; training data
  307 → **40** SciFact, 2,867 → **134** HealthVer). Corrected: error rate with such evidence 3/9 (SciFact validation)
  and 3/5 (HealthVer dev) vs 20 % / 34 % elsewhere — higher, but rare. TEST_LOG run 170.
- **Rule kept (warning only, verdict never changed):** CONTRADICTS + a claim saying there was no (significant)
  effect + evidence reporting a non-significant result → "Likely misread …", row listed first. On 447 development
  verdicts it fired 0 times (no false alarms, no further confirmation); kept because it catches the reported case.
- **Rules rejected by the data:** "SUPPORTS for a 'significant' claim with non-significant evidence" never fired;
  "any CONTRADICTS with non-significant evidence" was wrong 5/11 vs 51/143 overall — not predictive.
- **General note added instead (data-backed):** with every CONTRADICTS / SUPPORTS verdict, how often that kind of
  verdict was wrong on development data (CONTRADICTS 51/143 = 36 %, SUPPORTS 68/275 = 25 %; Phase 5 label model —
  recompute if the model changes).

## D-073 — AI second check by OpenAI for doubtful verdicts (2026-10-28, team choices asked and answered)
- **Team choices:** provider OpenAI; automatic for doubtful rows when switched on; the AI's label **replaces** the
  verdict when they disagree. Implemented with safeguards: **off by default** (app checkbox, `--ai-judge` flag);
  replacement only if every sentence the AI quotes is found in the abstract; the model's verdict kept in
  `model_verdict` and shown; calibrated confidence hidden for replaced verdicts (it describes the model).
- **Doubtful:** model verdict CONTRADICTS or NEI, a D-072 warning, or calibrated confidence < 70 %. Others never sent.
- **API, from OpenAI's official OpenAPI specification** (github.com/openai/openai-openapi v2.3.0; the docs site
  answered 403): `POST https://api.openai.com/v1/responses`, bearer key, `text.format` json_schema with
  `strict: true`, answer read from `output[].content[]` items of type `output_text` (the `output_text` field is
  SDK-only). `store` defaults to true (kept ≥ 30 days) → VeriCite sends **`store: false`**. Model: `OPENAI_MODEL` from
  `.env` (here gpt-4o-mini, listed in the spec) or `VERICITE_JUDGE_MODEL`.
- **Privacy change (supersedes the "never send report text" invariant only when switched on):** each doubtful row's
  claim sentence and its paper's abstract go to OpenAI. The key is only in the Authorization header; nothing else
  of the report is sent (tested). Offline mode never uses it.
- **First real run (team's vitamin D report, 4 doubtful rows):** corrected the misread CONTRADICTS to SUPPORTS
  (quotes found), changed one NEI to SUPPORTS (quotes found), and was **blocked** once — it answered CONTRADICTS for a
  sentence the abstract does not address, with paraphrased (not found) quotes, so NEI was kept. One report is not an
  accuracy result; the combined system is not yet measured on development data.
- **Evaluation consequence:** Phase 13 must report both the model alone and model + AI second check.

## D-074 — AI second check on by default for the demo; key only in .env (2026-10-28, team)
- **Team request:** "add the llm api key as verifier dont show on frontend but after verification by our model the
  llm also check and after both verification it will show to the frontend".
- **Now:** no switch and no key field in the app. The key is read only from `.env` (never shown, logged or exported).
  After VeriCite's model has verified the pairs, the OpenAI check runs on **every verified pair** (`VERICITE_AI_CHECK`
  = `all`, default; `doubtful` or `off` possible in `.env`), and the results page appears after both steps. The
  D-073 safeguards are unchanged: the AI replaces a verdict only when it disagrees **and** every sentence it quotes is
  in the abstract; the model's verdict stays in `model_verdict`.
- **Kept visible on purpose:** one line per changed verdict ("AI second check … said SUPPORTS … VeriCite's model said
  CONTRADICTS") and one summary line, plus the privacy note. Hiding that an outside AI decided a verdict, or that
  report text leaves the laptop, would mislead users and examiners.
- **Privacy consequence (supersedes D-045 for this case):** with an OpenAI key in `.env`, every verified sentence and its
  abstract are sent to OpenAI (`store: false`). `VERICITE_AI_CHECK=off` restores fully local checking.
- **Command line:** `--ai-judge` stays an explicit flag (batch runs and evaluations never send text by surprise).
- **Tests can never call OpenAI:** `tests/conftest.py` sets `VERICITE_AI_CHECK=off` and a blank key for every test;
  page tests install a fake judge.
- **Real run (team's vitamin D report):** model then AI on all 7 pairs; 5 agreements, the misread CONTRADICTS → SUPPORTS,
  one NEI → SUPPORTS (quotes found in both changes).
- **Evaluation:** what the app now shows is the combined system (model + AI). Phase 13 must evaluate it as such,
  next to the model alone.

## D-075 — Combined system measured on development data (2026-10-28, team: "run the combined system evaluation")
- **Run:** `python -m vericite evaluate-ai-check` — SciFact validation, every claim with its cited abstracts (187 pairs),
  and a fixed random sample (seed 42) of 500 of the 1,917 HealthVer dev pairs; Phase 5 model through the Phase 6
  pipeline, calibration and consistency warning as in the app; OpenAI gpt-4o-mini on every pair (687 requests, 0
  failures); the app's own replacement rule (`judge.decide`). The model-alone numbers reproduce Phase 6 exactly
  (SciFact 0.802 / 0.799). SciFact dev and HealthVer test not opened.
- **Result (accuracy / macro-F1):** SciFact validation — model 0.802 / 0.799, model + AI (all) 0.775 / 0.771, model + AI
  (doubtful) 0.781 / 0.778, AI alone 0.791 / 0.784; the AI fixed 17 and broke 22 verdicts (mostly true NEI → SUPPORTS:
  22 vs 9). HealthVer dev sample — model 0.610 / 0.472, model + AI (all) 0.708 / 0.660, (doubtful) 0.706 / 0.656, AI
  alone 0.714 / 0.664; fixed 76, broke 27.
- **Quote check:** the AI's quotes were found in 121/187 and 172/500 answers; among disagreements it blocked 11
  (SciFact; AI right 7, model right 4) and 23 (HealthVer; 12 vs 9) — a safety measure, not an accuracy gain.
- **Reading:** the AI second check helps where the model is weak (new domain; the SciFact-trained selector often finds no
  evidence) and slightly hurts where it is strong (SciFact). No setting was changed after seeing these numbers; the
  app default (`VERICITE_AI_CHECK=all`) is a team decision, and the final evaluation reports both systems.

## Pending decisions (need team approval; not decided)
- (P-14 resolved by D-061; P-16 by D-067; P-17 by D-063.)
