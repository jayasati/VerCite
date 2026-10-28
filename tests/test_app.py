"""Local app (Phase 12): the plain functions in vericite/app/logic.py, and the Streamlit page
driven by Streamlit's AppTest (in-process, no browser). Fake pipeline and fake HTTP layer only:
no model weights, no network. Fixtures are synthetic (tests/fixtures/check/).
"""

import csv
import io
import json
import re
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from vericite.app import logic
from vericite.lookup.resolve import Resolver, select_candidate
from vericite.report.check import ModelStatus, unavailable_models
from tests.test_check_report import ABSTRACTS, MODELS_OK, REPORT, FakePipeline
from tests.test_lookup import FAKE_KEY, client_with, ok, paper

REPO_ROOT = Path(__file__).resolve().parent.parent
APP = str(REPO_ROOT / "vericite" / "app" / "streamlit_app.py")

AMBIGUOUS_REPORT = """# Synthetic

Aerobic exercise improves memory [1]. It also improves mood [1]. Coffee is fine [2].

## References

1. Lee, K. (2019). "Aerobic exercise and memory in adults". Brain Journal.
2. Ng T. Coffee notes.
"""
TWO_CANDIDATES = {"/paper/search": ok({"total": 2, "offset": 0, "data": [
    paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("K. Lee",),
          abstract="SYNTHETIC. Aerobic exercise improved memory in adults. Mood was not measured."),
    paper("B", "Aerobic exercise and memory in older adults", year=2019, authors=("K. Lee",), abstract=None)]})}


def offline_resolver(*_args, **_kwargs):
    return Resolver(None, None, json.loads(ABSTRACTS.read_text(encoding="utf-8")), offline=True)


def ambiguous_resolver(*_args, **_kwargs):
    return Resolver(client_with(TWO_CANDIDATES, api_key=FAKE_KEY)[0], None)


def fixture_check(pipeline=None, models=MODELS_OK):
    _, mapping, _ = logic.read_upload(REPORT.name, REPORT.read_bytes())
    looked_up = logic.run_lookup(mapping, offline_resolver())
    return logic.run_verification(looked_up, pipeline or FakePipeline(), models)


def ambiguous_lookup():
    _, mapping, _ = logic.read_upload("amb.md", AMBIGUOUS_REPORT.encode("utf-8"))
    return logic.run_lookup(mapping, ambiguous_resolver())


# --- upload and preview ------------------------------------------------------------------------

def test_upload_supported_report():
    document, mapping, error = logic.read_upload(REPORT.name, REPORT.read_bytes())
    assert error is None and document.file_type == "md"
    assert [r["ref"] for r in logic.references_table(mapping)] == [1, 2, 3, 4, 5]
    assert logic.citations_table(mapping)[0]["result"] == "NOT_CHECKED"
    assert logic.text_preview(document)[0]["kind"] == "heading"


@pytest.mark.parametrize("name, data, code", [
    ("report.pdf", b"%PDF-1.4 ...", "pdf_not_supported"),
    ("report.exe", b"MZ", "unsupported_format"),
    ("empty.txt", b"", "empty_file"),
    ("blank.md", b"   \n\n  ", "no_text"),
    ("broken.docx", b"not a zip", "corrupt_docx"),
])
def test_invalid_and_empty_files_give_a_readable_error(name, data, code):
    document, mapping, error = logic.read_upload(name, data)
    assert document is None and mapping is None and error.endswith(f"({code})")


def test_bad_abstracts_file_is_reported(tmp_path):
    with pytest.raises(ValueError, match="not valid JSON"):
        logic.make_resolver(tmp_path, True, b"{not json")
    with pytest.raises(ValueError, match="JSON object"):
        logic.make_resolver(tmp_path, True, b"[1, 2]")


# --- candidate review (P-17) ----------------------------------------------------------------------

def test_review_items_list_candidates():
    items = logic.review_items(ambiguous_lookup())
    assert [(i["reference_number"], i["reason"]) for i in items] == [(1, "ambiguous_match")]
    assert items[0]["candidates"][0].startswith("Aerobic exercise and memory in adults · 2019")


