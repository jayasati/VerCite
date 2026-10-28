"""Statistical consistency check on model verdicts (D-072). Rules on wording only; no model.

The label model reads "decreased by 1 % ... not statistically significant" as a decrease, and so can
call a claim of "no significant reduction" contradicted. The rule looks for that pattern and adds a
**warning** — it never changes the verdict.

Measured on development data (D-072): it raised no warning on 447 verdicts (SciFact validation +
HealthVer dev), so there were no false alarms but also no further cases to confirm it; it is kept
because it catches the reported vitamin D error. A second rule (SUPPORTS for a "significant" claim with
non-significant evidence) never fired and was dropped; a broad rule (any CONTRADICTS with
non-significant evidence: 5 of 11 wrong vs 51 of 143 overall) did not predict errors and was not used.

Rule "nonsignificant_vs_contradicts": verdict CONTRADICTS, the claim says there was no (significant)
effect or difference, and the evidence reports a non-significant result.
"""

import re

# evidence reports a non-significant result
NONSIGNIFICANT = re.compile(
    r"\b(?:not|no|non-?)\s*(?:statistically\s+)?significant"
    r"|\bdid not (?:significantly )?(?:differ|change|reduce|increase|improve|affect|alter|lower)"
    r"|\bno (?:significant |statistically significant )?(?:difference|effect|association|change|benefit|reduction|increase)"
    r"|\bp\s*[=>]\s*0?\.(?:0[6-9]|[1-9])\d*", re.IGNORECASE)

# claim says there was no (significant) effect / difference / association
NO_EFFECT_CLAIM = re.compile(
    r"\b(?:no|not|neither|nor|without|never|fails? to|failed to|did not|does not|do not|is not|was not|were not)\b"
    r"[^.;]{0,60}?\b(?:significant\w*|effect\w*|reduc\w*|decreas\w*|increas\w*|improv\w*|differ\w*|associat\w*|"
    r"benefit\w*|lower\w*|rais\w*|chang\w*|prevent\w*|protect\w*)", re.IGNORECASE)

WARNINGS = {
    "nonsignificant_vs_contradicts": (
        "Likely misread: the claim says there was no (significant) effect and the evidence reports a "
        "non-significant result, which usually agrees with the claim. The model may have taken a small, "
        "non-significant change for a real one."),
}

# Measured on development data (D-072): how often each verdict was wrong. Shown with every verdict of that kind.
VERDICT_ERROR_RATES = {"CONTRADICTS": (51, 143), "SUPPORTS": (68, 275)}


def consistency_warning(claim: str, verdict: str | None, evidence: list[str]) -> str | None:
    """The code of the rule that applies, or None."""
    if verdict != "CONTRADICTS" or not evidence:
        return None
    if NONSIGNIFICANT.search(" ".join(evidence)) and NO_EFFECT_CLAIM.search(claim or ""):
        return "nonsignificant_vs_contradicts"
    return None
