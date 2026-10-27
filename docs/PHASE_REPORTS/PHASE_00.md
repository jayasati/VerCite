# Phase 0 — Repository and feasibility audit

*Date: 2026-10-27. Status: complete, awaiting approval. No application code changed.*

Legend: **[OBSERVED]** = seen in files or command output this session.
**[ASSUMPTION]** = inferred, not confirmed. **[ESTIMATE]** = unmeasured number.

---

## 1. What the repository contains

**[OBSERVED]** `C:\Users\jayra\Desktop\VerCite` was **empty**: no README, no
dependency files, no code, no tests, no database schema, not a Git repository.

So the brief's instruction "inspect the existing assistant" cannot be satisfied from
this folder. I looked one level up, **read-only**, and found two sibling projects
that look like research assistants:

| Folder | What it is [OBSERVED] | Git |
|---|---|---|
| `../autoresearch-ai` | "Evidence-grounded agentic research system". FastAPI backend (Python 3.11 venv), React 18 + Vite frontend, PostgreSQL via SQLAlchemy/Alembic, ChromaDB, OpenAI/Tavily/Semantic Scholar. README says "complete — stage 22 of 22". 1,024 files. | remote `github.com/jayasati/autoresearch-ai`, branch `main`, 83 commits, one untracked file `docs/PRESENTATION.md` |
| `../CiteTrace` | "Literature-synthesis system for AI/CS research" with a verification test suite; README says retrieval stack needed "from week 4". Earlier-stage project. | local git, 5+ commits |

**[ASSUMPTION]** `autoresearch-ai` is "our existing research assistant" — it is the
only one with a working question-to-answer flow plus a UI. **The team must confirm
this (Q-2).** Everything in §2–§3 is about `autoresearch-ai` and is conditional on
that answer. Nothing in either sibling repo was modified (verified with `git status`).

## 2. The current assistant flow (autoresearch-ai), in simple language

**[OBSERVED]** from `ARCHITECTURE.md`, `app/api/v1/routes/research.py` and
`app/services/verification/verifier.py`:

1. User types a topic in the React page `NewResearchPage.jsx`.
2. `POST /api/v1/research/start` → plan sub-questions → retrieve sources (web via
   Tavily, papers via Semantic Scholar, which gives **abstracts when available**) →
   chunk, embed, store in a ChromaDB collection per run.
3. An LLM drafts a report with inline citation markers like `[S3]`.
4. `POST /{id}/claims` → an LLM extracts atomic claims from the report.
5. `POST /{id}/verify` → for each claim: vector-search top-4 chunks, an **LLM judge**
   labels each passage supports/contradicts/neutral with a verbatim quote (quotes are
   checked in code), producing verdicts `supported / partially_supported /
   unsupported / contradicted / not_enough_evidence`, and citation outcomes.
6. `POST /{id}/finalize` → a final report placing each sentence by verification status.
7. UI pages show results, sources and an evidence audit
   (`ResearchResultsPage`, `SourcesPage`, `EvidenceAuditPage`).

**Important overlap:** autoresearch-ai *already* verifies claims, using an LLM.
VeriCite would be a **second, local, trained, abstract-only** checker. That is a
legitimate comparison (learned small model vs LLM judge), but the team must be able
to explain why it is not duplicate work.

**[OBSERVED]** Existing tests: ~1,044 `def test_` functions in `backend/tests`.
Unit tests were run twice (see `docs/TEST_LOG.md`): run 1 had 1 failure (ChromaDB
"Nothing found on disk" in `test_reevaluation.py`), run 2 had 911 passed, 0 failed.
That test looks **flaky**; not investigated further (out of scope).

## 3. Safest integration point [PROPOSAL, depends on Q-2]

The smallest change that touches nothing existing:

1. **Backend:** a new folder `backend/app/services/vericite/` with one class that,
   given `(sentence, abstract_text)`, returns `{label, score, evidence_sentences}`.
   Plus **one new, stateless endpoint** in a new route file, e.g.
   `POST /api/v1/vericite/check` with body `{sentence, abstract}`. Registered with one
   line in `app/api/v1/router.py`. **No database migration, no change to the existing
   verifier, pipeline or finalizer.**
2. **Frontend:** one small component shown inside the existing
   `EvidenceAuditPage` (or `ResearchResultsPage`): for a cited sentence whose source has
   an abstract, a "Check with VeriCite" button that calls the endpoint and shows the
   label, the ≤3 evidence sentences, and the limitations text.
3. Later and only if approved: persist results (needs an Alembic migration).

**[ASSUMPTION, to check in the integration phase]** that a report sentence can be
mapped to its cited source's abstract text. The schema stores Semantic Scholar
abstracts (`extractor="api_abstract"`) but abstracts are "not guaranteed"
(`semantic_scholar_service.py`), and web sources have no abstract — those
citations must be shown as "not checkable", not as NEI.

**Domain risk [OBSERVED + ASSUMPTION]:** CiteTrace targets AI/CS topics; if
autoresearch-ai's topics are similar, a biomedical-trained model is **out of domain**
in the live demo. Demo with biomedical topics, and say so.

