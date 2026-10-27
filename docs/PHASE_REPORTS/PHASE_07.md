# Phase 7 — Standalone product scope and plan for Phases 8–13

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL. Analysis and documentation
only — no application code was changed.*

## Pre-flight gate
- Phase 6 `APPROVED` (D-039, after `docs/PHASE_06_APPROVAL_REVIEW.md`). ✔
- Both checkpoints and `VeriCitePipeline` load in a fresh process and run the deterministic
  example (§2). ✔
- The prompt mentions a "continuation document"; **no such file exists** in the repository.
  The common instructions used were `CLAUDE.md` and the files in `docs/`.
- Uncommitted before starting: only commit-hash notes in the two state files.

The product specification produced by this phase is **`docs/PRODUCT_SPEC.md`** (user journey,
formats, citation styles, statuses, edge cases, result contract, paper lookup, privacy).
This report holds the interface trace, evidence, UI choice and the Phase 8–13 plan.

## 1. The Phase 6 call contract that later phases must use (D-046)

```python
from pathlib import Path
from vericite.pipeline import (VeriCitePipeline, VerificationResult, Evidence,
                               PipelineLoadError, EVIDENCE_SELECTED, NO_EVIDENCE_SELECTED)
from vericite.text import split_sentences          # for text that is not pre-split

pipeline = VeriCitePipeline.load(
    Path("checkpoints/finetuned/phase4_rationale_selector_seed42"),
    Path("checkpoints/finetuned/phase5_label_predictor_seed42"),
    device="cuda" if torch.cuda.is_available() else "cpu")
result: VerificationResult = pipeline.verify(claim_text_without_markers, abstract_sentences)
result.to_dict()  # {"label", "reason", "probabilities", "evidence_sentence_ids",
                  #  "evidence_text", "selector_scores"}
```

