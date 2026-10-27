# Next phase prompt — Phase 10: paper lookup and abstract retrieval

*Run only after the team approves Phase 9. P-15 is answered (D-054). Not executed automatically.*

Read `CLAUDE.md`, `docs/PRODUCT_SPEC.md` (§5–§9), `docs/REPORT_FORMAT_SUPPORT.md`,
`docs/DECISIONS.md` (D-040–D-054), `docs/ARCHITECTURE.md`, `docs/PROJECT_STATE.md` / `.json`,
`docs/PHASE_REPORTS/PHASE_07.md` (§5, live API findings) and `PHASE_09.md`. Inspect `git status`.
Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 9 APPROVED in the project state and D-054 recorded. Otherwise stop.
- No uncommitted user changes your work could overwrite.
- `python -m vericite parse-report tests/fixtures/reports/sample_report.docx` still gives 7 mapped pairs.

GOAL
For every mapped claim–reference row, identify the cited paper and obtain its abstract — or a
clear status saying why not. No model inference, no UI.

TASKS
1. A small Semantic Scholar client over the standard library (`urllib`): `GET
   /graph/v1/paper/DOI:<doi>?fields=title,abstract,year,externalIds,url`; timeouts; retry with
   exponential backoff on HTTP 429/5xx (honour `Retry-After`); throttle to well above 1 s per
   request; optional `SEMANTIC_SCHOLAR_API_KEY` from the environment or `.env` sent as
   `x-api-key` — never logged, printed or committed. Only DOIs and, per D-054, the reliably
   extracted title are sent; report text, claims and other references never leave the laptop.
2. SQLite cache at `<data_dir>/cache/papers.sqlite` (git-ignored): paper metadata and abstracts
   keyed by normalised DOI/query, with retrieval time; each paper fetched at most once.
   `python -m vericite clear-cache`. No report text in the cache.
3. Offline option: an abstracts JSON file keyed by DOI (`--abstracts`) for demos without network.
4. Statuses (PRODUCT_SPEC §5–§6): `CITATION_NOT_FOUND` **only** after an HTTP 404 "not found";
   network errors / timeouts / exhausted 429 → `ABSTRACT_UNAVAILABLE` with reason
   `network_unavailable` / `rate_limited` — never "not found"; paper without abstract →
   `ABSTRACT_UNAVAILABLE` (`no_abstract_published`); title clearly different from the cited
   title → `NEEDS_REVIEW` (`title_mismatch`).
   **Title lookup (D-054, all 12 rules):** only when there is no DOI and Phase 9 set a reliable
   `title`; request title, DOI, year, authors, abstract, URL; validate candidates locally against
   the reference (title similarity; year and author names when present); one confident match →
   resolved; several plausible → `NEEDS_REVIEW` (`ambiguous_match`, candidates listed); only weak
   → `NEEDS_REVIEW` (`ambiguous_match`); successful search with no candidate →
   `CITATION_NOT_FOUND`; no DOI and no reliable title → `NEEDS_REVIEW` (`no_identifier`).
   Define and justify the similarity thresholds with test cases; record them as a decision. Fill `paper`, `retrieval_status` and
   `abstract_provenance` on each row; split abstracts with `vericite.text.split_sentences`.
5. Duplicate DOIs and papers cited by many sentences: one lookup, shared result.
6. `python -m vericite lookup-report <file> [--abstracts f] [--offline]` printing the rows with
   lookup results as JSON.
7. Tests with a fake HTTP layer only (no network in tests): 200, 404, 429→200, 429 exhausted,
   timeout, missing abstract, title mismatch, duplicate DOIs, cache hit, offline file; title
   search: one confident match, several plausible, only weak, none, no reliable title; a test
   that only successful "not found" answers lead to `CITATION_NOT_FOUND`; a test that the
   request contains only the DOI or the title (no report/claim text); the API key never appears
   in output or logs.
8. One documented live manual check with a known-good DOI (record the real response status only).
9. Do NOT call the models (Phase 11), build any UI (Phase 13), or open `annotation/` labels, the
   SciFact dev split or HealthVer test.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_10.md` (what was built, real outputs, live check, limitations, manual
steps, 5 viva Q&A); update TEST_LOG, PROJECT_STATE (.md/.json → COMPLETED_WAITING_FOR_APPROVAL),
DECISIONS, ARCHITECTURE, README, `.gitignore` (cache), `.env.example` (empty
`SEMANTIC_SCHOLAR_API_KEY=`); write but do not run NEXT_PHASE_PROMPT.md for Phase 11. Suggest a
commit message; do not commit. Stop.