def test_choosing_a_candidate_resolves_only_that_reference():
    looked_up = ambiguous_lookup()
    chosen = logic.apply_choices(looked_up, {1: 0})
    rows = {r.row_id: r for r in chosen.rows}
    assert [rows[i].status for i in ("b1-s0-r1", "b1-s1-r1")] == [None, None]
    assert rows["b1-s0-r1"].abstract_provenance["selected_by"] == "user"
    assert rows["b1-s2-r2"].status == "NEEDS_REVIEW" and rows["b1-s2-r2"].review_reason == "no_identifier"
    assert logic.apply_choices(looked_up, {1: None}) == looked_up  # keep in review = unchanged


def test_choice_never_changes_a_phase9_review_row_of_the_same_reference():
    text = AMBIGUOUS_REPORT.replace("It also improves mood [1].", "It also improves mood. [1] Sleep matters too.")
    _, mapping, _ = logic.read_upload("amb.md", text.encode("utf-8"))
    looked_up = logic.run_lookup(mapping, ambiguous_resolver())
    phase9 = [r for r in looked_up.rows if r.review_reason == "ambiguous_sentence_attribution"]
    assert phase9 and phase9[0].reference_number == 1
    chosen = logic.apply_choices(looked_up, {1: 0})
    assert [r for r in chosen.rows if r.row_id == phase9[0].row_id] == phase9


def test_chosen_candidate_without_abstract_is_abstract_unavailable():
    chosen = logic.apply_choices(ambiguous_lookup(), {1: 1})
    row = next(r for r in chosen.rows if r.reference_number == 1)
    assert (row.status, row.review_reason) == ("ABSTRACT_UNAVAILABLE", "no_abstract_published")


def test_choice_is_refused_where_there_are_no_candidates():
    looked_up = ambiguous_lookup()
    with pytest.raises(ValueError):
        select_candidate(looked_up, 2, 0)  # no_identifier: nothing to choose
    with pytest.raises(ValueError):
        select_candidate(looked_up, 1, 5)


def test_chosen_candidate_is_verified_and_marked():
    check = logic.run_verification(logic.apply_choices(ambiguous_lookup(), {1: 0}), FakePipeline(), MODELS_OK)
    row = next(r for r in check.rows if r.row_id == "b1-s0-r1")
    assert row.status == "VERIFIED"
    assert logic.results_table(check)[0]["paper chosen by"] == "you (candidate choice)"


# --- results ---------------------------------------------------------------------------------------

def test_every_result_category_is_distinct():
    check = fixture_check()
    labels = [logic.result_label(r) for r in check.rows]
    assert labels == ["SUPPORTS", "CONTRADICTS", "NEI", "NEI", "NEI", "ABSTRACT_UNAVAILABLE", "NEEDS_REVIEW",
                      "UNCITED", "SUPPORTS"]
    _, mapping, _ = logic.read_upload("ay.md", b"Drug X works (Smith et al., 2020).\n\n## References\n\nSmith J. 2020. Title.\n")
    assert "UNSUPPORTED_CITATION_STYLE" in {logic.result_label(r) for r in mapping.rows}
    error_check = fixture_check(models=unavailable_models("test"))
    assert "VERIFICATION_ERROR" in {logic.result_label(r) for r in error_check.rows}
    assert set(logic.RESULTS) >= set(labels) | {"CITATION_NOT_FOUND", "UNSUPPORTED_CITATION_STYLE", "VERIFICATION_ERROR"}


def test_summary_counts_without_accuracy():
    counts = logic.summary(fixture_check())
    assert counts == {"rows": 9, "claim_reference_pairs": 8, "pairs_verified_by_model": 6,
                      "cited_sentences_without_reference": 0, "uncited_sentences": 1,
                      "by_result": {"SUPPORTS": 2, "CONTRADICTS": 1, "NEI": 3, "ABSTRACT_UNAVAILABLE": 1,
                                    "NEEDS_REVIEW": 1, "UNCITED": 1}}
    assert not any("accura" in key for key in counts)


