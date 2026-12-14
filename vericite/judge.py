"""External AI judge for doubtful verdicts (D-073): OpenAI Responses API. Off unless switched on.

Read from OpenAI's official OpenAPI specification (github.com/openai/openai-openapi, version 2.3.0,
2026-10-28; the docs website answered 403 to automated reading):
- POST https://api.openai.com/v1/responses, key as an HTTP bearer token
- body: model, instructions, input, text.format = {type: "json_schema", name, schema, strict}, store,
  max_output_tokens; `store` defaults to true ("stored for at least 30 days") -> we send store: false
- answer: output[] items of type "message" with content[] items of type "output_text" holding the text
  (`output_text` on the response object is SDK-only); status "completed" | "failed" | "incomplete" | ...

What leaves the laptop when switched on: for each doubtful row, the claim sentence (report text) and
that paper's abstract. The API key is sent only in the Authorization header and never stored or shown.

Rules (team decision D-073):
- doubtful = model verdict CONTRADICTS or NEI, a consistency warning (D-072), or calibrated confidence < 70 %;
- the judge must quote the abstract sentences it relies on; quotes are checked against the abstract;
- when the judge disagrees and its quotes check out, its label **replaces** the verdict; the model's own
  verdict is kept in `model_verdict` and shown. Otherwise the model's verdict stays.
"""

import json
import os
from dataclasses import dataclass, replace

from vericite.config import REPO_ROOT, read_env_file
from vericite.labels import LABELS
from vericite.lookup.http import FAILED, FOUND, ProviderResponse, ThrottledClient, USER_AGENT

API_BASE = "https://api.openai.com/v1"
KEY_VARIABLE = "OPENAI_API_KEY"
MODEL_VARIABLES = ("VERICITE_JUDGE_MODEL", "OPENAI_MODEL")  # first one set wins
DEFAULT_MODEL = "gpt-4o-mini"  # listed in the specification's model ids
TIMEOUT_SECONDS = 90
LOW_CONFIDENCE = 0.70
OVERRIDE_REASON = "ai_judge_override"

INSTRUCTIONS = (
    "You check whether the abstract of a scientific paper supports a claim that cites it. Use only the abstract. "
    "Answer SUPPORTS if the abstract establishes the claim, CONTRADICTS if it establishes the opposite, and NEI if it "
    "does neither. Read statistics carefully: a change that is not statistically significant means no demonstrated "
    "effect, so it supports a claim of 'no significant effect' and does not support a claim of a real effect. "
    "Give a one- or two-sentence reason, and quote the 1 to 3 abstract sentences you rely on exactly as written "
    "(an empty list only if you answer NEI because nothing is relevant).")

SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": list(LABELS)},
        "reason": {"type": "string"},
        "quotes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["label", "reason", "quotes"],
    "additionalProperties": False,
}


def setting(name: str) -> str | None:
    """Environment first — an empty environment value also wins (tests switch the check off this way) — then .env."""
    value = os.environ[name] if name in os.environ else read_env_file(REPO_ROOT / ".env").get(name, "")
    return value.strip() or None


AI_CHECK_VARIABLE = "VERICITE_AI_CHECK"
SCOPES = ("all", "doubtful", "off")


def ai_check_scope() -> str:
    """D-074: which verified rows the second check sees — 'all' (demo default), 'doubtful' or 'off'."""
    scope = (setting(AI_CHECK_VARIABLE) or "all").lower()
    return scope if scope in SCOPES else "all"


def judge_model() -> str:
    return next((setting(name) for name in MODEL_VARIABLES if setting(name)), DEFAULT_MODEL)


def answer_text(response: dict) -> str | None:
    """The text of the first output_text item, read from the raw response (no SDK)."""
    for item in response.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "message":
            for content in item.get("content") or []:
                if isinstance(content, dict) and content.get("type") == "output_text":
                    return content.get("text")
    return None


@dataclass
class OpenAIJudge(ThrottledClient):
    model: str = DEFAULT_MODEL
    base_url: str = API_BASE
    min_interval: float = 0.5

    def _headers(self) -> dict:
        return {"User-Agent": USER_AGENT, "Accept": "application/json", "Authorization": f"Bearer {self.api_key}"}

    def judge(self, claim: str, abstract_sentences: list[str]) -> ProviderResponse:
        """FOUND with data {label, reason, quotes}; FAILED for any error or unusable answer."""
        abstract = "\n".join(f"({i}) {s}" for i, s in enumerate(abstract_sentences))
        payload = {"model": self.model, "instructions": INSTRUCTIONS, "store": False, "max_output_tokens": 600,
                   "input": f"Claim:\n{claim}\n\nAbstract (numbered sentences):\n{abstract}",
                   "text": {"format": {"type": "json_schema", "name": "citation_verdict", "schema": SCHEMA, "strict": True}}}
        response = self._post("/responses", payload, timeout=TIMEOUT_SECONDS)
        if response.outcome != FOUND:  # a 404 here means a wrong endpoint or model, never "not found"
            return response if response.outcome == FAILED else ProviderResponse(FAILED, reason="service_error", detail="HTTP 404")
        body = response.data if isinstance(response.data, dict) else {}
        if body.get("status") != "completed":
            return ProviderResponse(FAILED, reason="malformed_response", detail=f"status {body.get('status')}",
                                    attempts=response.attempts)
        try:
            answer = json.loads(answer_text(body) or "")
        except ValueError:
            return ProviderResponse(FAILED, reason="malformed_response", detail="no JSON answer", attempts=response.attempts)
        if not isinstance(answer, dict) or answer.get("label") not in LABELS or not isinstance(answer.get("quotes"), list):
            return ProviderResponse(FAILED, reason="malformed_response", detail="answer does not match the schema",
                                    attempts=response.attempts)
        return ProviderResponse(FOUND, data={"label": answer["label"], "reason": str(answer.get("reason", "")),
                                             "quotes": [str(q) for q in answer["quotes"]][:3]}, attempts=response.attempts)


