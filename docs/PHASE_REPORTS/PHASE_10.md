# Phase 10 — Paper lookup and abstract retrieval

*Date: 2026-10-27. Status: APPROVED (D-058).*

## Pre-flight gate
Phase 9 `APPROVED` (D-055) and D-054 recorded. `git status`: clean except two hash notes in the
state files (Claude Code's own) — nothing of the team's could be overwritten.
`parse-report tests/fixtures/reports/sample_report.docx` → 7 mapped pairs (TEST_LOG run 99).

## What was built (no models, no UI)
| File | Purpose |
|---|---|
| `vericite/lookup/semantic_scholar.py` | minimal `urllib` client: DOI lookup, title search, throttle, retries, optional `x-api-key`; `transport` is the only network function (tests replace it) |
| `vericite/lookup/matching.py` | title normalisation and similarity, year/author checks, `decide_title_match`, DOI-hit check (thresholds D-057) |
| `vericite/lookup/cache.py` | SQLite cache of successful answers, 30-day expiry, `clear_cache` |
| `vericite/lookup/resolve.py` | per-reference resolution (DOI → title → review), statuses, paper record, provenance, abstract sentences; `lookup_mapping` updates the Phase 9 rows |
| `vericite/report/schema.py` | `ReportMapping.resolutions`; counts gain `citation_not_found` / `abstract_unavailable` after lookup |
| `python -m vericite lookup-report <file> [--offline] [--abstracts f] [--refresh]` | JSON: rows with `paper`, `retrieval_status`, `abstract_provenance` + one resolution per reference |
| `python -m vericite clear-cache` | deletes `<data_dir>/cache/papers.sqlite` |
| `tests/test_lookup.py` | 51 offline tests (fake HTTP layer) + 1 live test skipped unless `VERICITE_LIVE_TESTS=1` |
| `.gitignore` `data/cache/`; `.env.example` empty `SEMANTIC_SCHOLAR_API_KEY=` | `tests/test_config.py` now allows that name but requires an empty value |
Decisions: **D-056** (provider, endpoints, limits, cache) and **D-057** (thresholds, measured).

## How one reference is resolved
1. **DOI present** → (`--abstracts` file entry for that DOI, if given) → cache → `GET /paper/DOI:<doi>`.
   - found and title agrees → abstract; found but title clearly different → `NEEDS_REVIEW` `title_mismatch`;
   - 404 and a reliable title → title search; a match there → `NEEDS_REVIEW` `doi_not_found_title_matched`
     (never silently swapped); no match → `CITATION_NOT_FOUND` `doi_and_title_not_found`;
   - 404 and no reliable title → `CITATION_NOT_FOUND` `doi_not_found`.
2. **No DOI, reliable title** (Phase 9 `title`) → `GET /paper/search?query=<title>&limit=5` →
   resolved / `NEEDS_REVIEW` `ambiguous_match` (candidates listed) / `CITATION_NOT_FOUND` `title_not_found`.
3. **Neither** → `NEEDS_REVIEW` `no_identifier`; nothing is sent.
4. Paper found without an abstract (missing or blank) → `ABSTRACT_UNAVAILABLE` `no_abstract_published`;
   no empty or invented abstract ever reaches the model.
5. Any failure (timeout, network, exhausted 429, 5xx, malformed body) → `ABSTRACT_UNAVAILABLE` with
   reason `network_unavailable` / `rate_limited` / `service_error` / `malformed_response` — never
   `CITATION_NOT_FOUND`; not cached, so the next run retries.
Rows already `NEEDS_REVIEW` or `UNCITED` from Phase 9 are left exactly as they were. A resolved row
keeps `status: null` (= ready for verification in Phase 11).

## Worked examples (real outputs; synthetic fixtures — not real papers)
The report is `REPORT` in `tests/test_lookup.py`; API answers are hand-written fixtures shaped
like the documented responses and served by the fake transport.

**DOI lookup** — reference `1. Smith, J. (2020). "Vitamin D and fracture risk in older adults". … https://doi.org/10.1234/FAKE.0001`
- request: `GET …/paper/DOI:10.1234/fake.0001?fields=paperId,title,abstract,year,authors,externalIds,url`
- row `b1-s0-r1` "Vitamin D lowers the risk of fractures." → `status: null`, `retrieval_status: resolved`
- provenance: `{"provider": "semantic_scholar", "provider_paper_id": "P1", "doi": "10.1234/FAKE.0001",
  "returned_title": "Vitamin D and fracture risk in older adults", "retrieved_at": "2026-10-27T13:56:32+00:00",
  "source": "semantic_scholar_api", "lookup": "doi", "sentence_count": 2, "splitter": "vericite.text.split_sentences"}`

**Ambiguous title** — reference `2. Lee, K. (2019). "Aerobic exercise and memory in adults". Brain Journal.` (no DOI)
- the only request: `GET …/paper/search?query=Aerobic+exercise+and+memory+in+adults&limit=5&fields=…`
- two candidates: "Aerobic exercise and memory in adults" (similarity 1.0) and "… in older adults" (0.925),
  both 2019, author Lee → `NEEDS_REVIEW` `ambiguous_match`, both listed. An exact title is **not**
  auto-accepted while another plausible candidate exists (D-057).

**Unresolved** — same reference, search answers `{"total": 0, "data": []}` → `CITATION_NOT_FOUND`
`title_not_found`; with HTTP 429 on every attempt instead → `ABSTRACT_UNAVAILABLE` `rate_limited`.

**Offline CLI** (TEST_LOG run 101): `lookup-report … --offline --abstracts abstracts.json` →
ref 1 resolved from the user file (`source: user_file`), refs 2 and 4 `ABSTRACT_UNAVAILABLE` `offline`,
ref 3 (`Ng T. Coffee notes.`) `NEEDS_REVIEW` `no_identifier`, one `UNCITED` sentence.

## Live check (real, one request; TEST_LOG run 100)
DOI `10.18653/v1/N18-3011` (used in the Semantic Scholar documentation), with the team's key from
`.env` (never printed): **HTTP 200 on the first attempt**, paperId `649def34f8be52c8b66281af98ae884c09aef38b`,
"Construction of the Literature Graph in Semantic Scholar", 2018, abstract of 697 characters. The URL
sent contained only the DOI and field list. Not a measure of reliability: Phase 7 saw 429s with the key.

## Privacy (tested)
- Requests contain only a DOI or the reference's extracted title (`test_only_dois_and_titles_leave_the_laptop`,
  `test_search_sends_only_the_title`); author names, years, journals, report and claim text are never sent.
