# Phase 9 — Citation and reference mapping

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
Phase 8 `APPROVED` (D-052). `git status`: the Phase 8 work was still uncommitted (Claude Code's
own work, not the team's) — nothing could be overwritten, but Phase 8 and Phase 9 changes now
sit together in the working tree (offer made to commit Phase 8 separately).

## What was built (no network, no models, no UI)
| File | Purpose |
|---|---|
| `vericite/report/references.py` | find the reference section; parse numbered entries; DOI and (only when reliable) title |
| `vericite/report/citations.py` | numeric marker detection and range expansion; citation-aware sentence boundaries; author–year detection; marker stripping |
| `vericite/report/mapping.py` | `map_citations(document) -> ReportMapping`: rows, statuses, warnings |
| `vericite/report/schema.py` | `ReferenceEntry`, `ClaimCitationResult`, `Location`, `Warning`, `ReportMapping` (PRODUCT_SPEC §7 subset) |
| `python -m vericite parse-report <file>` | prints the mapping as JSON (UTF-8) |
| `tests/test_citation_mapping.py`, `tests/fixtures/citations/` | 45 tests, 7 synthetic scenario files |
Exact rules: **D-053**. Schema: `docs/REPORT_FORMAT_SUPPORT.md` (new section).

## Why a new sentence splitter was needed (measured, TEST_LOG run 85)
The general splitter (`vericite/text.py`, used for HealthVer) handles `claim [1]. Next` but:
`claim.[1] Next.[2]` → **one** sentence (both citations would be pinned on both claims), and
`claim. [1] Next` → `[1]` moved into the **next** sentence. The citation-aware splitter keeps
`claim.[1]` with its claim and turns `claim. [1] Next` into an explicit review case.

## Worked example (real output, synthetic fixture `tests/fixtures/reports/sample_report.txt`)
**Source sentence** (paragraph 1, sentence 1, characters 53–102):
`It was well tolerated in two small trials [2, 3].`
**Citation marker:** `[2, 3]` → numbers 2 and 3 (exact key match; no proximity).
**Reference entries** (from the reference list at the end of the file):
- `[2] Smith B. Tolerability of Drug X. Fake Journal of Pharmacology. 2021. https://doi.org/10.1234/fake.0002` → DOI `10.1234/fake.0002`
- `3. Lee C. A third fake study of Drug X. 2019.` → no DOI
**Claim–reference pairs** (two rows):

| row_id | claim_text_for_model | marker | ref | DOI | status | retrieval |
|---|---|---|---|---|---|---|
| `b1-s1-r2` | It was well tolerated in two small trials. | `[2, 3]` | 2 | 10.1234/fake.0002 | null (mapped) | not_attempted |
| `b1-s1-r3` | It was well tolerated in two small trials. | `[2, 3]` | 3 | — | null (mapped) | not_attempted |

Whole file: 7 mapped pairs, 1 `UNCITED` sentence ("Lifestyle advice is still recommended."),
0 review rows, no warnings. Reference 3 stays mapped; whether "no DOI" means `no_identifier` is
decided at paper lookup (Phase 10, P-15).

## Scenario results (all asserted exactly in tests)
| Scenario | Outcome |
|---|---|
| normal | each sentence → its own reference; exact text, location and offsets checked |
| multiple citations `[1, 2]` | 2 separate rows |
| ranges `[1-3]`, `[1–3]`, `[1, 3-4]` | 3, 3 and 3 rows; reversed `[3-1]` and wide `[1-30]`/`[1-25]` → `ambiguous_marker` |
| range reaching a missing entry (`[1-3]`, list 1–2) | whole marker `ambiguous_marker`, never half-expanded |
| missing entry `[5]` | `marker_without_reference` + report warning |
| duplicate number `[1]` ×2 / empty `[2]` | `duplicate_reference_number` / `empty_reference` |
| gaps, never-cited entries, same DOI twice, `[1] … [1]` in a sentence | warnings `reference_numbering_gap`, `uncited_reference`, `duplicate_reference`, `duplicate_marker` (one row) |
| `(see [1])`, `([2])`, `(e.g., [1, 2])` | mapped; model text "Drug X lowers blood pressure." etc. |
| `[2024]`, `[1.2]`, `[n=12]`, `x[1]=3` | not citations; the sentence is `UNCITED` |
| heading variants (`**References**`, `Works Cited`, `5. References:`, `Bibliography:`, `### 6.1 Sources:` …) | recognised; "Sources of funding" / "Referencing styles" are not |
| author–year `(Smith et al., 2020)`, `Kim (2018)`; unnumbered list | `unsupported_citation_style` rows; `unsupported_reference_format`; nothing mapped |
| `claim.[1]` / `A. [1] B [2].` / marker-only paragraph | mapped / `[1]` review showing A and B, `[2]` mapped to B, A not called uncited / review |
| no reference list | every marker `no_reference_list` |

## Known parsing limits
- Only numeric brackets with numbered lists (D-042). Author–year, superscripts, footnotes,
  `[1a]`, `(1)` are not mapped (author–year and superscripts are flagged for review).
- A bracket glued to a word on both sides (`a[1]b`) is treated as code, not a citation.
- Ranges wider than 20 numbers are not expanded.
- The last matching heading starts the reference list; it ends at the next heading. A report
  whose references are not under a recognised heading gets `no_reference_list`.
- Unnumbered lines inside the reference section continue the previous entry (or are counted
  in `unnumbered_reference_lines`); entries split across blocks without numbering are not joined.
- Titles are extracted only from quotes, Markdown italics or "(YYYY). Title." — often `None`.
- Sentence splitting is rule-based (abbreviation list in `vericite/text.py`); unusual
  abbreviations can still split a sentence. A sentence counts as a statement for `UNCITED` only
  with ≥ 4 words and a final `.` `!` `?`.
- Markers inside DOCX tables and footnotes are not seen (skipped in Phase 8, with warnings).

## Problems found during the phase
1. Generic sentence splitter mis-attributes markers → citation-aware splitter (above).
2. Marker stripping first removed `[1]` from `x[1]=3` and left `(see)` → now removes only
   detected markers and tidies empty brackets.
3. `A. [1] B` first marked A as `UNCITED` → fixed; review row shows both sentences.
4. A regex line was corrupted twice when edited through a shell heredoc (`\1` → a control
   character); caught by output checks, fixed with `chr(92)`, and a rule added to `CLAUDE.md`.
5. Mutation testing showed the 20-number span rule had no test of its own → test added.

## Tests (exact commands)
| Command | Result |
|---|---|
| `CUDA_VISIBLE_DEVICES="" python -B -m pytest -q -p no:warnings tests/test_citation_mapping.py` | **45 passed** |
| mutation runs (span limit, glued markers) | both caught; code restored |
| `CUDA_VISIBLE_DEVICES="" python -B -m pytest -q -p no:warnings` | **201 passed** |
The suite now takes ~29 s instead of ~12 s; `--durations` shows the new tests take ≤ 0.4 s
each — the extra time is PyTorch import/startup under machine load, not Phase 9 code.

## Manual verification (no Claude Code)
1. `python -m pytest tests/test_citation_mapping.py` → `45 passed`.
2. `python -m vericite parse-report tests\fixtures\reports\sample_report.docx` → `counts` shows 7
   mapped pairs; rows `b2-s1-r2` and `b2-s1-r3` share the sentence "It was well tolerated…".
3. Run it on `tests\fixtures\citations\problems.md` and read the `warnings` list: missing,
   duplicate, empty, gap, never-cited, same DOI, repeated marker.
4. Save a ChatGPT answer with `[n]` citations and a numbered reference list as `.docx` and run
   step 2 on it. Check: every marker either maps to the right number or has a `review_reason`.

## Acceptance checks
| Check | Result |
|---|---|
| Every citation mapped to exactly the intended reference or given an explicit review/error status | ✔ scenario table; no marker is dropped — invalid markers become `ambiguous_marker` rows |
| Multiple citations on one sentence → separate pairs | ✔ `[1, 2]`, `[2, 3]`, ranges |
| No unsupported mapping silently guessed | ✔ author–year, unnumbered lists, ambiguous positions, bad ranges → review |
| Parser tests offline and pass | ✔ 45 passed; mapping imports no network/model code (test) |
| No network, abstract retrieval or model inference | ✔ none |

## Changed files
New: `vericite/report/schema.py`, `references.py`, `citations.py`, `mapping.py`,
`tests/test_citation_mapping.py`, `tests/fixtures/citations/` (7 fixtures + README),
`docs/PHASE_REPORTS/PHASE_09.md`.
Modified: `vericite/__main__.py` (`parse-report`), `docs/REPORT_FORMAT_SUPPORT.md`,
`docs/PRODUCT_SPEC.md`, `README.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`
(D-053), `docs/TEST_LOG.md`, `docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`,
`docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **How do you avoid attaching the wrong reference to a sentence?** Only the number inside a
   citation marker in that sentence links it to a reference; position and proximity are never
   used. If the number is missing, duplicated or the entry is empty, the row goes to review.
2. **Why didn't you reuse your existing sentence splitter?** Tested on three citation styles, it
   merged two claims when the marker followed the full stop and moved a marker into the next
   sentence in another style. Citation attribution needs boundary rules that know about markers.
3. **Why isn't `[2024]` a citation?** Markers only contain 1–3 digit numbers; four digits are
   almost always a year. `[1.2]` and `x[1]` are excluded too. Tests cover each case.
4. **What happens with `[1-3]` if reference 3 doesn't exist?** The whole marker becomes
   `ambiguous_marker` for review. Expanding only part of it would silently change what the
   author cited.
5. **Why does a sentence like "Drug X improves sleep. [1] It also…" need review?** The marker
   stands between two sentences, so either could be the one it supports. VeriCite shows both and
   lets a person decide instead of guessing.

## Suggested commit message (not committed)
Phase 8 is also uncommitted; if committed together:
```
Add Phase 9 citation and reference mapping

Reference-section detection and numbered-entry parsing (raw text kept,
DOI, reliable titles only), numeric marker parsing with unambiguous range
expansion, a citation-aware sentence splitter, and map_citations(): one row
per (sentence, reference), explicit NEEDS_REVIEW reasons, UNCITED rows and
report warnings; `python -m vericite parse-report`. 45 tests on synthetic
scenario fixtures (D-053).
```