def default_judge() -> OpenAIJudge | None:
    """A judge when an OpenAI key is configured, else None."""
    key = setting(KEY_VARIABLE)
    return OpenAIJudge(api_key=key, model=judge_model()) if key else None


def normalize(text: str) -> str:
    return " ".join(str(text).lower().replace("“", '"').replace("”", '"').replace("’", "'").split()).strip(' ".…')


def quotes_found(quotes: list[str], abstract_sentences: list[str]) -> bool:
    """Every quote must appear in the abstract (case and spacing ignored); at least one is needed."""
    abstract = normalize(" ".join(abstract_sentences))
    cleaned = [normalize(q).removeprefix("...").strip() for q in quotes if normalize(q)]
    return bool(cleaned) and all(q in abstract for q in cleaned)


def is_doubtful(row) -> bool:
    if row.status != "VERIFIED" or not row.verdict:
        return False
    if row.verdict in ("CONTRADICTS", "NEI") or row.consistency_warning:
        return True
    confidence = (row.calibrated_scores or {}).get(row.verdict)
    return confidence is not None and confidence < LOW_CONFIDENCE


def decide(model_label: str, answer: dict | None, abstract_sentences: list[str]) -> tuple[str, bool, bool]:
    """THE replacement rule, shared by the app and the evaluation (D-073):
    (final label, AI used?, quotes found?). The AI wins only if it disagrees and its quotes are real."""
    if answer is None:
        return model_label, False, False
    found = quotes_found(answer["quotes"], abstract_sentences)
    used = answer["label"] != model_label and found
    return (answer["label"] if used else model_label), used, found


def judged_row(row, response: ProviderResponse, model: str, abstract_sentences: list[str]):
    record = {"provider": "openai", "model": model, "sent": "the claim sentence and the cited paper's abstract"}
    if response.outcome != FOUND:
        return replace(row, ai_judgement={**record, "outcome": response.reason, "detail": response.detail, "used": False})
    answer = response.data
    final, used, found = decide(row.verdict, answer, abstract_sentences)
    record.update(outcome="answered", label=answer["label"], reason=answer["reason"], quotes=answer["quotes"],
                  quotes_found=found, agrees=answer["label"] == row.verdict)
    if not used:
        return replace(row, ai_judgement={**record, "used": False})
    return replace(row, ai_judgement={**record, "used": True}, model_verdict=row.verdict, verdict=final,
                   verdict_reason=OVERRIDE_REASON)


def apply_judge(check, judge: OpenAIJudge, progress=None, scope: str = "doubtful"):
    """Ask the judge about the verified rows in `scope` ('all' or 'doubtful'; identical inputs once)."""
    abstracts = {r.reference_number: list(r.abstract_sentences) for r in check.resolutions}
    wanted = is_doubtful if scope == "doubtful" else (lambda r: r.status == "VERIFIED" and bool(r.verdict))
    doubtful = [r for r in check.rows if wanted(r) and abstracts.get(r.reference_number)]
    answers, rows = {}, []
    for row in check.rows:
        if row not in doubtful:
            rows.append(row)
            continue
        sentences = abstracts[row.reference_number]
        key = (row.claim_text_for_model, tuple(sentences))
        if key not in answers:
            answers[key] = judge.judge(row.claim_text_for_model, sentences)
            if progress:
                progress(len(answers), len(doubtful))
        rows.append(judged_row(row, answers[key], judge.model, sentences))
    which = ("every pair verified by the model" if scope != "doubtful"
             else "doubtful pairs (CONTRADICTS or NEI, a consistency warning, or calibrated confidence < 70 %)")
    meta = {"provider": "openai", "model": judge.model, "scope": scope, "doubtful_rows": len(doubtful),
            "requests": len(answers),
            "changed_verdicts": sum(bool(r.ai_judgement and r.ai_judgement.get("used")) for r in rows),
            "rule": f"checked: {which}; the AI's label replaces the model's when it disagrees and every sentence it "
                    "quotes is found in the abstract (D-073, D-074)",
            "sent": "claim sentence + cited abstract per checked pair; store=false"}
    return replace(check, rows=tuple(rows), ai_judge=meta)