def test_summary_accounts_for_every_row():  # review R1
    path = REPO_ROOT / "tests" / "fixtures" / "citations" / "multiple_and_ranges.md"
    _, mapping, _ = logic.read_upload(path.name, path.read_bytes())
    check = logic.run_verification(logic.run_lookup(mapping, Resolver(None, None, offline=True)), None,
                                   unavailable_models("test"))
    counts = logic.summary(check)
    assert counts["cited_sentences_without_reference"] == 2  # the two ambiguous_marker rows
    assert counts["claim_reference_pairs"] + counts["cited_sentences_without_reference"] + counts["uncited_sentences"] \
        == counts["rows"] == len(check.rows)
    assert "2 cited sentences that could not be tied to one reference" in logic.summary_line(counts)


def test_filter_and_row_details_with_evidence():
    check = fixture_check()
    assert [t["row"] for t in logic.results_table(check, ["CONTRADICTS"])] == ["b1-s1-r2"]
    details = logic.row_details(check, "b1-s1-r2")
    assert details["evidence"][0]["sentence_id"] == 2 and details["scores"]["CONTRADICTS"] == 0.8
    assert details["paper"]["doi"] == "10.1234/fake.1102" and details["provenance"]["source"] == "user_file"
    assert len(details["abstract_sentences"]) == 4
    review = logic.row_details(check, "b1-s5-r5")
    assert review["evidence"] == () and review["scores"] is None


# --- exports ---------------------------------------------------------------------------------------

def test_csv_export(tmp_path):
    check = fixture_check()
    data = logic.export_csv(check)
    assert data.startswith(b"\xef\xbb\xbf")  # BOM for Excel
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    assert len(rows) == 9 and tuple(rows[0]) == logic.CSV_COLUMNS
    first = rows[0]
    assert (first["result"], first["citation_marker"], first["paper_doi"], first["abstract_source"]) == \
        ("SUPPORTS", "[1]", "10.1234/fake.1101", "user_file")
    assert first["evidence_text"].startswith("Drug X lowered systolic") and first["raw_score_SUPPORTS"] == "0.8"


def test_csv_escapes_commas_quotes_newlines_and_greek():
    text = 'Drug "X", at 5 µg, lowers β-blocker use [1].\n\n## References\n\n1. Doe, J. (2020). "A trial". https://doi.org/10.1234/fake.1101\n'
    _, mapping, _ = logic.read_upload("g.md", text.encode("utf-8"))
    check = logic.run_verification(logic.run_lookup(mapping, offline_resolver()), FakePipeline(), MODELS_OK)
    rows = list(csv.DictReader(io.StringIO(logic.export_csv(check).decode("utf-8-sig"))))
    assert rows[0]["claim_sentence"] == 'Drug "X", at 5 µg, lowers β-blocker use [1].'


def test_markdown_export_is_readable_and_honest():
    text = logic.export_markdown(fixture_check())
    assert text.startswith("# VeriCite check of “synthetic\\_report.md”")
    assert "not calibrated" in text and "**not** a score for how correct the report is" in text
    # overview table, problems before agreements, uncited sentences last
    order = [text.index(h) for h in ("## At a glance", "## Check these first", "## Supported by the cited abstract",
                                     "## Sentences without a citation (not checked)", "## About this check")]
    assert order == sorted(order)
    assert "| 2 | Drug X raised systolic blood pressure in adults. | [2] | CONTRADICTS |" in text
    assert text.index("Contradicted by the cited abstract") < text.index("Abstract not available")
    # verifiable: links built from identifiers, the abstract's real source, plain-language reasons
    assert "[DOI](https://doi.org/10.1234/fake.1102)" in text
    assert "**Abstract from:** your abstracts file" in text
    assert "**Verdict: CONTRADICTS**" in text and "> (2) Systolic blood pressure fell by 8 mmHg" in text
    assert "**Why not checked:** The paper was found, but neither Semantic Scholar nor PubMed has its abstract." in text
    assert "evidence_selected" not in text and "no_identifier" not in text  # no internal codes shown
    # readable: ordinary punctuation is not escaped
    for noise in ("\\.", "\\-", "\\(", "\\:", "\\[1\\]"):
        assert noise not in text


