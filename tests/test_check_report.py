"""Report check (Phase 11): lookup results -> Phase 6 pipeline -> ReportCheck.

Unit tests use a FAKE pipeline with fixed answers (no model weights, no network) on the synthetic
fixtures in tests/fixtures/check/. The integration smoke test at the bottom runs the real Phase 6
checkpoints when they are installed; it checks plumbing, not accuracy (it is not a benchmark).
"""

import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vericite.config import load_settings
from vericite.labels import CONTRADICTS, LABELS, NOT_ENOUGH_INFO, SUPPORTS
from vericite.lookup.resolve import ABSTRACT_UNAVAILABLE, CITATION_NOT_FOUND, Resolver, load_offline_abstracts
from vericite.pipeline import EVIDENCE_SELECTED, NO_EVIDENCE_SELECTED, Evidence, VerificationResult
from vericite.report.check import (MODELS_NOT_INSTALLED, SCORE_NOTE, VERIFICATION_ERROR, VERIFIED, ModelStatus,
                                   check_mapping, load_models, model_input, unavailable_models)
from vericite.report.extract import extract_upload
from vericite.report.mapping import map_citations
from vericite.report.schema import NEEDS_REVIEW, UNCITED
from tests.test_lookup import client_with, ok, paper, status

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "check"
REPORT = FIXTURES / "synthetic_report.md"
ABSTRACTS = FIXTURES / "synthetic_abstracts.json"
MODELS_OK = ModelStatus(True, {"selector_checkpoint": "fake", "label_checkpoint": "fake"})
FIXED_TIME = lambda: datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)

LOWERED = "Drug X lowered systolic blood pressure in adults."
RAISED = "Drug X raised systolic blood pressure in adults."
TESTED = "Drug X was tested in randomised trials of adults."
SLEEP = "Drug X improves sleep quality."


class FakePipeline:
    """Stands in for VeriCitePipeline: fixed answers per claim, records every call."""

    ANSWERS = {LOWERED: (SUPPORTS, [2]), RAISED: (CONTRADICTS, [2]), TESTED: (NOT_ENOUGH_INFO, [1])}

    def __init__(self, fail_on: str | None = None):
        self.calls = []
        self.fail_on = fail_on

    def verify(self, claim, sentences):
        self.calls.append((claim, tuple(sentences)))
        if claim == self.fail_on:
            raise RuntimeError("synthetic failure")
        if claim not in self.ANSWERS:
            return VerificationResult(label=NOT_ENOUGH_INFO, reason=NO_EVIDENCE_SELECTED)
        label, ids = self.ANSWERS[claim]
        evidence = tuple(Evidence(i, sentences[i], 0.9) for i in ids)
        probabilities = {SUPPORTS: 0.1, NOT_ENOUGH_INFO: 0.1, CONTRADICTS: 0.1, label: 0.8}
        return VerificationResult(label=label, reason=EVIDENCE_SELECTED, evidence=evidence, probabilities=probabilities)


def fixture_mapping(path=REPORT, text=None):
    data = text.encode("utf-8") if text is not None else path.read_bytes()
    return map_citations(extract_upload(path.name, data))


def offline_resolver():
    return Resolver(None, None, load_offline_abstracts(ABSTRACTS), offline=True)


def run_fixture(pipeline=None, models=MODELS_OK, text=None, resolver=None):
    pipeline = pipeline if pipeline is not None else FakePipeline()
    check = check_mapping(fixture_mapping(text=text), resolver or offline_resolver(), pipeline, models, clock=FIXED_TIME)
    return check, pipeline


def table(check):
    return [(r.row_id, r.status, r.review_reason, r.verdict, r.verdict_reason) for r in check.rows]


def abstract_of(doi):
    from vericite.text import split_sentences
    return tuple(split_sentences(json.loads(ABSTRACTS.read_text(encoding="utf-8"))[doi]["abstract"]))


# --- the synthetic end-to-end path ---------------------------------------------------------