## 4. What exists vs what is missing

| Item | Status |
|---|---|
| VeriCite code, tests, configs | **missing** (folder was empty) |
| Datasets (SciFact, HealthVer) | **missing**, not downloaded |
| Trained models | **missing** |
| CUDA-enabled PyTorch | **missing** — existing venv has `torch 2.14.1+cpu` [OBSERVED] |
| `transformers` | present in autoresearch-ai venv: 5.19.0 [OBSERVED] |
| BM25 library | `rank_bm25` **not installed** [OBSERVED]; BM25 is ~40 lines of stdlib Python |
| Backend/frontend to integrate with | present in `../autoresearch-ai` (unconfirmed as the target) |
| Git repo for VeriCite | **missing** — `git init` not run (team decision) |

## 5. Detected environment [OBSERVED]

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language 10.0.26300, 64-bit |
| Machine | HP Victus 15.6" gaming laptop |
| CPU | AMD Ryzen 5 5600H, 6 cores / 12 threads |
| RAM | 15.3 GB total; 4.0 GB free at time of check |
| GPU (discrete) | **NVIDIA GeForce RTX 3050 Laptop GPU, 4,096 MiB VRAM**, driver 592.82, driver CUDA capability 13.1, WDDM mode |
| GPU (integrated) | AMD Radeon Graphics (not useful for PyTorch training) |
| Disk | C: 33.6 GB free; D: 99.3 GB free |
| Python | default `python` = 3.14.4; also 3.13, 3.12.13 (uv), 3.11 installed |
| Node / npm | v22.22.2 / 10.9.7 |
| Git | 2.53.0.windows.2 |

Unknown / not measured: the laptop's sustained GPU clocks under load, thermal
throttling, real training throughput. Only the other three team members' machines
are also unknown — this audit covers **this one laptop only**.

Note: autoresearch-ai's README states Python 3.11 is required because torch did not
reliably publish wheels for 3.14. Use 3.11 or 3.12 for VeriCite, not the default 3.14.

## 6. Feasibility: the constraints are in tension

The approved plan: 16 weeks, 15–30 GPU-hours on a T4 (16 GB). Our constraints: 1–2
months, 4 people, laptop only. These are **not automatically compatible**:

- **Time:** 16 → ~7 weeks means dropping repetition (multiple seeds, hyper-parameter
  sweeps), not dropping correctness.
- **Memory:** DeBERTa-v3-base has ~184M parameters, of which ~98M are the token
  embedding matrix (128k vocabulary). Full fine-tuning with AdamW in fp32 needs roughly
  0.74 GB weights + 0.74 GB gradients + 1.47 GB optimiser state ≈ **3 GB before
  activations** [ESTIMATE, arithmetic]. With Windows reserving some VRAM for the
  display, 4 GB is **too tight for naive training**.
- **Practical tricks that fit a 4 GB GPU** [ESTIMATE, must be measured]: freeze the
  embedding matrix (cuts trainable params to ~86M, roughly halving optimiser
  memory), mixed precision (bf16/fp16), gradient checkpointing, max sequence length
  128–256, batch 4–8 with gradient accumulation. These are standard, readable and need
  no new libraries beyond `torch` + `transformers`.
- **Data size is small** [ESTIMATE from published SciFact statistics, verify on
  download]: ~800 training claims, ~5k corpus abstracts, ~10k (claim, sentence) pairs
  for the selector and ~1–2k (claim, evidence) examples for the label predictor. Small
  data is what makes laptop training plausible at all.
- **CPU-only training of base models** would be slow enough to rule out repeated
  experiments [ESTIMATE]; CPU is fine for data prep, BM25, tests and inference.

## 7. Two compute/scope options

### Option A — strict laptop-only (uses this laptop's RTX 3050 4 GB)
**Realistic:**
- All data prep, BM25, baselines, evaluation, API and UI work.
- Fine-tuning DeBERTa-v3-**base** for both stages, *if* the Phase 2 gate passes,
  using frozen embeddings + mixed precision + gradient checkpointing + short inputs.
- One training run per model with a fixed seed; small, pre-declared hyper-parameter
  choices (no sweeps).
- Inference for the demo on GPU or CPU.

**Not realistic:**
- Multiple seeds and confidence intervals over seeds.
- Large hyper-parameter search; max length 512 at useful batch sizes.
- DeBERTa-v3-large or bigger.
- Training on the other three members' laptops unless they also have NVIDIA GPUs
  (unknown).

**Fallback inside A (pre-declared, so it is not a silent change):** if base does not
fit or one epoch exceeds the gate time, use DeBERTa-v3-**small** and report it as a
deviation from the research plan.

**Go/no-go gate (Phase 2):** a 50-step smoke run must show peak VRAM < 3.6 GB and a
projected full training time ≤ 3 hours per model. Numbers recorded in TEST_LOG.