USER_NAME = Path.home().name  # appears in every path under the home folder, in any escaping


def test_exports_hold_no_secrets_or_machine_paths(tmp_path):
    # a real load failure from a folder under the home directory (tmp_path is there on Windows and Linux CI alike
    # only sometimes, so build one explicitly) - review B1: the old test checked the raw path, which never
    # matched the escaped copy inside the error text
    _, failed = logic.load_pipeline(Path.home() / "vericite_review_b1_does_not_exist", "cpu")
    for check in (fixture_check(), fixture_check(models=failed)):
        for blob in (logic.export_csv(check).decode("utf-8-sig"), logic.export_markdown(check),
                     logic.export_json(check).decode("utf-8")):
            assert USER_NAME not in blob and "vericite_review_b1" not in blob and FAKE_KEY not in blob
            assert "papers.sqlite" not in blob


def test_load_failure_cause_names_the_model_and_error_only(tmp_path):
    _, models = logic.load_pipeline(tmp_path / "missing", "cpu")
    cause = models.detail["cause"]
    assert not models.available
    assert cause == "cannot load rationale selector: FileNotFoundError (vericite_selector.json)"
    assert USER_NAME not in cause and "\\" not in cause and "/" not in cause


def test_load_failure_cause_for_missing_gpu():
    from vericite.pipeline import PipelineLoadError
    from vericite.report.check import load_failure_cause
    try:
        try:
            raise RuntimeError("No CUDA GPUs are available")
        except RuntimeError as inner:
            raise PipelineLoadError(f"cannot load label predictor from {Path.home()}\\x: {inner}") from inner
    except PipelineLoadError as error:
        assert load_failure_cause(error) == "cannot load label predictor: RuntimeError (no usable CUDA GPU; try the cpu device)"


def test_csv_neutralises_formula_cells():  # review R3
    text = '=HYPERLINK("http://example.invalid","x") Drug X works [1].\n\n## References\n\n1. Doe, J. (2020). "A trial". https://doi.org/10.1234/fake.1101\n'
    _, mapping, _ = logic.read_upload("f.md", text.encode("utf-8"))
    check = logic.run_verification(logic.run_lookup(mapping, offline_resolver()), FakePipeline(), MODELS_OK)
    rows = list(csv.DictReader(io.StringIO(logic.export_csv(check).decode("utf-8-sig"))))
    assert rows[0]["claim_sentence"].startswith("'=HYPERLINK")
    assert rows[0]["citation_marker"] == "[1]" and rows[0]["paragraph"] == "0"  # ordinary cells untouched
    assert logic.safe_cell("-0.5") == "'-0.5" and logic.safe_cell(0.5) == 0.5


INJECTION = '![x](http://example.invalid/p.png) [click](http://example.invalid) $e=mc^2$ # Heading | cell'


LIVE_LINK = re.compile(r"(?<!\\)\]\(http://example\.invalid")  # "](" not escaped = a working link or image


def test_markdown_escaping_blocks_links_images_math_and_tables():  # review R4
    escaped = logic.md(INJECTION + " <img src=x>")
    assert not LIVE_LINK.search(escaped)
    for raw in (" $e", " | "):
        assert raw not in escaped
    assert not re.search(r"(?<!\\)<img", escaped)  # HTML tag stays text
    text = f"{INJECTION} Drug X works [1].\n\n## References\n\n1. Doe, J. (2020). \"A trial\". https://doi.org/10.1234/fake.1101\n"
    _, mapping, _ = logic.read_upload("i.md", text.encode("utf-8"))
    check = logic.run_verification(logic.run_lookup(mapping, offline_resolver()), FakePipeline(), MODELS_OK)
    assert not LIVE_LINK.search(logic.export_markdown(check))


def test_cache_path_shown_relative_and_clear(tmp_path):
    assert logic.display_cache_path(REPO_ROOT / "data", REPO_ROOT) == "data/cache/papers.sqlite"
    assert logic.display_cache_path(tmp_path, REPO_ROOT) == "<data dir>/cache/papers.sqlite"
    assert logic.clear_paper_cache(tmp_path) is False


