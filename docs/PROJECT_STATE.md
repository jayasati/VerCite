# VeriCite — Project State

*Last updated: 2026-10-27*

| Field | Value |
|---|---|
| Current phase | **9 — Citation and reference mapping** |
| Phase status | **APPROVED** (D-055) |
| Product | **Standalone local upload-and-check app** (D-040); spec `docs/PRODUCT_SPEC.md` |
| Formats | TXT, Markdown, DOCX; PDF excluded (D-049) |
| Citation style | numeric brackets + numbered reference list (D-042, D-053) |
| Compute mode | **A — laptop only** (D-025); no training planned |
| Models in use | selector `checkpoints/finetuned/phase4_rationale_selector_seed42` (threshold 0.15); label predictor `checkpoints/finetuned/phase5_label_predictor_seed42` |
| Locked until final evaluation (Phase 12, D-050) | official SciFact dev **and** HealthVer test |
| Next allowed phase | **Phase 10 — paper lookup & abstracts**; prompt in `docs/NEXT_PHASE_PROMPT.md`; start when the team says so |
| Git | branch `main`, no remote; last commit `a2ff038` (Phase 7). **Phases 8 and 9 not committed.** |

## Phase plan (D-047 as shifted by D-050)
0–8 ✔ · 9 citation & reference mapping ✔ · 10 paper lookup & abstracts ·
11 report-check engine & export · **12 final held-out evaluation** (SciFact dev, HealthVer test,
real-report set D-028; once, frozen) · 13 standalone app · 14 hardening, documentation, release

## Completed work
- Phases 0–8: see their reports.
- Phase 9: reference-list parsing, numeric markers, citation-aware sentences, claim–reference
  rows with explicit review reasons and warnings, `python -m vericite parse-report`
  (`PHASE_09.md`, D-053).

## Test evidence
`python -m pytest` → **201 passed** (TEST_LOG run 92).

## Actual results (validation / HealthVer DEV — not held-out; unchanged since Phase 6)
Oracle pipeline abstract-rationalized F1 0.732 (TF-IDF 0.314); BM25 top-3 0.486; HealthVer dev
given-evidence macro-F1 0.574; HealthVer dev pipeline 0.456.

## Blockers / decisions needed
- P-15 resolved (**D-054**): title lookup approved in principle for references without a DOI and
  with a reliably extracted title; 12 rules (only the title is sent; weak or ambiguous matches go
  to review; failed requests kept separate from not-found).
- P-14 UI library (needed by Phase 13); P-16/P-17 optional.
- Commit Phases 8 and 9 (not yet committed). R1: back up the checkpoints. `.env`: remove unrelated keys.
- Team task: real-report set (D-028) committed before Phase 12.