| Aspect | Actual behaviour (code, `vericite/pipeline.py` and models) |
|---|---|
| Input | `claim: str` (non-empty); `sentences: list[str] | tuple[str]` (non-empty, every item a non-empty string). Otherwise `ValueError`. |
| Abstract sentences | used **as given**. SciFact abstracts are pre-split; any other text must be split first with `vericite.text.split_sentences(text) -> list[str]` (rule-based). |
| Claim | must be given **without** citation markers (SciFact claims contain none) — the app strips `[n]` first. |
| Threshold | read from `vericite_selector.json` in the selector folder (**0.15**), never hard-coded; ≥ threshold kept; best **3** at most (`MAX_EVIDENCE_SENTENCES`). |
| Truncation | max length **256** tokens for both models (from each checkpoint's JSON); evidence is cut, the claim never. |
| No sentence kept | `label="NEI"`, `reason="no_evidence_selected"`, `evidence=()`, `probabilities=None`; label model not called. |
| Sentence(s) kept | `reason="evidence_selected"`; `evidence` = `Evidence(sentence_id, text, selector_score)` in reading order; `probabilities` = `{"SUPPORTS", "NEI", "CONTRADICTS"}` (softmax, uncalibrated, sum 1). |
| Labels | `vericite.labels`: `SUPPORTS`, `CONTRADICTS`, `NEI`; ids SUPPORTS 0, NEI 1, CONTRADICTS 2 (checked on load). |
| Loading errors | missing folder/files → `PipelineLoadError` naming the model. **Known gap D1:** a corrupted `model.safetensors` raises a raw `SafetensorError`; to be fixed first in Phase 8. Asking for `device="cuda"` without a GPU raises a PyTorch error (not wrapped) — the app chooses the device itself. |
| Required files per model folder | `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json`, plus `vericite_selector.json` (threshold, max_length) or `vericite_label.json` (max_length, label mapping). 746 MB per folder; git-ignored. |
| Where to run | from the repository root (`python -m vericite …`), because the package is not installed (D-010); a script elsewhere cannot `import vericite` (seen in this phase). |
| Cost | load ≈ 6–9 s; verify ≈ **0.4 s (GPU) / 2.0 s (CPU)** per 8-sentence abstract (§2). |

## 2. Live checkpoint smoke test — PASS
Command (repo root; script in Claude Code's scratch folder, outside the repository):
`PYTHONPATH=. .venv/Scripts/python.exe -B smoke_pipeline.py <cuda|cpu>` — each a fresh process
that loads both real checkpoints and verifies validation claim 242 against abstract 2212067
twice, plus two unrelated sentences.

| | GPU (RTX 3050) | CPU (Ryzen 5 5600H) |
|---|---|---|
| load | 7.6 s | 5.7 s |
| first verify | 0.43 s | 2.01 s |
| result | CONTRADICTS 0.9986, evidence [3, 5] | identical |
| repeated call identical | ✔ | ✔ |
| unrelated sentences | NEI, `no_evidence_selected` | identical |

## 3. UI / application approach (D-040, P-14)
No UI library is installed (`pip list`); nothing can be reused. Two options compared:

| | **Streamlit** (1.66.1) | FastAPI (0.162.0) + uvicorn + python-multipart + one static HTML/JS page |
|---|---|---|
| Ease of understanding | one Python file; upload widget, tables, expanders, download button built in | Python API **plus** HTML, CSS and JavaScript; students maintain two languages |
| Testing | all logic in a plain module (`check_report`) tested with pytest; Streamlit file stays thin; `streamlit.testing` AppTest for a smoke test | FastAPI `TestClient` for the API; the JavaScript page untested unless more tools are added |
| Demo reliability | single command, opens a browser tab; models cached once per session (`st.cache_resource`) | two moving parts (server + page); more glue code to break |
| Costs | many sub-dependencies; reruns the script on each click (needs session state); **sends usage statistics by default** → must set `browser.gatherUsageStats = false` and `server.address = 127.0.0.1` | three new dependencies; more code to write |

**Recommendation: Streamlit**, for understandability and demo reliability, with all logic kept
outside it so it is replaceable. It is a new dependency, so it needs team approval (**P-14**).
Not scaffolded.

## 4. Frozen MVP scope (details in `docs/PRODUCT_SPEC.md`)
- **Formats (D-041):** TXT, Markdown, DOCX (standard library — verified in this phase that
  `zipfile` + XML extracts DOCX paragraphs). **Selectable-text PDF: excluded with current
  dependencies** — supportable with `pypdf` (6.21.2) if **P-13** is approved. Scanned PDFs and
  OCR: unsupported. Other formats rejected with a message.
- **Citations (D-042):** numeric brackets `[1]`, `[1, 2]`, ranges `[1-3]` expanded only when
  unambiguous, numbered reference list. Author–year and others: visible `NEEDS_REVIEW`, never guessed.
- **Verdict vs status (D-043):** verdicts `SUPPORTS` / `CONTRADICTS` / `NEI` only when the model
  ran; statuses `VERIFIED`, `CITATION_NOT_FOUND`, `ABSTRACT_UNAVAILABLE`, `NEEDS_REVIEW`,
  `UNCITED`, `VERIFICATION_ERROR`. 13 edge cases defined.
- **Result contract (D-044):** `ReportCheck` + one `ClaimCitationResult` per (sentence,
  reference); verdict fields copied from `VerificationResult.to_dict()`.
- **Privacy (D-045):** local only; report never written to disk; only DOIs leave the laptop
  (titles only if P-15); SQLite cache of paper metadata/abstracts only, clearable; no telemetry.

## 5. Live paper-lookup check (evidence for the design)
Semantic Scholar Graph API, standard-library `urllib`, public identifiers only:
made-up DOI → **404 "not found"**; real paper → **429, 429, then 200** (rate-limited) and a
different record of the same study with **no DOI and no abstract**; a DOI written from memory →
404 (inconclusive). Consequences written into the spec: retries with backoff and throttling,
optional `SEMANTIC_SCHOLAR_API_KEY` (the team added one; still rate-limited at ~1 request/s),
title-mismatch check, `CITATION_NOT_FOUND` never claims
fabrication, offline abstracts file for demos.

## 6. Plan for Phases 8–13 (D-047)
No model training is planned. CPU is enough for the app (≈ 2 s per abstract); the GPU only
speeds up evaluation. Efforts are rough estimates for four people, not commitments (D-008).

| Phase | Deliverables | Acceptance tests | Effort |
|---|---|---|---|
| **8 — Report reading & citation mapping** (no network, no models) | Fix **D1** + test first. Readers for TXT/MD/DOCX (+PDF if P-13); paragraph/sentence locations; `[n]`/list/range parser; reference-list and DOI parser; mapping with `NEEDS_REVIEW`/`UNCITED`/warnings; typed contract dataclasses (`vericite/report/`); `python -m vericite parse-report <file>` printing the mapping as JSON | fixtures for every format; every citation and edge case in PRODUCT_SPEC §4/§6 that needs no network; malformed files give file-level errors; markers stripped from model text; no network or model import (asserted) | 3–4 days |
| **9 — Paper lookup & abstracts** | Semantic Scholar client over `urllib` (timeouts, backoff, throttle > 1 s/request, optional `SEMANTIC_SCHOLAR_API_KEY` from env/`.env`, listed empty in `.env.example`); SQLite cache in `<data_dir>/cache/`; offline `--abstracts` file; title-mismatch check; `CITATION_NOT_FOUND` / `ABSTRACT_UNAVAILABLE` / `NEEDS_REVIEW` / rate-limited / offline rules; `python -m vericite clear-cache`; `.gitignore` for the cache | fake-HTTP tests for 200, 404, 429→200, 429 exhausted, timeout, missing abstract, title mismatch, duplicate DOIs, cache hit; **404 is the only path to CITATION_NOT_FOUND** (test); one documented live manual check | 3–4 days |
| **10 — Report-check engine & export** | `check_report(path, …) -> ReportCheck` composing Phases 8 + 9 + `VeriCitePipeline`; abstract fetched once per paper; one row per (sentence, reference); `VERIFICATION_ERROR` isolation; JSON + CSV export; `python -m vericite check-report <file> [--abstracts f] [--offline]` | end-to-end with tiny models + fake HTTP; every status reachable; verdict present **only** with `VERIFIED`; deterministic output; model-unavailable mode still parses and retrieves; manual demo on a **synthetic** report (not the D-028 set) | 3–4 days |
| **11 — Final held-out evaluation** (frozen system, once) | Official SciFact dev: oracle + BM25 top-3; HealthVer test: given evidence + pipeline; real-report set (D-028) through `check-report` vs adjudicated labels, plus inter-labeller agreement (Cohen's kappa); comparison with published SciFact numbers (cited); error analysis | everything frozen and committed **before** the run (checkpoint SHA-256, code commit, D-028 labels commit); each locked split opened exactly once; results labelled as held-out | 2–3 days (+ team labelling done before) |
| **12 — Standalone app** (Streamlit if P-14) | `python -m vericite app` (one documented command); the 7-step journey of PRODUCT_SPEC §2; limitations banner; clear-cache button; localhost only; telemetry off; manual candidate pick only if P-17 | AppTest smoke test; UI holds no logic (all in `check_report`); manual demo script with expected screens; works with network off (cache/offline file) | 3–4 days |
| **13 — Hardening, documentation, release** | clean-clone install test on Windows (PowerShell); README user guide; final report figures and tables; viva pack; limitations page; tag `v1.0`; optional D-018 `--search` only if time and approved | fresh clone → install → tests → app → example report works by following README alone; all docs consistent with results | 2–3 days |

Why the final evaluation (11) comes **before** the UI (12): the scores depend only on the engine
(8–10); doing the evaluation first freezes the science before UI work can eat the time, and the
UI cannot change any number.

## 7. Decisions made in this phase (all pending team approval of Phase 7)
- **D-040** standalone upload-and-check product; supersedes D-017's input format (report +
  references CSV) and the D-037 phase plan from Phase 7 on; P-5 replaced by P-14.
- **D-041** input formats · **D-042** citation styles · **D-043** verdicts vs statuses and edge
  cases · **D-044** result contract · **D-045** privacy and storage · **D-046** pipeline call
  contract · **D-047** Phase 8–13 plan.

## 8. Unresolved questions for the team
- **P-13** Support selectable-text PDF by adding `pypdf`? (Otherwise PDF stays excluded.)
- **P-14** Use Streamlit for the app (new dependency)? Recommended.
- **P-15** For references without a DOI, look them up by **title** (sends bibliography titles —
  public paper titles, not report text — to Semantic Scholar)? Without it they are `NEEDS_REVIEW`.
- **P-16** Add a second abstract source (e.g. PubMed) when Semantic Scholar has no abstract? Optional.
- **P-17** Let the user pick the right paper from candidates in the app? Optional, Phase 12.
- Team tasks: D-028 real-report set committed before Phase 11; back up the checkpoints (R1).

## 9. The standalone workflow in plain language
You write a report with ChatGPT, save it as a Word or text file, and open VeriCite on your own
laptop. You drop the file in. VeriCite shows you the text it read and a list of every sentence
that cites something, next to the reference it points to — and warns you where it could not
match one. It then looks up each cited paper by its DOI (only the DOI goes on the internet,
never your report) and fetches the paper's summary (abstract). For each cited sentence it
highlights up to three sentences of that summary and says whether they support it, contradict
it, or don't say enough — or tells you plainly that the paper could not be found, had no
summary, or needs your judgement. You can open each result to see the evidence, and download
everything as a spreadsheet or JSON file. Nothing about your report is kept after you close it.

## 10. Acceptance checks
| Check | Result |
|---|---|
| Phase 6 pipeline located, real call contract documented | ✔ §1 |
| Real checkpoint-load smoke test passes with evidence | ✔ §2 (GPU and CPU) |
| Standalone architecture, no dependency on the old assistant | ✔ §3, `ARCHITECTURE.md`, D-040 |
| Supported/unsupported formats and citation styles explicit | ✔ PRODUCT_SPEC §3–§4 |
| All non-verdict statuses defined | ✔ PRODUCT_SPEC §5–§6 |
| User journey and result schema understandable | ✔ PRODUCT_SPEC §2, §7; plain-language §9 above |
| No application code modified | ✔ only `docs/`, `CLAUDE.md` changed (TEST_LOG run 76) |

## 11. Five viva questions with answers
1. **Why is NEI different from "citation not found"?** NEI is the model's judgement after
   reading a real abstract ("it doesn't establish the claim"). "Citation not found" means
   there was nothing to read — the model never ran. Mixing them would blame the model for
   lookup problems or hide fabricated citations.
2. **Why does VeriCite never say a citation is fabricated?** A "not found" answer only means
   the lookup service doesn't know the paper; it may index it poorly. The app says "could not
   be found — possibly fabricated, please check" and leaves the conclusion to a human.
3. **Why only numeric citations?** They map a sentence to one numbered reference without
   guessing. Author–year styles need fuzzy matching that can silently attach the wrong paper;
   VeriCite flags them for review instead.
4. **What leaves the laptop?** Only DOIs (and, if approved, reference titles). The report's
   sentences, claims and results never do; the report is not saved to disk.
5. **Why evaluate before building the user interface?** The scores come from the engine, not
   the UI. Freezing and evaluating the engine first protects the most important result from
   running out of time, and the UI cannot change any number.

## Changed files
New: `docs/PRODUCT_SPEC.md`, `docs/PHASE_REPORTS/PHASE_07.md`.
Modified: `CLAUDE.md`, `docs/PROJECT_BRIEF.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`,
`docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`, `docs/TEST_LOG.md`, `docs/NEXT_PHASE_PROMPT.md`.
No file under `vericite/`, `tests/`, `configs/` or `scripts/` changed.

## Suggested commit message (not committed)
```
Add Phase 7 standalone product scope and Phase 8-13 plan

Product spec for the upload-and-check app (journey, formats, citation
styles, verdicts vs statuses, edge cases, result contract, paper lookup,
privacy), the Phase 6 pipeline call contract, fresh-process checkpoint
smoke test on GPU and CPU, live Semantic Scholar behaviour (404, 429,
missing abstracts), UI recommendation (Streamlit, pending approval) and
the Phase 8-13 plan (D-040..D-047). Documentation only.
```
