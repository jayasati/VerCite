# Phase 11 — Report-check engine (Phase 6 models on resolved citations)

*Date: 2026-10-27. Status: APPROVED (D-060).*

## Pre-flight gate (TEST_LOG runs 104–107)
- Phase 10 `APPROVED` (D-058); next allowed phase 11. `git status`: only the two state-file hash
  notes from the Phase 10 commit (Claude Code's own) were uncommitted.
- Both Phase 6 checkpoints present; weight SHA-256 equal to the Phase 6 fingerprints
  (`c6472ba0…cbb3` selector, `174a806c…176f` label predictor).
- Inference code since Phase 6 (`ddc09b8`): only the approved D1 change in `VeriCitePipeline.load`;
  `verify`, models, splitter, threshold logic and label mapping unchanged.
- Real pipeline loads on cuda and cpu; threshold 0.15, max length 256.

## What was built (no training, no UI)
| File | Purpose |
|---|---|
| `vericite/report/check.py` | `check_mapping` (the one orchestrator), `verify_rows`, `model_input`, `load_models`, `ReportCheck` |
| `python -m vericite check-report <file> [--offline] [--abstracts f] [--refresh] [--device cpu\|cuda] [--output f.json]` | read → map → look up → verify → JSON; exit 3 when models are not installed |
| `tests/test_check_report.py` | 17 unit tests with a fake pipeline + 1 real-model integration smoke test |
| `tests/fixtures/check/` | synthetic report, synthetic abstracts (each starts "SYNTHETIC ABSTRACT, NOT A REAL STUDY."), README with the expected path |
Design: **D-059**. Phase 6 code and evaluation outputs were not changed (run 113).

## Data flow (as implemented)
1. CLI reads the file in memory: `extract_upload` → `map_citations` (Phases 8–9).
2. `load_models` → `VeriCitePipeline.load` on the Phase 6 checkpoints, or `ModelStatus(available=False)`.
3. `check_mapping` → `lookup_mapping` (Phase 10): each reference resolved once; rows get a paper or a status.
4. `verify_rows`: for each row still `status=None`: `model_input` → (claim without markers, that
   reference's abstract sentences) → `pipeline.verify` once per distinct input → `VERIFIED` + verdict,
   evidence, scores copied from `VerificationResult.to_dict()`. Any other row is left as it is.
5. `ReportCheck.to_dict()` → JSON with counts per status and per verdict.

## Which rows reach the model
| Row after lookup | Model called? | Result |
|---|---|---|
| paper + abstract resolved | yes, once per distinct (claim, abstract) | `VERIFIED` + SUPPORTS / CONTRADICTS / NEI |
| `CITATION_NOT_FOUND`, `ABSTRACT_UNAVAILABLE`, `NEEDS_REVIEW`, `UNCITED` | no | status kept, `verdict = null` |
| empty claim text or abstract sentence | no | `VERIFICATION_ERROR` `invalid_input` |
| models not installed / fail to load | no | `VERIFICATION_ERROR` `model_unavailable`; CLI exit 3 + stderr message |
| `verify` raises for one pair | tried | that row `VERIFICATION_ERROR` `unexpected_error (Type)`; others continue |

## Synthetic example — fake pipeline (unit test, deterministic; not model output)
`tests/fixtures/check/synthetic_report.md` with the fake pipeline's fixed answers
(`test_fixture_processing_path_is_exact`):

| row | status | verdict / reason |
|---|---|---|
| b1-s0-r1 "lowered … [1]" | VERIFIED | SUPPORTS (fixed by the fake) |
| b1-s1-r2 "raised … [2]" | VERIFIED | CONTRADICTS (fixed by the fake) |
| b1-s2-r1 / b1-s2-r2 "tested … [1, 2]" | VERIFIED ×2 | two separate calls, one abstract each |
| b1-s3-r3 "sleep quality [3]" | VERIFIED | NEI `no_evidence_selected` |
| b1-s4-r4 [4] | ABSTRACT_UNAVAILABLE `no_abstract_published` | — |
| b1-s5-r5 [5] | NEEDS_REVIEW `no_identifier` | — |
| b1-s6 | UNCITED | — |
| b1-s7-r1 repeat of b1-s0 | VERIFIED | shared result; 5 model calls for 6 verified rows |

## Real-model output (run 111; real Phase 6 checkpoints, synthetic text — NOT an accuracy result)
Same fixture, `--offline --abstracts`, cuda (cpu gave the same verdicts and evidence; max score difference 3.1e-7):

| row | claim (markers removed) | verdict | evidence id | raw scores S / NEI / C |
|---|---|---|---|---|
| b1-s0-r1 | Drug X lowered systolic blood pressure in adults. | SUPPORTS | 2 | 0.981 / 0.018 / 0.000 |
| b1-s1-r2 | Drug X raised systolic blood pressure in adults. | CONTRADICTS | 2 | 0.001 / 0.000 / 0.999 |
| b1-s2-r1 | Drug X was tested in randomised trials of adults. | SUPPORTS | 1 | 1.000 / 0.000 / 0.000 |
| b1-s2-r2 | (same claim, abstract 2) | SUPPORTS | 1 | 1.000 / 0.000 / 0.000 |
| b1-s3-r3 | Drug X improves sleep quality. | NEI `no_evidence_selected` | — | null |
| b1-s7-r1 | repeat of b1-s0 | SUPPORTS (shared) | 2 | 0.981 / 0.018 / 0.000 |
Other rows: ABSTRACT_UNAVAILABLE, NEEDS_REVIEW, UNCITED, with no verdict. `models` recorded the two
Phase 6 SHA-256 values, threshold 0.15, max length 256, device; `git_commit` `01e37a3` — note: the
Phase 11 code itself was still uncommitted at that time (`git_commit` does not yet mark a dirty tree; review item #1).
Wall time ≈ 33 s per run, mostly model loading and hashing ≈ 1.5 GB of weights.
Scores are raw softmax outputs, **not calibrated**; on easy synthetic sentences they are near 0/1 — this says
nothing about real reports.

## Tests (exact commands)
```
python -B -m pytest tests/test_check_report.py   # 18 passed (incl. integration smoke test, ~20 s)
python -B -m pytest                              # 270 passed, 1 skipped (live API test)
```
The integration test is skipped with reason "BLOCKED: Phase 6 checkpoints not installed" on a laptop
without the weights; it then uses no substitute model.

## Problems found during the phase
- A test of mine rewrote the fixture text and left `[1, 2]` pointing at a missing reference — test bug,
  replaced by an explicit two-sentence report (run 108).
- Mutation testing (run 110): all 7 mutants caught; no gaps found.

## Known limits
- Synthetic fixtures only; no measured accuracy on real reports (that is Phase 12, D-028 set).
- Each `check-report` run reloads the models and re-hashes the weights (~30 s overhead); the app (Phase 13)
  can keep them loaded.
- The synthetic abstracts' first sentence ("SYNTHETIC ABSTRACT…") is part of the model input, as any
  abstract sentence would be.
- CSV export not built (not in this phase's prompt); JSON only (D-059).
- Verdicts judge the abstract only — not full text, tables or figures; trained on biomedical claims.

## Manual verification (no Claude Code)
1. `python -m vericite check-report tests/fixtures/check/synthetic_report.md --offline --abstracts tests/fixtures/check/synthetic_abstracts.json --device cpu --output out.json`
   → exit 0; `counts.status` VERIFIED 6, ABSTRACT_UNAVAILABLE 1, NEEDS_REVIEW 1, UNCITED 1; `model_calls` 5.
2. Same with `VERICITE_CHECKPOINT_DIR` pointing at an empty folder → exit 3, stderr
   "models are not installed …", no verdicts.
3. Open `out.json`: each VERIFIED row shows its sentence, marker, reference text, paper DOI, provenance,
   evidence sentences and `score_note`.

## Acceptance checks
| Check | Evidence |
|---|---|
| only valid claim + actual retrieved abstract reach the model | `test_model_receives_the_claim_and_exactly_its_own_abstract`, `test_non_resolved_rows_never_reach_the_model`, `test_invalid_input_is_not_sent` |
| traceable rows | `test_rows_are_traceable_to_sentence_citation_and_paper` |
| statuses distinct from verdicts | `test_fixture_processing_path_is_exact`, `test_model_loading_failure_gives_errors_not_fake_verdicts` |
| multiple citations → separate results | `test_multiple_citations_give_separate_runs_never_combined_abstracts` |
| multiple claims per paper; duplicate pair | `test_one_paper_cited_by_several_claims_verifies_each_claim`, `test_duplicate_pair_is_verified_once_and_shared` |
| SUPPORTS / CONTRADICTS / NEI / no evidence | fixture path + `test_verdict_evidence_and_scores_are_copied_unchanged` |
| unresolved / unavailable abstract | `test_unresolved_citation_is_not_verified`, `test_unavailable_abstract_and_network_failure_are_not_verified` |
| model loading failure, no fake predictions | `test_model_loading_failure_…`, `test_cli_without_models_reports_not_installed` |
| raw, uncalibrated scores | `test_scores_are_described_as_raw_and_uncalibrated` |
| offline tests pass | fake pipeline + `--offline --abstracts`; 270 passed |
| Phase 6 artifacts preserved | run 113 |

## Changed files
New: `vericite/report/check.py`, `tests/test_check_report.py`, `tests/fixtures/check/{synthetic_report.md,synthetic_abstracts.json,README.md}`,
`docs/PHASE_REPORTS/PHASE_11.md`. Modified: `vericite/__main__.py`, `CLAUDE.md`, `README.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PRODUCT_SPEC.md`, `docs/TEST_LOG.md`,
`docs/PROJECT_STATE.md`/`.json`, `docs/NEXT_PHASE_PROMPT.md`.

## Five viva questions with answers
1. **Why not send all cited abstracts of a sentence to the model together?** The models were trained
   and evaluated on one claim with one abstract. Mixing abstracts creates an input they never saw and
   makes the verdict untraceable — you could not say which paper supports the claim. `[1, 2]` gives two
   rows, each judged against its own paper.
2. **How do you know the app uses the same models as the Phase 6 results?** It loads the same folders
   through the same `VeriCitePipeline`, and records the SHA-256 of both weight files in every result;
   they equal the Phase 6 fingerprints. The integration test asserts this, and the inference code has
   only the approved D1 change since Phase 6.
3. **Why is NEI a verdict but ABSTRACT_UNAVAILABLE not?** NEI means the model read the abstract and found
   it does not establish the claim. ABSTRACT_UNAVAILABLE means the model never ran. Calling that NEI
   would present a missing input as a judgement about the paper.
4. **Are the scores confidence?** No. They are the label model's softmax outputs on the selected evidence,
   never calibrated; 0.98 does not mean 98 % chance of being right. The output says so in `score_note`,
   and on synthetic text they are near 0 or 1, which shows how uninformative they can be.
5. **What happens if the checkpoints are missing?** Upload, mapping and lookup still run; every row that
   would have been verified becomes `VERIFICATION_ERROR` `model_unavailable`, the command exits with 3 and
   prints "models are not installed". There is no fallback model, so no verdict is ever invented.

## Suggested commit message (not committed)
```
Phase 11: report-check engine on the frozen Phase 6 pipeline

- vericite/report/check.py: check_mapping orchestrator (lookup -> verify -> ReportCheck),
  one run per (claim, abstract), shared identical inputs, statuses kept distinct from verdicts
- check-report command (JSON; exit 3 when models are not installed)
- synthetic fixture + 17 fake-pipeline tests + real-model integration smoke test
- D-059; docs and state -> COMPLETED_WAITING_FOR_APPROVAL
```
