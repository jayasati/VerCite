"""AI second check (D-073): fake OpenAI transport only — no network, no API key used."""

import json

import pytest

from vericite.app import logic
from vericite.judge import OVERRIDE_REASON, OpenAIJudge, answer_text, is_doubtful, quotes_found
from vericite.lookup.http import HttpResult
from vericite.lookup.resolve import Resolver
from tests.test_check_report import ABSTRACTS, MODELS_OK, REPORT, FakePipeline

FAKE_KEY = "sk-test-key-never-sent-anywhere-0123456789"


def responses_answer(label: str, quotes: list[str], status: str = "completed", reason: str = "synthetic reason") -> HttpResult:
    body = {"id": "resp_test", "object": "response", "status": status, "output": [
        {"type": "reasoning", "summary": []},
        {"type": "message", "role": "assistant", "content": [
            {"type": "output_text", "text": json.dumps({"label": label, "reason": reason, "quotes": quotes}),
             "annotations": []}]}]}
    return HttpResult(200, {}, json.dumps(body).encode("utf-8"))


class FakeOpenAI:
    """Answers each request with the next prepared answer; records URL, headers and body."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, url, headers, timeout, data=None):
        self.calls.append({"url": url, "headers": dict(headers), "body": json.loads(data) if data else None})
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


def judge_with(*answers):
    transport = FakeOpenAI(*answers)
    return OpenAIJudge(api_key=FAKE_KEY, model="gpt-4o-mini", transport=transport, sleep=lambda s: None,
                       clock=lambda: 0.0, min_interval=0), transport


def fixture_check():
    _, mapping, _ = logic.read_upload(REPORT.name, REPORT.read_bytes())
    looked_up = logic.run_lookup(mapping, Resolver(None, None, json.loads(ABSTRACTS.read_text(encoding="utf-8")), offline=True))
    return logic.run_verification(looked_up, FakePipeline(), MODELS_OK)


def abstract(doi):
    from tests.test_check_report import abstract_of
    return list(abstract_of(doi))


# --- the client ------------------------------------------------------------------------------

def test_request_follows_the_specification_and_sends_only_claim_and_abstract():
    judge, transport = judge_with(responses_answer("SUPPORTS", ["Drug X lowered systolic blood pressure by 12 mmHg compared with placebo."]))
    response = judge.judge("Drug X lowered systolic blood pressure.", abstract("10.1234/fake.1101"))
    assert response.outcome == "found" and response.data["label"] == "SUPPORTS"
    call = transport.calls[0]
    assert call["url"] == "https://api.openai.com/v1/responses"
    assert call["headers"]["Authorization"] == f"Bearer {FAKE_KEY}" and FAKE_KEY not in json.dumps(call["body"])
    body = call["body"]
    assert body["store"] is False and body["model"] == "gpt-4o-mini"
    assert body["text"]["format"]["type"] == "json_schema" and body["text"]["format"]["strict"] is True
    assert body["text"]["format"]["schema"]["properties"]["label"]["enum"] == ["SUPPORTS", "CONTRADICTS", "NEI"]
    assert body["input"].startswith("Claim:\nDrug X lowered systolic blood pressure.\n\nAbstract (numbered sentences):\n(0) SYNTHETIC")


@pytest.mark.parametrize("answer, reason", [
    (responses_answer("SUPPORTS", ["x"], status="incomplete"), "malformed_response"),
    (HttpResult(200, {}, b'{"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "not json"}]}]}'), "malformed_response"),
    (responses_answer("MAYBE", ["x"]), "malformed_response"),
    (HttpResult(429, {}, b"{}"), "rate_limited"),
    (HttpResult(401, {}, b"{}"), "service_error"),
    (HttpResult(404, {}, b"{}"), "service_error"),
    (TimeoutError("synthetic"), "network_unavailable"),
])
def test_failures_are_reported_not_guessed(answer, reason):
    judge, _ = judge_with(answer)
    response = judge.judge("A claim.", ["One sentence."])
    assert (response.outcome, response.reason) == ("failed", reason)


def test_answer_text_reads_the_raw_response():
    body = json.loads(responses_answer("NEI", []).body)
    assert json.loads(answer_text(body))["label"] == "NEI"
    assert answer_text({"output": [{"type": "reasoning"}]}) is None


def test_quote_check():
    sentences = ["The pooled analysis showed a 1% decrease; however, the difference was not statistically significant.",
                 "Another sentence."]
    assert quotes_found(["the difference was NOT statistically   significant"], sentences)
    assert quotes_found(["“The pooled analysis showed a 1% decrease; however,"], sentences)
    assert not quotes_found(["Vitamin D clearly prevented falls."], sentences)  # invented
    assert not quotes_found([], sentences) and not quotes_found([" "], sentences)


# --- applying it to a report check ---------------------------------------------------------------

def test_only_doubtful_rows_are_sent():
    check = fixture_check()
    doubtful = [r.row_id for r in check.rows if is_doubtful(r)]
    # fixture verdicts: SUPPORTS x2 (no calibration -> not doubtful), CONTRADICTS, NEI x3
    assert doubtful == ["b1-s1-r2", "b1-s2-r1", "b1-s2-r2", "b1-s3-r3"]
    judge, transport = judge_with(responses_answer("CONTRADICTS", ["Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change with placebo."]))
    judged = logic.run_ai_judge(check, judge)
    assert len(transport.calls) == 4 and judged.ai_judge["doubtful_rows"] == 4
    sent = " ".join(c["body"]["input"] for c in transport.calls)
    assert "Regular exercise" not in sent and "Drug X reduces migraine" not in sent  # uncited / unavailable rows never sent


def test_disagreement_with_real_quotes_replaces_the_verdict():
    check = fixture_check()
    quote = "Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change with placebo."
    judge, _ = judge_with(responses_answer("SUPPORTS", [quote], reason="It says blood pressure fell."))
    judged = logic.run_ai_judge(check, judge)
    row = next(r for r in judged.rows if r.row_id == "b1-s1-r2")  # model said CONTRADICTS
    assert (row.verdict, row.model_verdict, row.verdict_reason) == ("SUPPORTS", "CONTRADICTS", OVERRIDE_REASON)
    assert row.ai_judgement["used"] and row.ai_judgement["quotes_found"]
    assert row.scores == next(r for r in check.rows if r.row_id == "b1-s1-r2").scores  # model scores kept
    assert logic.confidence(row) is None  # calibration describes the model, not the judge
    assert "which said CONTRADICTS, so the AI's verdict is shown" in logic.judge_text(row)
    assert judged.ai_judge["changed_verdicts"] >= 1


def test_invented_quotes_never_override():
    check = fixture_check()
    judge, _ = judge_with(responses_answer("SUPPORTS", ["Drug X cured hypertension in every patient."]))
    row = next(r for r in logic.run_ai_judge(check, judge).rows if r.row_id == "b1-s1-r2")
    assert (row.verdict, row.model_verdict) == ("CONTRADICTS", None)
    assert row.ai_judgement["used"] is False and row.ai_judgement["quotes_found"] is False
    assert "were NOT found in the abstract, so VeriCite's verdict is kept" in logic.judge_text(row)


def test_agreement_and_failure_keep_the_verdict():
    check = fixture_check()
    judge, _ = judge_with(HttpResult(429, {}, b"{}"))
    row = next(r for r in logic.run_ai_judge(check, judge).rows if r.row_id == "b1-s1-r2")
    assert row.verdict == "CONTRADICTS" and row.ai_judgement["outcome"] == "rate_limited"
    assert "could not answer (rate_limited)" in logic.judge_text(row)


def test_exports_show_the_judge(tmp_path):
    from vericite.app.html_export import export_html
    check = fixture_check()
    quote = "Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change with placebo."
    judge, _ = judge_with(responses_answer("SUPPORTS", [quote]))
    judged = logic.run_ai_judge(check, judge)
    markdown = logic.export_markdown(judged)
    assert "AI second check (openai, gpt-4o-mini) said SUPPORTS" in markdown and "AI quote:" in markdown
    assert "AI second check: openai gpt-4o-mini checked 4 pair(s)" in markdown
    import csv
    import io
    rows = {r["row_id"]: r for r in csv.DictReader(io.StringIO(logic.export_csv(judged).decode("utf-8-sig")))}
    assert (rows["b1-s1-r2"]["verdict"], rows["b1-s1-r2"]["model_verdict_before_ai"], rows["b1-s1-r2"]["ai_judge_used"]) == \
        ("SUPPORTS", "CONTRADICTS", "yes")
    page = export_html(judged)
    assert 'class="judge"' in page and FAKE_KEY not in page and FAKE_KEY not in markdown


def test_without_the_judge_nothing_is_claimed():
    check = fixture_check()
    assert check.ai_judge is None and "AI second check: not used." in logic.export_markdown(check)


def run_page(monkeypatch, tmp_path, scope: str):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    from tests.test_app import APP, button, offline_resolver, upload
    monkeypatch.setenv("VERICITE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("VERICITE_AI_CHECK", scope)
    monkeypatch.setattr(logic, "make_resolver", offline_resolver)
    monkeypatch.setattr(logic, "load_pipeline", lambda *_: (FakePipeline(), MODELS_OK))
    quote = "Systolic blood pressure fell by 8 mmHg in the Drug X group and did not change with placebo."
    judge, transport = judge_with(responses_answer("SUPPORTS", [quote]))
    monkeypatch.setattr(logic, "make_judge", lambda: judge)
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    upload(at, REPORT.name, REPORT.read_bytes())
    button(at, "lookup").click()
    at.run()
    button(at, "verify").click()
    at.run()
    st.cache_resource.clear()
    return at, transport


def test_page_runs_the_second_check_automatically_after_the_model(monkeypatch, tmp_path):
    at, transport = run_page(monkeypatch, tmp_path, "all")
    # 6 verified rows, 5 distinct (claim, abstract) inputs: every verified pair is checked, no switch needed
    assert len(transport.calls) == 5 and not at.exception
    assert "Verification finished" in [s.label for s in at.status]
    assert any("checked 6 pair(s)" in c.value for c in at.caption)  # one short, visible note — not hidden
    assert at.metric  # results shown after both steps


def test_page_second_check_can_be_switched_off_in_env(monkeypatch, tmp_path):
    at, transport = run_page(monkeypatch, tmp_path, "off")
    assert transport.calls == [] and at.metric


def test_scope_all_checks_every_verified_pair_and_doubtful_only_some():
    check = fixture_check()
    judge, transport = judge_with(responses_answer("SUPPORTS", ["x"]))
    assert logic.run_ai_judge(check, judge, scope="all").ai_judge["doubtful_rows"] == 6
    assert logic.run_ai_judge(check, judge, scope="doubtful").ai_judge["doubtful_rows"] == 4


def test_scope_setting(monkeypatch):
    from vericite.judge import ai_check_scope
    for value, expected in (("all", "all"), ("DOUBTFUL", "doubtful"), ("off", "off"), ("nonsense", "all")):
        monkeypatch.setenv("VERICITE_AI_CHECK", value)
        assert ai_check_scope() == expected