- The key is only in the `x-api-key` header — never in URLs, output or the cache (`test_api_key_goes_only_in_the_header`,
  `test_cache_never_stores_key_or_report_text`).
- `--offline` sends nothing (`test_offline_mode_sends_nothing`).

## Problems found during the phase
- **SQLite file locked on Windows:** `with sqlite3.connect(...)` commits but does not close; `clear-cache`
  failed with `WinError 32`. Fixed with `contextlib.closing` (run 95).
- **Fake clock** in the first tests did not advance during sleeps, mixing throttle waits into back-off
  assertions — test bug, fixed (run 95).
- **Contradiction caught in review:** the cache docstring said "never not-found", but an empty title
  search was being cached. Now not cached, so a paper indexed later is found (run 98).
- **Duplicates without cache / after failure** were asked twice; a per-run memo now asks each DOI/title once (run 98).

## Known limits
- One provider: papers Semantic Scholar does not index, or indexes without an abstract, cannot be verified (P-16).
- Thresholds are set on hand-made pairs, not measured on real reports; they favour review over wrong acceptance.
- Author agreement is a simple surname check; transliterated or initial-only names may read as "unknown".
- Titles from Phase 9's `after_year` rule can be a journal name (e.g. `Sleep Journal, 4, 1-9`); such a search
  normally finds nothing similar → `CITATION_NOT_FOUND` `title_not_found`, which can be wrong — to be shown with
  the reference text so the user can judge.
- A large report can take minutes with a key (≥1.1 s per request, plus back-off on 429).

## Tests (exact commands)
```
python -B -m pytest tests/test_lookup.py      # 51 passed, 1 skipped
python -B -m pytest                           # 252 passed, 1 skipped (TEST_LOG run 103)
VERICITE_LIVE_TESTS=1 python -m pytest tests/test_lookup.py -k live   # optional, uses the network
```

## Manual verification (no Claude Code)
1. `python -m vericite lookup-report tests/fixtures/reports/sample_report.docx --offline` → (checked
   with an empty cache) 5 rows `ABSTRACT_UNAVAILABLE` `offline`, 2 rows `NEEDS_REVIEW` `no_identifier`
   (reference 3 has neither DOI nor reliable title); nothing sent.
