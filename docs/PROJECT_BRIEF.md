# VeriCite — Project Brief

*Status: scope approved 2026-10-27 with changes D-003…D-008 (see docs/DECISIONS.md).*

## Product (D-040, frozen in Phase 7)
VeriCite is a **standalone local application**: a user writes a report in ChatGPT or another
tool, saves it (TXT, Markdown or DOCX; PDF if P-13), uploads it into VeriCite, and gets, for
every cited sentence, whether the cited paper's abstract supports it, contradicts it, or does
not say enough — or why it could not be checked. Full specification: `docs/PRODUCT_SPEC.md`.
History: the original plan integrated VeriCite into an existing research assistant; that was
dropped in D-004 and the standalone product made explicit in D-040.

## In one paragraph
Research assistants write answers with citations, but a citation can point at a paper
that does not actually say what the sentence claims. VeriCite takes one answer sentence
and the abstract of the paper it cites, picks out the abstract sentences that matter,
and says whether the abstract **SUPPORTS** the sentence, **CONTRADICTS** it, or does not
give **NOT ENOUGH INFO** (NEI). It shows the chosen evidence sentences so a human can
check the decision.

## Users
- A student or researcher who has a sentence and the abstract it cites, and wants to
  know whether to trust the citation or check it by hand.
- Someone holding an AI-generated report (e.g. from ChatGPT) who wants to know which of
  its citations hold up, which don't, and which can't be found.
- The project team and examiners, who need reproducible evaluation numbers.

## Approved scope
1. Data preparation: SciFact (training + main evaluation), HealthVer (cross-domain test).
2. Rationale selector: fine-tuned DeBERTa-v3-base, (claim, sentence) -> evidence prob.;
   top ≤3 sentences above a validation-tuned threshold.
3. Label predictor: fine-tuned DeBERTa-v3-base, (claim, evidence) -> 3 labels.
   Both start from `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`, which is also used
   unchanged as the NLI-transfer baseline (D-021).
4. Open-retrieval setting: BM25 over the SciFact corpus to find candidate abstracts.
5. Evaluation: official SciFact **dev** split as the held-out set (once, at the end),
   HealthVer cross-domain, simple baselines for comparison, and a team-labelled set of
   real ChatGPT reports (D-028).
6. Application (Phases 8–13, D-040, D-047; originally the Phase 6/7 demo of D-017):
   - `predict`: check one (claim, abstract) pair;
   - `verify-report`: check every cited sentence of a generated report (e.g. from
     ChatGPT) against the abstracts of its cited papers, fetched by DOI. Reports
     citations that cannot be found or have no abstract separately from NEI.
     Uncited sentences are listed, not judged.
   - Stretch goal (D-018): `verify-report --search` looks up papers for uncited
     sentences via Semantic Scholar (opt-in, sends sentence text) and reports
     search-based findings separately.
   Delivered as a standalone local app (UI library: P-14, Streamlit recommended) on top of a
   `check_report` engine and a `check-report` command.

Compute: **laptop only** (Option A, D-003), with a measured go/no-go gate at the start of Phase 4 (moved by D-009, D-019).

## Explicit exclusions
- Full-text, table or figure checking (abstracts only).
- Building or integrating with a research assistant or any other project (D-004, D-040).
- Our own network API, accounts, cloud hosting, OCR, author–year citation matching (D-040–D-042).
- Cloud GPU training (D-003).
- A second frontend, extra dashboards, microservices, queues, vector DBs, agent frameworks.
- Claims of calibrated confidence or of general-domain accuracy.

## Limitations to state everywhere results appear
- Checks abstracts only; a paper may support a claim in its full text but not abstract.
- Training data is biomedical; behaviour on other domains (e.g. computer science
  topics) is untested until measured.
- Model confidence is not calibrated probability.
- Predictions can be wrong; VeriCite is a reading aid, not a judge.
- The starting checkpoint was trained partly on ANLI, licensed for non-commercial use
  only (CC BY-NC 4.0); VeriCite as built is for academic use.
- Report verification: long sentences that make several claims are judged as a whole;
  a citation that cannot be found is reported, not judged; there is no measured
  accuracy for generated reports (no labelled data for them).

## Open questions for the team
See "Blockers" in `docs/PROJECT_STATE.md` and "Pending decisions" in
`docs/DECISIONS.md`.