def test_fixture_processing_path_is_exact():
    check, pipeline = run_fixture()
    assert table(check) == [
        ("b1-s0-r1", VERIFIED, None, SUPPORTS, EVIDENCE_SELECTED),
        ("b1-s1-r2", VERIFIED, None, CONTRADICTS, EVIDENCE_SELECTED),
        ("b1-s2-r1", VERIFIED, None, NOT_ENOUGH_INFO, EVIDENCE_SELECTED),
        ("b1-s2-r2", VERIFIED, None, NOT_ENOUGH_INFO, EVIDENCE_SELECTED),
        ("b1-s3-r3", VERIFIED, None, NOT_ENOUGH_INFO, NO_EVIDENCE_SELECTED),
        ("b1-s4-r4", ABSTRACT_UNAVAILABLE, "no_abstract_published", None, None),
        ("b1-s5-r5", NEEDS_REVIEW, "no_identifier", None, None),
        ("b1-s6", UNCITED, None, None, None),
        ("b1-s7-r1", VERIFIED, None, SUPPORTS, EVIDENCE_SELECTED),
    ]
    assert check.counts() == {"status": {VERIFIED: 6, ABSTRACT_UNAVAILABLE: 1, NEEDS_REVIEW: 1, UNCITED: 1},
                              "verdict": {SUPPORTS: 2, CONTRADICTS: 1, NOT_ENOUGH_INFO: 3}}
    # 6 verified rows, 5 distinct (claim, abstract) inputs: the repeated sentence shares one call
    assert len(pipeline.calls) == check.model_calls == 5


def test_model_receives_the_claim_and_exactly_its_own_abstract():
    _, pipeline = run_fixture()
    assert pipeline.calls[0] == (LOWERED, abstract_of("10.1234/fake.1101"))
    assert pipeline.calls[1] == (RAISED, abstract_of("10.1234/fake.1102"))


def test_multiple_citations_give_separate_runs_never_combined_abstracts():
    _, pipeline = run_fixture()
    tested = [sentences for claim, sentences in pipeline.calls if claim == TESTED]
    assert tested == [abstract_of("10.1234/fake.1101"), abstract_of("10.1234/fake.1102")]
    for _, sentences in pipeline.calls:  # every input is one whole abstract, never a mixture
        assert sentences in {abstract_of(d) for d in ("10.1234/fake.1101", "10.1234/fake.1102", "10.1234/fake.1103")}


def test_one_paper_cited_by_several_claims_verifies_each_claim():
    _, pipeline = run_fixture()
    claims_for_paper_1 = {claim for claim, sentences in pipeline.calls if sentences == abstract_of("10.1234/fake.1101")}
    assert claims_for_paper_1 == {LOWERED, TESTED}


def test_duplicate_pair_is_verified_once_and_shared():
    check, pipeline = run_fixture()
    assert pipeline.calls.count((LOWERED, abstract_of("10.1234/fake.1101"))) == 1
    first, repeat = (next(r for r in check.rows if r.row_id == i) for i in ("b1-s0-r1", "b1-s7-r1"))
    assert (first.verdict, first.evidence, first.scores) == (repeat.verdict, repeat.evidence, repeat.scores)
    assert first.location != repeat.location  # still two traceable rows


def test_verdict_evidence_and_scores_are_copied_unchanged():
    check, _ = run_fixture()
    row = check.rows[0]
    assert row.evidence == ({"sentence_id": 2, "text": abstract_of("10.1234/fake.1101")[2], "selector_score": 0.9},)
    assert row.scores == {SUPPORTS: 0.8, NOT_ENOUGH_INFO: 0.1, CONTRADICTS: 0.1}
    no_evidence = next(r for r in check.rows if r.row_id == "b1-s3-r3")
    assert (no_evidence.verdict, no_evidence.evidence, no_evidence.scores) == (NOT_ENOUGH_INFO, (), None)


def test_rows_are_traceable_to_sentence_citation_and_paper():
    check, _ = run_fixture()
    for row in (r for r in check.rows if r.status == VERIFIED):
        assert row.claim_sentence and row.citation_marker and row.bibliography_text and row.location
        assert row.paper["doi"] and row.abstract_provenance["source"] == "user_file"
        assert row.abstract_provenance["sentence_count"] == len(abstract_of(row.paper["doi"].lower()))


def test_scores_are_described_as_raw_and_uncalibrated():
    check, _ = run_fixture()
    output = check.to_dict()
    assert output["score_note"] == SCORE_NOTE and "NOT calibrated" in SCORE_NOTE
    assert "confidence" not in json.dumps(output).lower()


def test_report_level_fields_and_json_round_trip():
    check, _ = run_fixture()
    output = json.loads(json.dumps(check.to_dict(), ensure_ascii=False))
    assert output["report_filename"] == "synthetic_report.md" and output["file_type"] == "md"
    assert output["checked_at"] == "2026-10-27T12:00:00+00:00" and output["vericite_version"]
    assert str(FIXTURES) not in json.dumps(output)  # file name only, never the path