2. With the network: the same without `--offline` — the fake DOIs give `CITATION_NOT_FOUND`
   `doi_not_found` (or `rate_limited` if throttled; never "not found" on 429).
3. Run it again — resolved papers come from the cache (`"source": "cache"`); `python -m vericite clear-cache`
   then deletes the file.
4. Search the output for your key — it must not appear.

## Acceptance checks
| Check | Evidence |
|---|---|
| DOI first, title fallback only with a reliable title | resolver order; `test_full_report_lookup`, `test_unknown_doi_with_matching_title_needs_review` |
| exact DOI / exact title / ambiguous / no result / no abstract | `test_exact_doi_match`, `test_exact_title_match_is_resolved`, `test_ambiguous_title_needs_review_with_candidates`, `test_no_result_for_title_is_citation_not_found`, `test_paper_without_abstract_is_abstract_unavailable_not_nei` |
| timeout / rate limit / malformed | `test_timeout_…`, `test_rate_limit_…`, `test_persistent_rate_limit_…`, `test_malformed_*`, `test_failures_are_abstract_unavailable_never_not_found` |
| cache hit / clear / expiry / no secrets | `test_cache_hit_avoids_the_network`, `test_cache_clear`, `test_cli_clear_cache`, `test_cache_expiry`, `test_cache_never_stores_key_or_report_text` |
| no ML models | `vericite/lookup/` imports no torch/transformers |
| tests need no network | fake transport; live test skipped by default |

## Changed files
New: `vericite/lookup/{__init__,semantic_scholar,matching,cache,resolve}.py`, `tests/test_lookup.py`,
`docs/PHASE_REPORTS/PHASE_10.md`. Modified: `vericite/__main__.py`, `vericite/report/schema.py`,
`tests/test_config.py`, `.gitignore`, `.env.example`, `CLAUDE.md`, `README.md`, `docs/ARCHITECTURE.md`,
`docs/DECISIONS.md`, `docs/PRODUCT_SPEC.md`, `docs/TEST_LOG.md`, `docs/PROJECT_STATE.md`/`.json`,
`docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **Why is a 429 not reported as "citation not found"?** A 429 means the service refused to answer
   right now; it says nothing about whether the paper exists. Calling it "not found" would tell the
   user a real citation might be fabricated. Only a successful answer (DOI 404, or a search that ran
   and found nothing similar) can give `CITATION_NOT_FOUND`; failures give `ABSTRACT_UNAVAILABLE` and are retried.
2. **Why `/paper/search` and not `/paper/search/match`?** The match endpoint returns only the single best
   hit, so two near-identical papers would look like one confident answer. With the top 5 we can see
   that several are plausible and send the row to review (D-054 rule 6).
3. **How were the thresholds chosen, and what is the trade-off?** By measuring similarity on title pairs
   with known differences (D-057): typos ≥0.99, one changed word 0.92, subtitle 0.84, different papers
   ≤0.52. Auto-accept needs ≥0.97 plus year and author agreement and no rival. Accepting the wrong paper
   would verify a claim against the wrong abstract, so near misses go to review.
4. **What exactly leaves the laptop, and how do you know?** Only a DOI or the extracted title, plus the
   field list, and the key in a header. Tests capture every request through the fake transport and
   assert that claim text, author names, journals and the key are not in any URL.
5. **Why cache only successes, and why expire them?** A failure or "not found" may change (service
   back up, paper newly indexed), so it must be retried. Successful answers rarely change; caching them
   avoids the 1 request/s limit and repeat requests. 30-day expiry and `--refresh` handle corrections.

## Suggested commit message (not committed)
```
Phase 10: paper lookup and abstract retrieval (Semantic Scholar, cache, offline)

- vericite/lookup: urllib client (DOI + title search, throttle, retries, x-api-key),
  title matching with measured thresholds (D-057), SQLite success-only cache, resolver
- lookup-report / clear-cache commands; offline mode and --abstracts file
- failures kept apart from not-found; no abstract -> ABSTRACT_UNAVAILABLE
- 51 mocked tests + optional live test; one live DOI check recorded
- D-056, D-057; docs and state -> COMPLETED_WAITING_FOR_APPROVAL
```
