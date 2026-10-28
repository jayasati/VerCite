# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **12 — Local app (upload, review, verify, export)** |
| Phase status | **APPROVED** (D-065) |
| Product | **Standalone local upload-and-check app** (D-040); spec `docs/PRODUCT_SPEC.md` |
| Formats | TXT, Markdown, DOCX; PDF excluded (D-049) |
| Citation style | numeric brackets + numbered reference list (D-042, D-053) |
| Compute mode | **A — laptop only** (D-025); no training planned |
| Models in use | selector `checkpoints/finetuned/phase4_rationale_selector_seed42` (threshold 0.15); label predictor `checkpoints/finetuned/phase5_label_predictor_seed42` |
| Locked until final evaluation (Phase 13, D-062) | official SciFact dev **and** HealthVer test |
| Next allowed phase | **Phase 13 — final held-out evaluation** (D-062); prompt in `docs/NEXT_PHASE_PROMPT.md`; start when the team says so |
| Git | branch `main`, no remote; fixes D-066–D-068 `1aea202`; Phase 12 `67fda9b`; Phase 11 `38e97b5` |

## Phase plan (D-047, shifted by D-050 and D-062)
0–12 ✔ · **13 final held-out evaluation** (SciFact dev,
HealthVer test, real-report set D-028; once, frozen) · 14 hardening, documentation, release

## Completed work
- Phases 0–8: see their reports.
- Phase 9: reference-list parsing, numeric markers, citation-aware sentences, claim–reference
  rows with explicit review reasons and warnings, `python -m vericite parse-report`
  (`PHASE_09.md`, D-053).
- Phase 10: Semantic Scholar client (DOI, then title search per D-054), local title matching
  with measured thresholds (D-057), SQLite success-only cache, offline/`--abstracts` mode,
  `lookup-report` and `clear-cache` (`PHASE_10.md`, D-056). One live DOI check: HTTP 200.
- Phase 11: `check_mapping` orchestrator runs the frozen Phase 6 pipeline on each resolved
  (claim, abstract) pair; statuses kept distinct from verdicts; `check-report` command (JSON);
  fake-pipeline tests + real-model integration smoke test (`PHASE_11.md`, D-059).
- Phase 12: local Streamlit app `python -m vericite app` — upload, preview, paper lookup with optional
  candidate choice, verification, filtered results with evidence and raw scores, CSV/Markdown/JSON
  export (`PHASE_12.md`, D-061–D-063).

## Test evidence
`python -m pytest` → **404 passed, 1 skipped** (live API test; TEST_LOG run 180).

## Actual results (validation / HealthVer DEV — not held-out; unchanged since Phase 6)
Oracle pipeline abstract-rationalized F1 0.732 (TF-IDF 0.314); BM25 top-3 0.486; HealthVer dev
given-evidence macro-F1 0.574; HealthVer dev pipeline 0.456.

## Blockers / decisions needed
- Uncommitted: D-069 calibration, D-070 demo features, D-071 retraining (not adopted), D-072 consistency
  warning, D-073/D-074 OpenAI second check (on by default in the app when a key is in .env).
- D-066–D-068 (made after Phase 12 approval at the team's request) committed as `1aea202`.
- Phase 12 approved (D-065) after review fixes B1, R1–R6 (D-064). **Still to do:** a teammate runs the
  manual real-browser steps in `docs/PHASE_12_APPROVAL_REVIEW.md` once and records them in TEST_LOG.
- Phase 11 review items #1, #2, #6 fixed in Phase 12; #3–#5, #7 still open (`PROJECT_STATE.json`).
- Phase 13 part C needs the real-report labels (D-028) committed; `annotation/labels/` is empty.
- P-15 resolved (**D-054**): title lookup approved in principle for references without a DOI and
  with a reliably extracted title; 12 rules (only the title is sent; weak or ambiguous matches go
  to review; failed requests kept separate from not-found).
- P-14, P-16, P-17 resolved (D-061, D-067, D-063).
- R1: back up the checkpoints. `.env`: remove unrelated keys.
- Team task: real-report set (D-028) committed before Phase 13.
