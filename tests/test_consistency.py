"""Statistical consistency warning (D-072): wording rules only; never changes a verdict."""

import pytest

from vericite.app import logic
from vericite.app.html_export import export_html
from vericite.consistency import consistency_warning
from vericite.pipeline import EVIDENCE_SELECTED, Evidence, VerificationResult
from tests.test_app import offline_resolver
from tests.test_check_report import MODELS_OK

VITAMIN_CLAIM = ("A meta-analysis of 17 studies involving 38,598 older adults found no statistically significant "
                 "reduction in falls with vitamin D supplementation (OR: 1.01; 95% CI: 0.92–1.11).")
VITAMIN_EVIDENCE = ("The pooled analysis of 38,598 older adults showed that vitamin D supplementation decreased the odds "
                    "of having at least one fall by 1% (odds ratio [OR]=1.01; 95% confidence interval [CI], 0.92-1.11; "
                    "p=0.86); however, the difference was not statistically significant.")


def test_reported_vitamin_d_case_is_flagged():
    assert consistency_warning(VITAMIN_CLAIM, "CONTRADICTS", [VITAMIN_EVIDENCE]) == "nonsignificant_vs_contradicts"


@pytest.mark.parametrize("claim, verdict, evidence", [
    (VITAMIN_CLAIM, "SUPPORTS", [VITAMIN_EVIDENCE]),  # only CONTRADICTS can be a misread of this kind
    (VITAMIN_CLAIM, "NEI", [VITAMIN_EVIDENCE]),
    (VITAMIN_CLAIM, "CONTRADICTS", []),
    ("Vitamin D reduced falls by 20%.", "CONTRADICTS", [VITAMIN_EVIDENCE]),  # claim asserts an effect
    (VITAMIN_CLAIM, "CONTRADICTS", ["Vitamin D reduced falls by 20% (p<0.001)."]),  # evidence is significant
    ("Drug X does not lower blood pressure.", "CONTRADICTS", ["Drug X lowered blood pressure by 12 mmHg (p=0.01)."]),
])
def test_not_flagged(claim, verdict, evidence):
    assert consistency_warning(claim, verdict, evidence) is None


@pytest.mark.parametrize("evidence", [
    "There was no significant difference between groups.", "The difference did not differ significantly.",
    "Mortality was similar (p = 0.42).", "The effect was non-significant.", "No statistically significant effect was seen.",
])
def test_non_significance_wording(evidence):
    if "similar" in evidence:
        assert consistency_warning("Drug X has no effect on mortality.", "CONTRADICTS", [evidence]) == "nonsignificant_vs_contradicts"
    else:
        assert consistency_warning("Drug X had no effect.", "CONTRADICTS", [evidence]) == "nonsignificant_vs_contradicts"


class MisreadingPipeline:
    """Fake pipeline that makes the vitamin D mistake: CONTRADICTS on the non-significant sentence."""

    def verify(self, claim, sentences):
        index = next(i for i, s in enumerate(sentences) if "not statistically significant" in s)
        return VerificationResult(label="CONTRADICTS", reason=EVIDENCE_SELECTED,
                                  evidence=(Evidence(index, sentences[index], 0.9),),
                                  probabilities={"SUPPORTS": 0.05, "NEI": 0.01, "CONTRADICTS": 0.94})


REPORT = (f"{VITAMIN_CLAIM[:-1]} [1].\n\n## References\n\n"
          "1. Doe, J. (2020). \"A synthetic randomised trial of Drug X in adults\". https://doi.org/10.1234/fake.1101\n")
ABSTRACTS = {"10.1234/fake.1101": {"title": "A synthetic randomised trial of Drug X in adults",
                                   "abstract": f"SYNTHETIC ABSTRACT. {VITAMIN_EVIDENCE} Other results were similar."}}


def flagged_check():
    from vericite.lookup.resolve import Resolver
    document, mapping, _ = logic.read_upload("r.md", REPORT.encode("utf-8"))
    looked_up = logic.run_lookup(mapping, Resolver(None, None, ABSTRACTS, offline=True))
    return document, logic.run_verification(looked_up, MisreadingPipeline(), MODELS_OK)


def test_warning_is_attached_but_verdict_kept():
    _, check = flagged_check()
    row = check.rows[0]
    assert (row.verdict, row.consistency_warning) == ("CONTRADICTS", "nonsignificant_vs_contradicts")
    assert row.scores["CONTRADICTS"] == 0.94  # nothing about the model output changes


def test_warning_and_error_rate_appear_in_every_export():
    document, check = flagged_check()
    markdown = logic.export_markdown(check)
    assert "⚠ **Likely misread" in markdown and "CONTRADICTS verdicts were wrong 36% of the time (51 of 143)" in markdown
    page = export_html(check, document)
    assert 'class="warn"' in page and "Likely misread" in page and "⚠ likely misread" in page
    import csv
    import io
    row = next(csv.DictReader(io.StringIO(logic.export_csv(check).decode("utf-8-sig"))))
    assert row["warning"].startswith("Likely misread")
    assert logic.results_table(check)[0]["check"] == "⚠ likely misread"


def test_unflagged_verdicts_carry_no_warning():
    from tests.test_app import fixture_check
    check = fixture_check()
    assert all(r.consistency_warning is None for r in check.rows)
    assert "Likely misread" not in logic.export_markdown(check)
    supports = next(r for r in check.rows if r.verdict == "SUPPORTS")
    assert "SUPPORTS verdicts were wrong 25% of the time (68 of 275)" in logic.verdict_reliability_note(supports)
