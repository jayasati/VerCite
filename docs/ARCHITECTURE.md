# VeriCite — Architecture

*Only approved decisions go here. See docs/DECISIONS.md for why.*

## Current actual state (2026-10-27, end of Phase 12)
- `VerCite/` is a Git repository (branch `main`, no remote).
- VeriCite is a **standalone verifier** (D-004). It does not integrate with any
  research assistant; it takes (claim sentence, abstract text) as input.
- What exists:
  - `vericite/config.py`, `labels.py`, `__main__.py` (commands `info`, `download`,
    `prepare`, `baselines`) — Phase 1 (D-010), commands added in Phases 2–3.
  - `vericite/data/`: `download.py` (fetch + SHA-256 pin), `scifact.py` (loader and
    validation), `healthver.py` (loader + label mapping), `split.py` (grouped
    train/validation split + leakage check), `examples.py` (rationale and label
    examples), `prepare.py` (runs all of it, writes `data/processed/scifact/`).
  - `vericite/evaluation/`: `scifact_metrics.py` (official pipeline, rationale and
    retrieval metrics, ported), `classification.py` (label metrics) — Phase 3.
  - `vericite/retrieval/bm25.py` (stdlib BM25), `vericite/baselines.py` (majority,
    TF-IDF + logistic regression), `vericite/baseline_experiment.py`
    (`python -m vericite baselines`) — Phase 3.
  - `scripts/compare_reference_metrics.py`: runs the official scripts vs our port.
  - `vericite/models/pretrained.py` (pinned checkpoint, checksum, read-only guard),
    `vericite/models/rationale.py` (selector model, inference `EvidenceSelector`),
    `vericite/train_rationale.py` (gate, smoke, training), `vericite/evaluation/
    rationale_threshold.py` (shared ≤3-sentence selection + threshold tuning),
    `configs/rationale_selector.json` — Phase 4.
  - `tests/`: 304 tests (+1 opt-in live test; 2 real-model integration tests when checkpoints exist) on synthetic fixtures (CPU only); tiny-model helpers in `tests/conftest.py`;
    `test_repo_hygiene.py` guards `.gitignore` (D-033).
  - `vericite/models/label.py` (label predictor, `LabelPredictor`), `vericite/train_label.py`,
    `vericite/label_experiment.py` (two-mode evaluation + pipeline), `vericite/training_utils.py`,
    `vericite/evaluation/label_inputs.py`, `configs/label_predictor.json` — Phase 5.
  - Both models trained; checkpoints in `checkpoints/finetuned/` (outside Git).
  - `vericite/pipeline.py` (`VeriCitePipeline`: the two models composed, D-038),
    `vericite/pipeline_experiment.py` (`evaluate-pipeline`), `vericite/text.py`
    (sentence splitter for non-SciFact text) — Phase 6.
  - `vericite/report/extract.py` + `document.py`: upload validation and TXT/MD/DOCX
    extraction into ordered blocks (`python -m vericite extract`) — Phase 8.
  - `vericite/report/references.py`, `citations.py`, `mapping.py`, `schema.py`: reference list,
    citation markers, citation-aware sentences, claim-reference rows (`parse-report`) — Phase 9.
  - `vericite/lookup/`: `semantic_scholar.py` (urllib client), `matching.py` (D-057), `cache.py`
    (SQLite), `resolve.py` (`Resolver`, `lookup_mapping`; `lookup-report`, `clear-cache`) — Phase 10.
  - `vericite/report/check.py`: `check_mapping` orchestrator, `verify_rows`, `load_models`, `ReportCheck`
    (`check-report`) — Phase 11 (D-059); `verify_mapping` added in Phase 12.
  - `vericite/app/`: `logic.py` (all app behaviour, plain functions) and `streamlit_app.py` (thin page);
    `python -m vericite app`; `.streamlit/config.toml` — Phase 12 (D-061, D-063).

```
data/raw/ --(scifact.load_*, validate)--> Claims + Corpus
   official train --(split.py)--> train | validation   (no shared claims/docs)
   each side --(examples.py)--> *_rationale.jsonl, *_label.jsonl
   official dev --> integrity check + count only (held out, D-005)
```

