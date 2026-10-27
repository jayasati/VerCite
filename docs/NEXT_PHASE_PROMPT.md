# Next phase prompt — Phase 8: report reading and citation mapping

*Run only after the team approves Phase 7 and answers P-13 (PDF). Not executed automatically.*

Read `CLAUDE.md`, `docs/PRODUCT_SPEC.md`, `docs/PROJECT_BRIEF.md`, `docs/PROJECT_STATE.md`,
`docs/PROJECT_STATE.json`, `docs/DECISIONS.md` (D-040–D-047), `docs/ARCHITECTURE.md` and
`docs/PHASE_REPORTS/PHASE_07.md`. Inspect `git status`. Do not rely on chat history.

PRE-FLIGHT GATE
- Phase 7 APPROVED and P-13 answered in the project state. Otherwise stop.
- No uncommitted user changes your work could overwrite.

GOAL
Turn an uploaded report file into a checked mapping of cited sentences to bibliography entries
— no network, no models.

TASKS
1. First fix **D1**: `VeriCitePipeline.load` must raise `PipelineLoadError` for any loading
   failure (e.g. a corrupted `model.safetensors`), with a test.
2. Typed result-contract dataclasses from PRODUCT_SPEC §7 in a new `vericite/report/` package
   (only the fields this phase can fill; the rest stay empty/`not_attempted`).
3. Readers: TXT, Markdown, DOCX (standard library), and PDF only if P-13 approved. Limits and
   malformed-file errors per PRODUCT_SPEC §3/§6; nothing written to disk.
4. Paragraph and sentence segmentation with locations; reference-section detection; numbered
   entry parsing; DOI extraction.
5. Citation-marker parser: `[1]`, `[1, 2]`, ranges and mixes, expanded only when unambiguous
   (PRODUCT_SPEC §4); author–year detection → warning + `NEEDS_REVIEW`; markers stripped from
   the model text.
6. Mapping with the statuses this phase can decide: `UNCITED`, `NEEDS_REVIEW`
   (`no_reference_list`, `marker_without_reference`, `ambiguous_marker`,
   `unsupported_citation_style`, `no_identifier`) and report warnings (`duplicate_reference`, …).
7. `python -m vericite parse-report <file>` printing the mapping as JSON.
8. Tests on small hand-made fixture files covering every format and every edge case in
   PRODUCT_SPEC §4/§6 that needs no network; assert that this code imports neither the network
   client nor torch.
9. Do NOT add network lookups (Phase 9), model calls (Phase 10), or any UI (Phase 12). Do not
   open `annotation/` labels, the SciFact dev split or HealthVer test.

CLOSEOUT
`docs/PHASE_REPORTS/PHASE_08.md` (what was built, real outputs on fixtures, limitations,
5 viva Q&A); update TEST_LOG, PROJECT_STATE (.md/.json → COMPLETED_WAITING_FOR_APPROVAL),
DECISIONS, ARCHITECTURE, README; write but do not run NEXT_PHASE_PROMPT.md for Phase 9.
Suggest a commit message; do not commit. Stop.
