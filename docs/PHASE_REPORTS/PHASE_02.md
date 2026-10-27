# Phase 2 — Data loading, split and example building

*Date: 2026-10-27. Status: COMPLETED_WAITING_FOR_APPROVAL.*

## Pre-flight gate
First attempt: Phase 1 was `COMPLETED_WAITING_FOR_APPROVAL`, not approved, so work
stopped. The team then replied "Phase 1 approved" and work began. Uncommitted
changes before starting were only the commit-hash record in the state files.

Scope note: the team's prompt includes example building, which D-009 had put in
Phase 3. Followed the prompt; recorded as D-011.

## What was done
1. Found official sources and licences; downloaded SciFact and HealthVer with a
   checksum-pinned, standard-library downloader (`python -m vericite download`).
   Manifest: `docs/DATA_MANIFEST.md`.
2. Inspected the real files and documented the schema (`docs/DATA.md`).
3. Loader + validation for SciFact (doc ids, claim ids, labels, evidence references,
   sentence index ranges) and HealthVer (columns, labels, empty fields, duplicate ids).
4. Grouped, deterministic train/validation split of official train (D-012).
5. Official dev: only integrity-checked and its rows counted. No examples, no label
   counts, no exploration.
6. Rationale-selector and label-predictor example builders (D-013); NEI evidence is
   1–3 sampled sentences, never empty, enforced in the code, tests and `prepare`.
7. HealthVer labels mapped after inspection; evaluation-only (D-013).
8. 30 new tests (40 total). Data README and manifest. No model was trained.

## Observed counts (from `python -m vericite prepare`, TEST_LOG run 22)

**SciFact files**
| Item | Count |
|---|---|
| Corpus abstracts | 5,183 (unique doc ids; 977 structured) |
| Official train claims | 809 |
| Official dev claims (held out) | 300 — integrity check passed; nothing else looked at |
| Official test claims | 300; rows with labels/evidence: **0** (confirms D-005) |
| Cross-validation folds | each contains all 300 dev claims → never used (D-014) |

**Our split of official train** (seed 42, target 20 %)
| | Train | Validation |
|---|---|---|
| Claims | 646 | 163 |
| (claim, cited doc) pairs | 732 | 187 |
| — SUPPORTS / CONTRADICTS / NEI | 291 / 159 / 282 | 79 / 35 / 73 |
| Rationale examples (positive) | 6,733 (823) | 1,693 (202) |
| Label examples SUPPORTS / CONTRADICTS / NEI | 481 / 286 / 282 | 135 / 55 / 73 |
| Label examples with empty evidence | **0** | **0** |
| Shared claims / shared docs across split | 0 / 0 | |

Cross-checks against the raw files: SUPPORT evidence sets 616 = 481 + 135; CONTRADICT
sets 341 = 286 + 55; NEI pairs 355 = 282 + 73; cited docs 919 = 732 + 187.
Validation is 163, one above the target 162, because whole groups are kept together.

**HealthVer** (mapped labels, evaluation only)
| Split | Pairs | SUPPORTS | CONTRADICTS | NEI |
|---|---|---|---|---|
| train | 10,590 | 3,782 | 2,411 | 4,397 |
| dev | 1,917 | 533 | 391 | 993 |
| test | 1,823 | 671 | 425 | 727 |
Total 14,330, matching the HealthVer README.

Checksums: all in `docs/DATA_MANIFEST.md`. Processed-file SHA-256s (seed 42) are in
TEST_LOG run 25.

## One example from each training task (from our train split)

**Rationale selector.** Claim 2: *"1 in 5 million in UK have abnormal PrP
positivity."* Cited abstract 13734012, sentence 4: *"RESULTS Of the 32,441 appendix
samples 16 were positive for abnormal PrP, indicating an overall prevalence of 493
per million population…"* → `is_evidence = 1`. Sentence 0 of the same abstract
(*"OBJECTIVES To carry out a further survey of archived appendix samples…"*) →
`is_evidence = 0`. In plain words: the model is shown one sentence at a time and
learns to say "this sentence is about the claim's actual question"; the objectives
sentence is on-topic but says nothing about the prevalence figure.

**Label predictor — CONTRADICTS.** Same claim, evidence = sentence 4. 493 per million
is about 1 in 2,000, not 1 in 5 million, so the abstract contradicts the claim.

**Label predictor — SUPPORTS.** Claim 22: *"76-85% of people with severe mental
disorder receive no treatment in low and middle income countries."* Evidence: *"…76.3%
to 85.4% in less-developed countries received no treatment in the 12 months before
the interview."* The numbers match, so the label is SUPPORTS.

**Label predictor — NEI.** Claim 0: *"0-dimensional biomaterials lack inductive
properties."* Cited abstract 31715818 has no gold evidence, so we sampled sentences
[0, 1, 3] about nanotechnology and stem cells. They are on-topic but do not state
whether 0-D biomaterials are inductive → NEI. The evidence is deliberately non-empty
so the model must read it rather than detect "blank means NEI".

## Problems found and how they were handled
1. **Stale bytecode during a mutation check (my process error, fixed).** To prove the
   NEI test can fail, I temporarily changed `randint(1,…)` to `randint(0,…)` and back.
   Both edits fell in the same second with the same file size, so Python kept running
   the cached mutated `.pyc`. `prepare` then produced different label files, which the
   determinism check caught (TEST_LOG run 23). After clearing `__pycache__`,
   output matched the first correct run byte-for-byte under several hash seeds
   (run 24). As a second safety net, `prepare` now refuses to write output if any
   label example has empty evidence.