# --- branches where the model must NOT run ---------------------------------------------------

def test_non_resolved_rows_never_reach_the_model():
    check, pipeline = run_fixture()
    sent = {claim for claim, _ in pipeline.calls}
    for row in check.rows:
        if row.status != VERIFIED:
            assert row.verdict is None and row.evidence == () and row.scores is None
            assert row.claim_text_for_model not in sent


def test_unresolved_citation_is_not_verified():
    routes = {"/paper/DOI:": status(404)}
    client, _, _ = client_with(routes)
    text = (f"# Report\n\n{LOWERED[:-1]} [1]. {RAISED[:-1]} [1].\n\n## References\n\n"
            "1. Doe, J. (2020). Unknown. https://doi.org/10.1234/fake.9999\n")
    check, pipeline = run_fixture(text=text, resolver=Resolver(client, None))
    assert pipeline.calls == []
    assert {(r.status, r.review_reason) for r in check.rows if r.reference_number} == {(CITATION_NOT_FOUND, "doi_not_found")}


def test_unavailable_abstract_and_network_failure_are_not_verified():
    client, _, _ = client_with({"/paper/DOI:": status(429)})
    check, pipeline = run_fixture(resolver=Resolver(client, None))
    assert pipeline.calls == []
    reasons = {r.review_reason for r in check.rows if r.status == ABSTRACT_UNAVAILABLE}
    assert reasons == {"rate_limited"}


def test_invalid_input_is_not_sent():
    row = fixture_mapping().rows[0]
    assert model_input(replace(row, claim_text_for_model="   "), {1: ("A sentence.",)}) is None
    assert model_input(row, {1: ()}) is None
    assert model_input(row, {1: ("A sentence.", " ")}) is None
    assert model_input(row, {1: ("A sentence.",)}) == (LOWERED, ("A sentence.",))


def test_unexpected_error_on_one_pair_does_not_stop_the_report():
    check, _ = run_fixture(pipeline=FakePipeline(fail_on=RAISED))
    by_id = {r.row_id: r for r in check.rows}
    assert (by_id["b1-s1-r2"].status, by_id["b1-s1-r2"].review_reason) == (VERIFICATION_ERROR, "unexpected_error (RuntimeError)")
    assert by_id["b1-s1-r2"].verdict is None
    assert by_id["b1-s0-r1"].status == VERIFIED and by_id["b1-s2-r2"].status == VERIFIED


def test_model_loading_failure_gives_errors_not_fake_verdicts(tmp_path):
    pipeline, models = load_models(tmp_path, "cpu")  # no checkpoints in an empty folder
    assert pipeline is None and models.available is False
    assert models.detail["error"] == MODELS_NOT_INSTALLED and "rationale selector" in models.detail["cause"]
    check, _ = run_fixture(pipeline=None, models=models)
    statuses = {(r.status, r.review_reason) for r in check.rows if r.reference_number}
    assert statuses == {(VERIFICATION_ERROR, "model_unavailable"), (ABSTRACT_UNAVAILABLE, "no_abstract_published"),
                        (NEEDS_REVIEW, "no_identifier")}
    assert all(r.verdict is None for r in check.rows) and check.model_calls == 0


def test_unavailable_status_overrides_a_pipeline_object():
    check, pipeline = run_fixture(models=unavailable_models("test"))
    assert pipeline.calls == [] and VERIFIED not in check.counts()["status"]


# --- command line ------------------------------------------------------------------------