# --- the Streamlit page (AppTest) ---------------------------------------------------------------------

@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("VERICITE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(logic, "make_resolver", offline_resolver)
    monkeypatch.setattr(logic, "load_pipeline", lambda *_: (FakePipeline(), MODELS_OK))
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    yield at
    st.cache_resource.clear()


REPORT_VIEW = "The report, with results highlighted"


def row_expanders(at):
    return [e for e in at.expander if e.label != REPORT_VIEW]


def upload(at, name, data):
    next(u for u in at.file_uploader if u.key == "report").set_value((name, data, "application/octet-stream"))
    return at.run()


def button(at, key):
    return next(b for b in at.button if b.key == key)


def test_page_starts_with_limitations_and_no_results(app):
    assert not app.exception
    assert "abstract" in app.info[0].value and "not calibrated" in app.info[0].value
    assert not app.dataframe


def test_page_full_workflow(app):
    upload(app, REPORT.name, REPORT.read_bytes())
    assert not app.exception and not app.error
    assert len(app.dataframe) == 3  # text, references, citations
    button(app, "lookup").click()
    app.run()
    assert len(app.dataframe) == 4 and "Paper lookup finished" in [s.label for s in app.status]
    button(app, "verify").click()
    app.run()
    assert not app.exception and not app.error
    metrics = {m.label: m.value for m in app.metric}
    assert metrics == {"SUPPORTS": "2", "CONTRADICTS": "1", "NEI": "3", "ABSTRACT_UNAVAILABLE": "1",
                       "NEEDS_REVIEW": "1", "UNCITED": "1"}
    assert len(row_expanders(app)) == 9 and app.expander[0].label == REPORT_VIEW
    shown = app.html[0].value
    assert 'class="hl r-bad" href="#pair-2"' in shown and 'class="hl r-ok" href="#pair-1"' in shown
    assert any(h.value == '<span id="pair-2"></span>' for h in app.html)  # jump target before row 2
    assert [b.key for b in app.download_button] == ["dl_html", "dl_csv", "dl_md", "dl_json"]


def test_page_filter_reduces_rows(app):
    upload(app, REPORT.name, REPORT.read_bytes())
    button(app, "lookup").click()
    app.run()
    button(app, "verify").click()
    app.run()
    app.multiselect(key="filter").set_value(["CONTRADICTS"]).run()
    rows = row_expanders(app)
    assert len(rows) == 1 and rows[0].label.startswith("2 · CONTRADICTS · ")


def test_page_look_up_again_clears_old_results(app):
    upload(app, REPORT.name, REPORT.read_bytes())
    button(app, "lookup").click()
    app.run()
    button(app, "verify").click()
    app.run()
    assert app.metric
    button(app, "lookup").click()
    app.run()
    assert not app.metric and not app.download_button  # stale verdicts are not shown after a new lookup


def test_page_rereads_a_different_file_with_the_same_name_and_size(app):  # review R2
    first = REPORT.read_bytes()
    second = first.replace(b"Regular exercise", b"Regular aerobics")  # same length, different text
    assert len(first) == len(second) and first != second
    upload(app, REPORT.name, first)
    upload(app, REPORT.name, second)
    texts = [row["text"] for row in app.dataframe[0].value.to_dict("records")]
    assert any("Regular aerobics" in t for t in texts) and not any("Regular exercise" in t for t in texts)


def test_page_shows_report_text_escaped(app):  # review R4
    text = f"{INJECTION} Drug X works [1].\n\n## References\n\n1. Doe, J. (2020). \"A trial\". https://doi.org/10.1234/fake.1101\n"
    upload(app, "i.md", text.encode("utf-8"))
    button(app, "lookup").click()
    app.run()
    button(app, "verify").click()
    app.run()
    shown = " ".join(m.value for m in app.markdown) + " ".join(e.label for e in app.expander)
    assert "Drug X works" in shown and not LIVE_LINK.search(shown)


def test_page_changed_choice_clears_old_results(app, monkeypatch):  # review R6
    monkeypatch.setattr(logic, "make_resolver", ambiguous_resolver)
    upload(app, "amb.md", AMBIGUOUS_REPORT.encode("utf-8"))
    button(app, "lookup").click()
    app.run()
    app.radio(key="choice_1").set_value(0).run()
    button(app, "verify").click()
    app.run()
    assert app.metric
    app.radio(key="choice_1").set_value(1).run()
    assert not app.metric and not app.download_button


def test_page_invalid_and_empty_files(app):
    upload(app, "report.pdf", b"%PDF-1.4")
    assert "pdf_not_supported" in app.error[0].value and not app.dataframe
    upload(app, "empty.txt", b"")
    assert "empty_file" in app.error[0].value


def test_page_models_unavailable_keeps_other_results(app, monkeypatch):
    monkeypatch.setattr(logic, "load_pipeline", lambda *_: (None, unavailable_models("synthetic: no checkpoints")))
    upload(app, REPORT.name, REPORT.read_bytes())
    button(app, "lookup").click()
    app.run()
    button(app, "verify").click()
    app.run()
    assert "could not be loaded" in app.error[0].value and "no checkpoints" in app.error[0].value
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["VERIFICATION_ERROR"] == "6" and metrics["ABSTRACT_UNAVAILABLE"] == "1"
    assert "SUPPORTS" not in metrics


def test_page_candidate_choice(app, monkeypatch):
    monkeypatch.setattr(logic, "make_resolver", ambiguous_resolver)
    upload(app, "amb.md", AMBIGUOUS_REPORT.encode("utf-8"))
    button(app, "lookup").click()
    app.run()
    choice = app.radio(key="choice_1")
    assert choice.value is None  # default: keep for review
    choice.set_value(0).run()
    button(app, "verify").click()
    app.run()
    rows = {e.label.split(" · ")[0]: e.label for e in row_expanders(app)}
    # the chosen paper was verified (the fake pipeline answers NEI for claims it does not know)
    assert rows["1"].startswith("1 · NEI · Aerobic exercise improves memory")
    assert rows["3"].startswith("3 · NEEDS_REVIEW · Coffee is fine")
    assert any(t["paper chosen by"] == "you (candidate choice)" for t in app.dataframe[-1].value.to_dict("records"))


def test_page_lookup_failure_message(app, monkeypatch):
    from tests.test_lookup import status
    monkeypatch.setattr(logic, "make_resolver", lambda *_: Resolver(client_with({"/paper/DOI:": status(429)})[0], None))
    upload(app, REPORT.name, REPORT.read_bytes())
    button(app, "lookup").click()
    app.run()
    assert any("Could not reach the paper service" in w.value and "rate_limited" in w.value for w in app.warning)


def test_app_command_is_local_only():
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-m", "vericite", "app", "--dry-run"], cwd=REPO_ROOT, capture_output=True,
                         text=True).stdout
    assert "--server.address 127.0.0.1" in out and "--browser.gatherUsageStats false" in out