2. **NEI evidence-length shortcut (open, P-6).** NEI evidence sizes are 1/2/3 sentences
   92/95/95 times in train, but SUPPORTS/CONTRADICTS evidence is 1 sentence in 717 of
   767 cases. A model may learn "longer evidence ⇒ NEI". Not changed, because it would
   refine an approved rule. Recommendation: sample NEI sizes from the gold size
   distribution before the label predictor is trained.
3. **Licence discrepancy** between SciFact's official `LICENSE.md` (CC BY 4.0 / ODC-By)
   and its Hugging Face card (CC BY-NC 2.0). Recorded; the official source is used.
4. HealthVer evidence is a snippet without sentence rationales, so it can evaluate
   only the label predictor (or the full pipeline treating the snippet as the
   abstract), not rationale selection.

## Acceptance checks
| Check | Result |
|---|---|
| Small fixture loads correctly | ✔ `test_fixture_loads_with_labels_and_evidence`, `test_fixture_loads` (HealthVer) |
| Real files pass schema/count/integrity checks | ✔ `prepare` exit 0; counts above; checksums verified (run 21b) |
| Split deterministic, leakage checks pass | ✔ tests + identical processed files across runs/hash seeds; 0 shared claims/docs |
| Tests prove NEI evidence is sampled and non-empty | ✔ `test_nei_examples_have_sampled_non_empty_evidence`, `test_nei_sampler_never_returns_empty_or_too_many`; mutation made 6 fail |
| Official dev not used for tuning | ✔ only loaded for validation + row count; 0 dev claim ids in any processed file (run 23) |
| Manifest records what was actually downloaded | ✔ nothing BLOCKED; all sources downloaded |

## Changed files
New: `vericite/data/__init__.py`, `download.py`, `scifact.py`, `healthver.py`,
`split.py`, `examples.py`, `prepare.py`; `tests/test_download.py`,
`test_scifact_loader.py`, `test_split.py`, `test_examples.py`, `test_healthver.py`;
`tests/fixtures/scifact/corpus.jsonl`, `tests/fixtures/scifact/claims.jsonl`,
`tests/fixtures/healthver_sample.csv`; `docs/DATA.md`, `docs/DATA_MANIFEST.md`,
`docs/PHASE_REPORTS/PHASE_02.md`.
Modified: `vericite/__main__.py` (`download`, `prepare` commands), `README.md`,
`tests/fixtures/README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`
(D-011…D-014, P-6), `docs/PROJECT_STATE.md`, `docs/PROJECT_STATE.json`,
`docs/TEST_LOG.md`, `docs/NEXT_PHASE_PROMPT.md`.
Generated, git-ignored, not committed: `data/raw/**`, `data/processed/scifact/**`.

## Five viva questions with answers
1. **Why split by groups of claims rather than by single claims?** Several SciFact
   claims are written from the same paper. If one went to train and its sibling to
   validation, the model would be validated on an abstract it already studied, and
   validation scores would be too optimistic.
2. **Why is the official dev split loaded at all if it is held out?** Only to check
   that its ids and evidence references are valid and to count rows, so a broken file
   is found now, not in the final week. We build no examples from it and don't look
   at its labels.
3. **Why one label example per evidence set instead of all evidence sentences merged?**
   Each gold set is the minimal evidence that justifies the label, and almost all are
   ≤ 3 sentences, which matches what the selector will pass on at prediction time.
   Merging could reach 5 sentences, a length the model never sees in use.
4. **What does the SHA-256 checksum protect against?** The SciFact URL says "latest",
   so the file could change upstream. If it does, the download stops instead of
   silently training on different data, which keeps results reproducible.
5. **What weakness did we find in our own NEI rule?** NEI evidence is 1–3 random
   sentences while real evidence is usually 1 sentence, so the model could learn
   that longer evidence means NEI. We can fix it by sampling NEI lengths with the same
   distribution as real evidence.

## Addendum — approval and D-015 (2026-10-27)
The team chose option (b) for P-6 and approved Phase 2.

- `vericite/data/examples.py`: new `evidence_size_weights()`; `sample_nei_sentences()`
  draws the sentence count with those odds; `label_examples()` takes the weights.
  `prepare.py` computes the weights from our train split only and adds
  `nei_size_weights_from_train` and `evidence_sizes_by_label` to `stats.json`.
- `tests/test_examples.py`: existing tests updated, 4 new tests. **44 passed.**
- Regenerated with `python -B` (TEST_LOG run 26). Example counts are unchanged; only
  which/how many NEI sentences changed:

| Evidence length (1 / 2 / 3 / 4 sentences) | Train | Validation |
|---|---|---|
| SUPPORTS | 448 / 29 / 3 / 1 | 129 / 5 / 1 / 0 |
| CONTRADICTS | 269 / 16 / 1 / 0 | 51 / 3 / 1 / 0 |
| NEI before D-015 | 92 / 95 / 95 / 0 | — |
| NEI after D-015 | 266 / 14 / 2 / 0 | 67 / 6 / 0 / 0 |

`train_rationale.jsonl`, `validation_rationale.jsonl` and `split.json` are byte-identical
to run 25; the two label files have new checksums (TEST_LOG run 26).

The "one example" NEI explanation above (claim 0 with sentences [0, 1, 3]) describes
the pre-D-015 file; that claim's sampled sentences may now differ.

## Suggested commit message (not committed)
```
Add Phase 2 data loading, grouped split and example builders

Checksum-pinned SciFact/HealthVer download, validated loaders, a grouped
train/validation split with leakage checks, rationale and label example
builders (NEI evidence never empty), 30 new tests, data docs and manifest
(D-011..D-014).
```