def test_cli_without_models_reports_not_installed(tmp_path):
    env = {**os.environ, "VERICITE_CHECKPOINT_DIR": str(tmp_path / "none"), "VERICITE_DATA_DIR": str(tmp_path)}
    result = subprocess.run([sys.executable, "-m", "vericite", "check-report", str(REPORT), "--offline",
                             "--abstracts", str(ABSTRACTS), "--device", "cpu"],
                            cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", env=env)
    assert result.returncode == 3
    assert MODELS_NOT_INSTALLED in result.stderr
    output = json.loads(result.stdout)
    assert output["models"]["available"] is False
    assert output["counts"]["verdict"] == {}
    assert output["counts"]["status"][VERIFICATION_ERROR] == 6


# --- integration smoke test with the real Phase 6 checkpoints (not a benchmark) ----------

def real_checkpoints_present() -> bool:
    finetuned = load_settings().checkpoint_dir / "finetuned"
    return all((finetuned / name / "model.safetensors").is_file()
               for name in ("phase4_rationale_selector_seed42", "phase5_label_predictor_seed42"))


PHASE6_FINGERPRINTS = {"selector_sha256": "c6472ba0bd701a91d1fdc2d87de9854127b9f2eebb4d4714c1bd2ea4d6b0cbb3",
                       "label_sha256": "174a806c51ef5dc907744ebf84e845fa04ace6e2a53f766bae243b051f7c176f"}


@pytest.mark.skipif(not real_checkpoints_present(), reason="BLOCKED: Phase 6 checkpoints not installed")
def test_integration_real_models_on_synthetic_fixture():
    """INTEGRATION SMOKE TEST: real weights, synthetic report. Checks wiring only — verdicts
    on synthetic text are not evidence of accuracy, so no label is asserted."""
    pipeline, models = load_models(load_settings().checkpoint_dir, "cpu")
    assert models.available, models.detail
    assert {k: models.detail[k] for k in PHASE6_FINGERPRINTS} == PHASE6_FINGERPRINTS
    assert models.detail["threshold"] == 0.15
    check, _ = run_fixture(pipeline=pipeline, models=models)
    assert check.model_calls == 5
    for row in check.rows:
        if row.status == VERIFIED:
            assert row.verdict in LABELS
            abstract = abstract_of(row.paper["doi"].lower())
            assert len(row.evidence) <= 3
            assert all(abstract[e["sentence_id"]] == e["text"] for e in row.evidence)
            if row.evidence:
                assert abs(sum(row.scores.values()) - 1.0) < 1e-4
            else:
                assert (row.verdict, row.verdict_reason, row.scores) == (NOT_ENOUGH_INFO, NO_EVIDENCE_SELECTED, None)
        else:
            assert row.verdict is None


def test_git_commit_marks_uncommitted_changes(monkeypatch):
    from vericite.report import check
    answers = {("rev-parse", "--short", "HEAD"): "abc1234", ("status", "--porcelain"): ""}
    monkeypatch.setattr(check, "run_git", lambda *args: answers[args])
    assert check.git_commit() == "abc1234"
    answers[("status", "--porcelain")] = " M vericite/pipeline.py"
    assert check.git_commit() == "abc1234-dirty"
    answers[("status", "--porcelain")] = "?? vericite/new_module.py"  # a new, uncommitted file (review R5)
    assert check.git_commit() == "abc1234-dirty"
    monkeypatch.setattr(check, "run_git", lambda *args: None)
    assert check.git_commit() is None


# --- calibration (D-069) -------------------------------------------------------------------

CALIBRATION = {"temperature": 2.5, "label_sha256": "sha-of-the-label-model", "use_in_app": True,
               "fitted_on": "synthetic", "ece": {"scifact_validation_out_of_fold": {"raw": 0.2, "calibrated": 0.1},
                                                  "healthver_dev": {"raw": 0.3, "calibrated": 0.2}}}


def test_calibration_adds_scores_without_changing_verdicts(monkeypatch):
    from vericite.report import check as check_module
    monkeypatch.setattr(check_module, "load_calibration",
                        lambda sha: CALIBRATION if sha == CALIBRATION["label_sha256"] else None)
    models = ModelStatus(True, {"label_sha256": "sha-of-the-label-model"})
    calibrated, _ = run_fixture(models=models)
    plain, _ = run_fixture()
    assert calibrated.calibration == CALIBRATION and plain.calibration is None
    for with_cal, without in zip(calibrated.rows, plain.rows):
        assert (with_cal.verdict, with_cal.scores, with_cal.evidence) == (without.verdict, without.scores, without.evidence)
        if with_cal.scores:
            assert max(with_cal.calibrated_scores, key=with_cal.calibrated_scores.get) == with_cal.verdict
            assert with_cal.calibrated_scores[with_cal.verdict] < with_cal.scores[with_cal.verdict]  # T > 1 softens
        else:
            assert with_cal.calibrated_scores is None
    other_model, _ = run_fixture(models=ModelStatus(True, {"label_sha256": "another model"}))
    assert other_model.calibration is None and all(r.calibrated_scores is None for r in other_model.rows)