def test_no_connection_to_other_projects():
    files = {p: p.read_text(encoding="utf-8") for p in (REPO_ROOT / "vericite").rglob("*.py")}
    sources = "\n".join(files.values())
    for other in ("autoresearch", "CiteTrace", "chatgpt", "tavily"):
        assert other.lower() not in sources.lower()
    # D-073: the only external AI is the optional OpenAI second check, and only judge.py talks to it
    talking = sorted(p.name for p, text in files.items() if "api.openai.com" in text)
    assert talking == ["judge.py"]


def test_page_never_asks_for_or_shows_an_api_key(app):
    # D-074: the key comes only from .env; there is no switch, no key field and no key in the page
    assert not [c for c in app.checkbox if c.key == "ai_judge"] and not app.text_input
    shown = " ".join(m.value for m in app.markdown) + " ".join(c.value for c in app.caption)
    assert "sk-" not in shown


# --- integration: the real page with the real Phase 6 checkpoints (not a benchmark) ------------------

from tests.test_check_report import real_checkpoints_present  # noqa: E402


@pytest.mark.skipif(not real_checkpoints_present(), reason="BLOCKED: Phase 6 checkpoints not installed")
def test_integration_page_with_real_models(monkeypatch, tmp_path):
    """INTEGRATION SMOKE TEST: the unpatched page, offline, synthetic abstracts uploaded in the sidebar,
    real checkpoints on CPU. Checks the wiring only; verdicts on synthetic text are not accuracy."""
    monkeypatch.setenv("VERICITE_DATA_DIR", str(tmp_path))
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.checkbox(key="offline").check()
    next(u for u in at.file_uploader if u.key == "abstracts").set_value(("a.json", ABSTRACTS.read_bytes(), "application/json"))
    at.radio(key="device").set_value("cpu")
    upload(at, REPORT.name, REPORT.read_bytes())
    button(at, "lookup").click()
    at.run()
    button(at, "verify").click()
    at.run()
    assert not at.exception and not at.error
    metrics = {m.label: int(m.value) for m in at.metric}
    assert sum(metrics.get(v, 0) for v in ("SUPPORTS", "CONTRADICTS", "NEI")) == 6
    assert metrics["ABSTRACT_UNAVAILABLE"] == 1 and metrics["NEEDS_REVIEW"] == 1 and metrics["UNCITED"] == 1
    assert len(at.download_button) == 4
    st.cache_resource.clear()


