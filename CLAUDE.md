# VeriCite — instructions for every Claude Code session

Read `docs/PROJECT_STATE.md` first. Do only the phase it names as `next_allowed_phase`,
and only after the team has approved it.

## What VeriCite is
Checks whether a cited paper's **abstract** supports the answer sentence linked to that
citation. Labels: SUPPORTS / CONTRADICTS / NEI. Two stages:
1. Rationale selector: (claim, one abstract sentence) -> P(evidence). Keep at most 3
   sentences above a threshold tuned on the **validation** split.
2. Label predictor: (claim, selected evidence) -> SUPPORTS / CONTRADICTS / NEI.
Phase 6 wraps this in `verify-report`: split a generated report into cited sentences,
fetch cited abstracts by DOI, run the pipeline per pair (D-017). Never report an
accuracy figure for generated reports; none is measured. Optional `--search` for
uncited sentences is a stretch goal, opt-in and labelled search-based (D-018).

## Invariants (do not break without a dated entry in docs/DECISIONS.md)
- Work in small phases. Stop at the end of each phase and wait for approval.
- VeriCite is a **standalone upload-and-check application** (D-004, D-040). No integration
  with any assistant or other project: no hooks, chat endpoint, shared database, plugin or
  dependency on another repository; do not read or modify `../autoresearch-ai` or `../CiteTrace`.
- Product rules live in `docs/PRODUCT_SPEC.md`. A verdict (SUPPORTS/CONTRADICTS/NEI) exists only
  when the model ran; CITATION_NOT_FOUND / ABSTRACT_UNAVAILABLE / NEEDS_REVIEW / UNCITED /
  VERIFICATION_ERROR are statuses, never verdicts. CITATION_NOT_FOUND only after a successful
  "not found" answer (DOI 404 or a title search with no similar paper); never after a failure (D-056).
- Uploaded reports are never written to disk; only DOIs and, for references without a DOI, the
  reliably extracted title leave the laptop (D-054) — titles to Semantic Scholar only; DOIs also to
  PubMed for missing abstracts (D-067). Never send report or claim text — the only exception is the
  AI second check (D-073/D-074: with an OpenAI key in .env, each verified claim + abstract to OpenAI,
  store=false; `VERICITE_AI_CHECK=off` keeps everything local; tests force it off).
- Later phases call `vericite.pipeline.VeriCitePipeline` (D-046); never re-implement it.
- Phases renumbered (D-062): 12 app, 13 final held-out evaluation, 14 release.
- Compute mode A: laptop only (RTX 3050, 4 GB). Python 3.11 venv at `.venv/`.
- No microservices, Kubernetes, Kafka, Celery, agent frameworks, vector DBs,
  distributed systems or extra dashboards without explicit approval.
- No new dependency without a written reason the stdlib/current deps are insufficient.
- Never start full model training, and never use cloud GPUs (Kaggle/Colab), unless
  `compute_mode` in docs/PROJECT_STATE.json allows it.
- The final held-out split is the **official SciFact dev split** (D-005), untouched
  until the final evaluation phase. Development and threshold tuning use only the
  validation split carved from official train.
- NEI label-predictor examples never use empty evidence: sample 1–3 sentences from the
  cited abstract, with the number of sentences drawn from the gold evidence-length
  distribution of our train split (D-015).
- `annotation/` (real-report labels, D-028) is a held-out test set: never train or tune
  on it, never edit committed label files, run VeriCite on it only in Phase 7.
- When temporarily mutating code to test the tests, run Python with `-B` or clear
  `__pycache__` afterwards (stale bytecode incident, TEST_LOG run 23).
- No hard-coded keys, credentials, machine paths or dataset locations (use config/env).
- Never commit datasets, weights, secrets, venvs or large generated files.
- Never invent data, outputs, scores, results or completed work. Record only what
  was actually run, in docs/TEST_LOG.md.
- Every feature has a test or a documented manual verification step.
- Code is for final-year students: small functions, descriptive names, comments only
  where logic is non-obvious.

## Commands (from repo root, `.venv` active; see README.md)
- Tests: `python -m pytest`
- Health check: `python -m vericite info`
- Data: `python -m vericite download`, `python -m vericite prepare`
- Baselines: `python -m vericite baselines` (validation split only)
- Rationale selector: `python -m vericite gate` (memory/speed only), `smoke-rationale`,
  `train-rationale` (config: configs/rationale_selector.json)
- Label predictor: `smoke-label`, `train-label`, `evaluate-label` (config:
  configs/label_predictor.json). Label ids only from `LABEL_TO_ID` in vericite/labels.py.
- Pipeline: `vericite/pipeline.py` `VeriCitePipeline`; `python -m vericite evaluate-pipeline`.
- Report reading: `vericite/report/extract.py` `extract_upload(filename, bytes)`;
  `python -m vericite extract <file>`. TXT/MD/DOCX only; PDF excluded (D-049). Never write
  uploads to disk; never use the uploaded name as a path (D-051).
- Citation mapping: `vericite/report/mapping.py` `map_citations(document)`;
  `python -m vericite parse-report <file>`. Match only by the numeric key; never guess (D-053).
- Paper lookup: `vericite/lookup/` (`Resolver`, `lookup_mapping`); `python -m vericite lookup-report <file>
  [--offline] [--abstracts f] [--refresh]`, `clear-cache`. Endpoints/limits only as documented (D-056);
  thresholds D-057. PubMed second source: `vericite/lookup/pubmed.py` (D-067). Tests use the fake
  transport, never the network. Never print or log the API key.
- Report check: `vericite/report/check.py` `check_mapping(mapping, resolver, pipeline, models)`;
  `python -m vericite check-report <file> …` (exit 3 = models not installed). Only rows with
  status None after lookup reach the model, one abstract per call; never a substitute model (D-059).
- App: `python -m vericite app` (Streamlit, 127.0.0.1, D-061). All behaviour in `vericite/app/logic.py`;
  `streamlit_app.py` only calls it. Tests: AppTest in `tests/test_app.py`. Never write uploads to disk.
- Calibration (D-069): `vericite/calibration.py`, `python -m vericite calibrate`, committed `configs/calibration.json`
  (bound to the label model's SHA-256). Fit only on development data; never refit on held-out data.
- HTML export and folder check (D-070): `vericite/app/html_export.py` (escape everything, links only from
  identifiers, no scripts), `python -m vericite check-folder <folder>` (`vericite/app/batch.py`).
- Consistency warning (D-072): `vericite/consistency.py`, warning only, never changes a verdict.
- AI second check (D-073): `vericite/judge.py`; replacement only when its quotes are found in the abstract;
  tests use a fake transport; never print or log OPENAI_API_KEY.
- Never write regex code through shell heredocs (escapes get mangled); use the editor tools.
- Locked until the final phase (D-005, D-037): official SciFact dev AND HealthVer test.
- Pretrained weights in checkpoints/pretrained/ are read-only and never overwritten (D-021).
- Metrics are official SciFact ports (`vericite/evaluation/`); never substitute plain
  accuracy or rename metrics. See docs/EVALUATION.md.

## Stated limitations (keep in UI and reports)
Abstracts only (not full text, tables, figures); trained on biomedical data;
confidence is not calibrated; predictions can be wrong.

## Closing a phase
Update: docs/PROJECT_STATE.md + .json, docs/TEST_LOG.md, docs/DECISIONS.md (if any
decision), docs/PHASE_REPORTS/PHASE_XX.md, docs/NEXT_PHASE_PROMPT.md (write it, never
run it).