## Planned shape (approved direction; only vericite/, tests/, docs/ exist so far)
```
VerCite/
  vericite/            python package: data loading, splits, BM25, models, pipeline, eval
  scripts/             thin CLI entry points (download data, stats, train, evaluate, predict)
  tests/               pytest, tiny hand-made fixtures only (never real datasets)
  configs/             hyper-parameters and paths-from-env; no machine paths
  data/raw/            downloaded datasets          (generated, git-ignored)
  data/processed/      derived files (splits, examples) (generated, git-ignored)
  checkpoints/         model weights                 (generated, git-ignored)
  reports/generated/   metric JSON, plots            (generated, git-ignored)
  docs/                hand-written docs and summarised results (committed)
```

## Pipeline (to be built in Phases 4–5, see D-019)
```
claim + abstract
  -> split abstract into sentences
  -> rationale selector (DeBERTa-v3) scores each (claim, sentence)
  -> keep top <=3 sentences with score >= threshold (tuned on validation)
  -> label predictor (DeBERTa-v3) on (claim, selected sentences)
  -> SUPPORTS / CONTRADICTS / NEI + evidence sentences + uncalibrated score
Open-retrieval setting: BM25 over the SciFact corpus picks candidate abstracts first.
```

## Report verification — superseded design (D-017; replaced by the D-040 app below)
```
report.txt + references (number -> DOI)
  -> split report into sentences, find citation markers [n]
  -> for each cited DOI: abstract from local cache / user file / Semantic Scholar API
       (not found -> CITATION_NOT_FOUND; no abstract -> NO_ABSTRACT)
  -> split abstract into sentences
  -> pipeline above, once per (sentence, cited abstract)
  -> table: sentence | ref | verdict | evidence | score   (printed + reports/generated/)
```
Only DOIs leave the laptop. No language model, no web UI.
Uncited sentences: listed as "uncited — not checked". Stretch goal (D-018, opt-in
`--search`): sentence text -> Semantic Scholar search -> top 3–5 abstracts -> pipeline
-> separate "search-based" section of the output.

## Environment
Python 3.11.9 venv at `.venv/` (D-006). Laptop-only compute with RTX 3050 4 GB (D-003).

## Folders: source vs generated
| Folder | Kind | In Git? |
|---|---|---|
| `docs/`, `CLAUDE.md`, code, tests, configs | source | yes |
| `data/raw/` | downloaded third-party data | no |
| `data/processed/`, `data/interim/` | generated from raw by scripts | no |
| `checkpoints/`, `models/`, `runs/` | generated by training | no |
| `reports/generated/` | generated metrics/plots | no |

## Standalone application (D-040, D-047, D-061; built in Phases 8–12)
```
user's browser (localhost only)
   │  upload file, view results, download export
   ▼
vericite/app/streamlit_app.py (Streamlit) — thin page → vericite/app/logic.py  BUILT  Phase 12
   │
   ▼
vericite/report/check.py check_mapping(mapping, ...) -> ReportCheck  BUILT    Phase 11
   ├─ readers: TXT / MD / DOCX (stdlib); PDF excluded (D-049)   BUILT        Phase 8
   ├─ citation parser: [n], lists, ranges; reference list + DOIs   BUILT    Phase 9
   ├─ paper lookup: cache (SQLite) → Semantic Scholar API (urllib)  BUILT    Phase 10
   │      only DOIs / extracted titles leave the laptop; DOI first, then title (D-054, D-056);
   │      not found → CITATION_NOT_FOUND; failures → ABSTRACT_UNAVAILABLE (retried next run)
   └─ VeriCitePipeline.verify(claim, abstract sentences)  (existing, D-046)   Phase 6
          selector (Phase 4) → ≤3 sentences → label predictor (Phase 5)
   │
   ▼
ReportCheck (PRODUCT_SPEC §7) → JSON / CSV export
```
No network API of our own, no accounts, no other project. One command: `python -m vericite app`
(Phase 13) and `python -m vericite check-report <file>` (Phase 11). Phase numbers per D-050.