# --- calibrated confidence in the app and exports (D-069) ------------------------------------

def calibrated_check(monkeypatch):
    from vericite.report import check as check_module
    from tests.test_check_report import CALIBRATION
    monkeypatch.setattr(check_module, "load_calibration", lambda sha: CALIBRATION if sha else None)
    return fixture_check(models=ModelStatus(True, {"label_sha256": "sha-of-the-label-model"}))


def test_confidence_is_the_calibrated_score_of_the_verdict(monkeypatch):
    check = calibrated_check(monkeypatch)
    row = check.rows[0]
    assert logic.confidence(row) == row.calibrated_scores["SUPPORTS"] and logic.confidence_text(row).endswith("%")
    no_evidence = next(r for r in check.rows if r.row_id == "b1-s3-r3")
    assert logic.confidence(no_evidence) is None and logic.confidence_text(no_evidence) == ""
    assert logic.results_table(check)[0]["confidence"] == logic.confidence_text(row)


def test_exports_show_calibrated_confidence_and_keep_raw_scores(monkeypatch):
    check = calibrated_check(monkeypatch)
    rows = list(csv.DictReader(io.StringIO(logic.export_csv(check).decode("utf-8-sig"))))
    assert float(rows[0]["calibrated_confidence"]) < float(rows[0]["raw_score_SUPPORTS"]) == 0.8
    assert rows[0]["calibration_temperature"] == "2.5" and rows[4]["calibrated_confidence"] == ""
    text = logic.export_markdown(check)
    assert f"**Verdict: SUPPORTS** · confidence {logic.confidence_text(check.rows[0])} (calibrated)" in text
    assert "T = 2.50" in text and "SciFact validation 0.200 → 0.100" in text
    assert "Model scores (raw, **not calibrated**" in text


def test_without_calibration_nothing_claims_to_be_calibrated():
    check = fixture_check()
    assert all(logic.confidence_text(r) == "" for r in check.rows)
    text = logic.export_markdown(check)
    assert "(calibrated)" not in text and "No calibration applied" in text


def test_page_shows_confidence(app, monkeypatch):
    from vericite.report import check as check_module
    from tests.test_check_report import CALIBRATION
    monkeypatch.setattr(check_module, "load_calibration", lambda sha: CALIBRATION if sha else None)
    monkeypatch.setattr(logic, "load_pipeline",
                        lambda *_: (FakePipeline(), ModelStatus(True, {"label_sha256": "sha-of-the-label-model"})))
    upload(app, REPORT.name, REPORT.read_bytes())
    button(app, "lookup").click()
    app.run()
    button(app, "verify").click()
    app.run()
    shown = " ".join(m.value for m in app.markdown) + " ".join(c.value for c in app.caption)
    assert "(calibrated)" in shown and "T = 2.50" in shown