### Option B — laptop development + optional free T4 (Kaggle/Colab)
- Everything in A is developed and tested on the laptop.
- Full training runs (and, time permitting, 3 seeds) on a free T4 (16 GB), so
  DeBERTa-v3-base trains without the memory tricks and with max length 256–512.
- Costs: account setup, session limits and disconnects, uploading data and
  downloading checkpoints, keeping notebooks in sync with repo code (risk of
  "works in notebook, not in repo"). Requires **explicit team approval**.

### Recommendation: **Option A, with Option B as the named fallback if the gate fails**
Reasons: the GPU discovered on this laptop makes base-model fine-tuning plausible;
the datasets are small; A keeps one environment, which is easier for four students to
understand and reproduce; and the gate gives a measured, honest decision point
instead of guessing. B is only requested if the gate fails *and* the team prefers
base on T4 over small on laptop.

## 8. Minimal phase plan

| Phase | Content | Exit test | Effort [ESTIMATE] | Main risks |
|---|---|---|---|---|
| 0 | This audit | docs exist | done | — |
| 1 | Project skeleton (package, pytest, config), Python 3.11/3.12 venv, download SciFact + HealthVer via a script, loaders, **claim-level train→train/val split** with fixed seed, data-format docs | unit tests on tiny fixtures; data-stats script output recorded | 4–6 days | dataset formats differ from expectations; held-out split question (Q-3) |
| 2 | Example builders (selector pairs; label examples with 1–3-sentence NEI evidence), BM25 (stdlib), simple baselines (e.g. TF-IDF overlap selector, majority-class label), **compute gate smoke test** | tests on builders/BM25; baseline val scores; gate numbers | 5–7 days | CUDA torch install on Windows; VRAM |
| 3 | Train rationale selector; tune threshold on val | val precision/recall/F1 recorded | 5–7 days | overfitting; time per run |
| 4 | Train label predictor; end-to-end pipeline on val (oracle + BM25 settings) | val macro-F1 recorded | 5–7 days | label imbalance (CONTRADICTS rare) |
| 5 | Inference module + one endpoint + one UI panel in the approved assistant repo | API test + frontend test + manual demo steps | 6–8 days | mapping sentence→abstract; domain mismatch in demo |
| 6 | **Final** evaluation (SciFact held-out once, HealthVer, open retrieval), error analysis, write-up | metrics files + report | 5–7 days | HealthVer format; time pressure |

Total ≈ 6–7 weeks for four people, working partly in parallel (e.g. one on data,
one on BM25/baselines, one on training, one on integration from Phase 3 onward).
**This fits the 2-month end of the constraint, not the 1-month end.** A 1-month
version would have to drop either HealthVer, open retrieval, or UI integration.

## 9. Files created / changed in this phase
Created (all in `VerCite/`): `.gitignore`, `CLAUDE.md`, `docs/PROJECT_BRIEF.md`,
`docs/ARCHITECTURE.md`, `docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`,
`docs/DECISIONS.md`, `docs/PHASE_REPORTS/PHASE_00.md`, `docs/TEST_LOG.md`,
`docs/NEXT_PHASE_PROMPT.md`.
Changed: none. No file outside `VerCite/` was modified.

## 10. Five questions the team should be able to answer after this phase
1. Why does VeriCite use two models (rationale selector + label predictor) instead of
   one model reading the whole abstract, and what does the 3-sentence cap buy us?
2. Why must the decision threshold be tuned on the validation split and never on the
   held-out split — what goes wrong if we peek?
3. Why can NEI examples not use empty evidence, and what shortcut would the model
   learn if they did?
4. How is VeriCite different from the LLM verifier already in autoresearch-ai, and
   what would a fair comparison between them look like?
5. Why does a 4 GB GPU struggle with DeBERTa-v3-base, and which three techniques let
   it fit — what does each cost?

---

## 11. Approval outcome (2026-10-27)

The team answered the blockers. Recorded as D-003…D-008 in `docs/DECISIONS.md`:

| Question | Answer | Effect on this report |
|---|---|---|
| Q-1 Compute | Option A | §7 recommendation adopted |
| Q-2 Assistant | "dont consider autoresearch ai… only focusing on verifier" | §2, §3 and Phase 5 (integration) **no longer apply**. Question 4 in §10 is dropped. |
| Q-3 Held-out | official dev = held-out; validation from train | adopted; verify on download |
| Q-4 Python | delegated → 3.11.9 | D-006 |
| Q-5 Git | yes | `git init -b main` run; no remote |
| Q-6 Timeline | "much faster with Claude Code" | no fixed weeks; gates stay (D-008) |

**Revised phase plan:**
1. Skeleton + data (download, loaders, train/val split, stats)
2. Example builders, BM25, baselines, compute gate
3. Rationale selector + threshold on validation
4. Label predictor + end-to-end pipeline on validation
5. Demo interface: `predict` CLI (plus minimal API/page only if P-5 approves it)
6. Final evaluation (held-out dev once, HealthVer, open retrieval) + error analysis

**Replacement for §10 question 4:** Given only a claim and an abstract, what can
VeriCite *not* tell you about whether a citation is appropriate?
