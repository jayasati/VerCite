"""Everything the app does, as plain functions (Phase 12, D-061). The Streamlit page only calls these.

No logic about citations, papers or models lives here either: it calls the Phase 8-11 code and
turns the results into tables, labels and export files.
"""

import csv
import io
import json
import urllib.parse
from pathlib import Path

from vericite.lookup.cache import PaperCache, cache_path, clear_cache
from vericite.lookup.pubmed import PubMedClient
from vericite.lookup.resolve import SELECTABLE_REASONS, Resolver, lookup_mapping, select_candidate
from vericite.lookup.semantic_scholar import default_client
from vericite.report.check import ReportCheck, load_models, verify_mapping
from vericite.report.extract import ExtractionError, extract_upload
from vericite.report.mapping import map_citations
from vericite.report.schema import NEEDS_REVIEW, ReportMapping

LIMITATIONS = (
    "**Limitations.** VeriCite reads only the cited paper's **abstract** — not the full text, tables or "
    "figures. Its models were trained on **biomedical** claims and may do worse on other topics. "
    "**Confidence** is calibrated on SciFact validation data (temperature scaling); on other kinds of claims it "
    "can still be too high (it was on HealthVer health claims). The **raw scores** are not calibrated. Verdicts "
    "**can be wrong** — check the evidence yourself before relying on a result.")


def calibration_note(calibration: dict | None) -> str:
    """One sentence with the measured numbers, read from configs/calibration.json (never hard-coded)."""
    if not calibration:
        return "No calibration applied: only raw, uncalibrated scores are shown."
    ece = calibration.get("ece", {})
    scifact, healthver = ece.get("scifact_validation_out_of_fold", {}), ece.get("healthver_dev", {})
    return (f"Confidence = temperature-scaled score of the verdict (T = {calibration['temperature']:.2f}, fitted on "
            f"{calibration.get('fitted_on', 'SciFact validation')}). Expected calibration error, raw → calibrated: "
            f"SciFact validation {scifact.get('raw', float('nan')):.3f} → {scifact.get('calibrated', float('nan')):.3f} "
            f"(out-of-fold), HealthVer dev {healthver.get('raw', float('nan')):.3f} → "
            f"{healthver.get('calibrated', float('nan')):.3f}. 0 would be perfect.")


def confidence(row) -> float | None:
    """Calibrated score of the model's own verdict (D-069), or None when there is none — also when the
    AI judge replaced the verdict (the calibration describes VeriCite's model, not the judge)."""
    if not row.verdict or not row.calibrated_scores or row.model_verdict:
        return None
    return row.calibrated_scores.get(row.verdict)


def judge_text(row) -> str:
    """One sentence about the AI judge's answer for this row (D-073), or ''."""
    ai = row.ai_judgement
    if not ai:
        return ""
    who = f"AI second check ({ai.get('provider')}, {ai.get('model')})"
    if ai.get("outcome") != "answered":
        return f"{who} could not answer ({ai.get('outcome')}); VeriCite's verdict is shown."
    quotes = "its quotes were found in the abstract" if ai.get("quotes_found") else "its quotes were NOT found in the abstract"
    if ai.get("used"):
        return (f"{who} said {ai['label']} — {ai.get('reason', '')} ({quotes}). It disagreed with VeriCite's model, "
                f"which said {row.model_verdict}, so the AI's verdict is shown.")
    if ai.get("agrees"):
        return f"{who} agreed: {ai['label']} — {ai.get('reason', '')}"
    return (f"{who} said {ai['label']} — {ai.get('reason', '')}, but {quotes}, so VeriCite's verdict is kept.")


def confidence_text(row) -> str:
    value = confidence(row)
    return f"{value:.0%}" if value is not None else ""


def warning_text(row) -> str:
    """D-072 rule warning for this verdict, or ''."""
    from vericite.consistency import WARNINGS
    return WARNINGS.get(row.consistency_warning or "", "")


def verdict_reliability_note(row) -> str:
    """How often this kind of verdict was wrong on development data (D-072), or ''."""
    from vericite.consistency import VERDICT_ERROR_RATES
    if row.verdict not in VERDICT_ERROR_RATES:
        return ""
    wrong, total = VERDICT_ERROR_RATES[row.verdict]
    return (f"In our tests on development data, {row.verdict} verdicts were wrong {wrong / total:.0%} of the time "
            f"({wrong} of {total}) — read the evidence before relying on it.")


def needs_attention(row) -> bool:
    return bool(row.consistency_warning)

PRIVACY = (
    "- Your report is read **in memory** for this browser session. VeriCite does not write it to disk; "
    "closing the tab or uploading another file discards it.\n"
    "- Only DOIs and, for references without a DOI, the extracted paper **title** are sent to Semantic "
    "Scholar; DOIs are also sent to PubMed (NCBI) to find abstracts Semantic Scholar lacks. Your "
    "sentences stay on this computer — **except** for the AI second check: when an OpenAI key is set up, each "
    "verified sentence and its paper's abstract are sent to OpenAI (not stored there: `store: false`). "
    "Set `VERICITE_AI_CHECK=off` in `.env` to keep everything local.\n"
    "- Paper metadata and abstracts are cached in `{cache}` (no report text). Use **Clear paper cache** "
    "to delete it.\n"
    "- Results are kept only in this session until you download them.")

VERDICTS = ("SUPPORTS", "CONTRADICTS", "NEI")
# Every value the "Result" column can take, in display order, with a plain-language meaning.
RESULTS = {
    "SUPPORTS": "the model found evidence in the abstract that supports the sentence",
    "CONTRADICTS": "the model found evidence in the abstract that contradicts the sentence",
    "NEI": "not enough information: the abstract does not establish the sentence (a model verdict)",
    "CITATION_NOT_FOUND": "the lookup service answered that no such paper exists — possibly fabricated, please check",
    "ABSTRACT_UNAVAILABLE": "the paper has no abstract, or the service could not be reached (see reason)",
    "NEEDS_REVIEW": "VeriCite could not match this citation safely — a person must decide (see reason)",
    "UNSUPPORTED_CITATION_STYLE": "author-year citations are not supported; only numbered [1] citations are",
    "VERIFICATION_ERROR": "the model could not run for this pair (see reason)",
    "UNCITED": "a sentence without a citation; listed, never checked",
    "NOT_CHECKED": "waiting for the next step",
}
FAILURE_REASONS = ("network_unavailable", "rate_limited", "service_error", "malformed_response", "offline")


# --- step 1-2: upload and preview -------------------------------------------------------------

def read_upload(filename: str, data: bytes):
    """(document, mapping, None) or (None, None, readable error). Nothing is written to disk."""
    try:
        document = extract_upload(filename, data)
    except ExtractionError as error:
        return None, None, f"{error} ({error.code})"
    return document, map_citations(document), None


def text_preview(document) -> list[dict]:
    return [{"#": b.index, "kind": b.kind, "text": b.text} for b in document.blocks]


def references_table(mapping: ReportMapping) -> list[dict]:
    return [{"ref": e.number, "DOI": e.doi or "", "title (if detected)": e.title or "", "as written": e.raw_text}
            for e in mapping.references]


def result_label(row) -> str:
    if row.verdict:
        return row.verdict
    if row.status == NEEDS_REVIEW and row.review_reason == "unsupported_citation_style":
        return "UNSUPPORTED_CITATION_STYLE"
    return row.status or "NOT_CHECKED"


def citations_table(mapping_or_check) -> list[dict]:
    return [{"row": r.row_id, "sentence": r.claim_sentence, "marker": r.citation_marker or "",
             "ref": r.reference_number, "result": result_label(r), "reason": r.review_reason or ""}
            for r in mapping_or_check.rows]


# --- step 3: paper lookup and candidate review -------------------------------------------------

def make_resolver(data_dir: Path, offline: bool, abstracts_json: bytes | None = None, refresh: bool = False) -> Resolver:
    """Raises ValueError for an unreadable abstracts file."""
    offline_abstracts = None
    if abstracts_json:
        try:
            offline_abstracts = json.loads(abstracts_json.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"the abstracts file is not valid JSON: {error}") from error
        if not isinstance(offline_abstracts, dict):
            raise ValueError("the abstracts file must be a JSON object keyed by DOI")
    return Resolver(None if offline else default_client(), PaperCache(cache_path(data_dir)), offline_abstracts,
                    pubmed=None if offline else PubMedClient(), offline=offline, refresh=refresh)


def run_lookup(mapping: ReportMapping, resolver: Resolver) -> ReportMapping:
    return lookup_mapping(mapping, resolver)[0]


def lookup_table(looked_up: ReportMapping) -> list[dict]:
    return [{"ref": r.reference_number, "outcome": "found" if r.status == "RESOLVED" else r.status,
             "reason": r.reason or "", "paper": (r.paper or {}).get("title") or "",
             "abstract sentences": len(r.abstract_sentences)} for r in looked_up.resolutions]


def lookup_failures(looked_up: ReportMapping) -> list[str]:
    """One message per reference whose lookup failed (as opposed to "not found")."""
    return [f"[{r.reference_number}] {r.reason}" for r in looked_up.resolutions if r.reason in FAILURE_REASONS]


def candidate_label(candidate: dict) -> str:
    parts = [candidate.get("title") or "(no title)", str(candidate.get("year") or "year ?"),
             f"DOI {candidate['doi']}" if candidate.get("doi") else "no DOI"]
    if candidate.get("title_similarity") is not None:
        parts.append(f"title similarity {candidate['title_similarity']}")
    return " · ".join(parts)


def review_items(looked_up: ReportMapping) -> list[dict]:
    """References waiting for a person's choice among the resolver's candidates (P-17)."""
    entries = {e.number: e for e in looked_up.references}
    return [{"reference_number": r.reference_number, "reason": r.reason,
             "as_written": entries[r.reference_number].raw_text,
             "candidates": [candidate_label(c) for c in r.candidates]}
            for r in looked_up.resolutions
            if r.status == NEEDS_REVIEW and r.reason in SELECTABLE_REASONS and r.candidate_papers]


def apply_choices(looked_up: ReportMapping, choices: dict[int, int | None], resolver: Resolver | None = None) -> ReportMapping:
    """choices: reference number -> candidate index, or None to keep it in review. With the lookup's
    resolver, a chosen paper without an abstract is also looked up in PubMed (D-067)."""
    for number, index in sorted(choices.items()):
        if index is not None:
            looked_up = select_candidate(looked_up, number, index, resolver)
    return looked_up


# --- step 4: verification ----------------------------------------------------------------------

def load_pipeline(checkpoint_dir: Path, device: str):
    return load_models(checkpoint_dir, device)


def run_verification(looked_up: ReportMapping, pipeline, models, progress=None) -> ReportCheck:
    return verify_mapping(looked_up, pipeline, models, progress)


def make_judge():
    """The OpenAI judge if a key is configured (D-073), else None. Tests replace this."""
    from vericite.judge import default_judge
    return default_judge()


def run_ai_judge(check: ReportCheck, judge, progress=None, scope: str = "doubtful") -> ReportCheck:
    from vericite.judge import apply_judge
    return apply_judge(check, judge, progress, scope)


def ai_check_scope() -> str:
    from vericite.judge import ai_check_scope as scope
    return scope()


def judge_note(check: ReportCheck) -> str:
    meta = check.ai_judge
    if not meta:
        return "AI second check: not used."
    return (f"AI second check: {meta['provider']} {meta['model']} checked {meta['doubtful_rows']} pair(s) "
            f"({meta['requests']} request(s)) and changed {meta['changed_verdicts']} verdict(s). Rule: {meta['rule']}. "
            f"Sent: {meta['sent']}.")


# --- step 5: results -----------------------------------------------------------------------------

def summary(check: ReportCheck) -> dict:
    """Counts only. Deliberately no 'accuracy' or score: verdict counts are not a quality measure."""
    pairs = [r for r in check.rows if r.reference_number is not None]
    by_result = {}
    for row in check.rows:
        label = result_label(row)
        by_result[label] = by_result.get(label, 0) + 1
    # every row is exactly one of: a pair, a cited sentence that could not be tied to one reference, uncited
    return {"rows": len(check.rows), "claim_reference_pairs": len(pairs),
            "pairs_verified_by_model": sum(r.verdict is not None for r in pairs),
            "cited_sentences_without_reference": sum(r.reference_number is None and r.status != "UNCITED"
                                                     for r in check.rows),
            "uncited_sentences": sum(r.status == "UNCITED" for r in check.rows),
            "by_result": {k: by_result[k] for k in RESULTS if k in by_result}}


def summary_line(counts: dict) -> str:
    line = (f"{counts['claim_reference_pairs']} claim–reference pairs · {counts['pairs_verified_by_model']} verified "
            f"by the model · {counts['uncited_sentences']} uncited sentences")
    if counts["cited_sentences_without_reference"]:
        line += (f" · {counts['cited_sentences_without_reference']} cited sentences that could not be tied to "
                 "one reference (see NEEDS_REVIEW / UNSUPPORTED_CITATION_STYLE)")
    return line


def chosen_by(row) -> str:
    provenance = row.abstract_provenance or {}
    if not row.paper:
        return ""
    return "you (candidate choice)" if provenance.get("selected_by") == "user" else "automatic"


def results_table(check: ReportCheck, results: list[str] | None = None) -> list[dict]:
    table = [{"row": r.row_id, "sentence": r.claim_sentence, "marker": r.citation_marker or "",
              "ref": r.reference_number, "paper": (r.paper or {}).get("title") or "",
              "result": result_label(r), "reason": r.review_reason or r.verdict_reason or "",
              "confidence": confidence_text(r), "check": "⚠ likely misread" if r.consistency_warning else "",
              "paper chosen by": chosen_by(r)} for r in check.rows]
    return [t for t in table if results is None or t["result"] in results]


def row_details(check: ReportCheck, row_id: str) -> dict:
    row = next(r for r in check.rows if r.row_id == row_id)
    resolution = next((r for r in check.resolutions if r.reference_number == row.reference_number), None)
    return {"row": row, "result": result_label(row), "meaning": RESULTS[result_label(row)],
            "bibliography": row.bibliography_text, "paper": row.paper, "provenance": row.abstract_provenance,
            "abstract_sentences": resolution.abstract_sentences if resolution else (),
            "candidates": resolution.candidates if resolution and row.status == NEEDS_REVIEW else (),
            "evidence": row.evidence, "scores": row.scores}


# --- step 6: export ------------------------------------------------------------------------------

CSV_COLUMNS = ("row_id", "paragraph", "sentence", "claim_sentence", "claim_text_for_model", "citation_marker",
               "reference_number", "bibliography_text", "paper_title", "paper_doi", "paper_year", "paper_url",
               "provider_paper_id", "result", "status", "verdict", "verdict_reason", "review_reason",
               "evidence_sentence_ids", "evidence_text", "calibrated_confidence", "calibration_temperature", "warning",
               "model_verdict_before_ai", "ai_judge_label", "ai_judge_used", "ai_judge_note",
               "raw_score_SUPPORTS", "raw_score_NEI", "raw_score_CONTRADICTS",
               "abstract_source", "abstract_provider", "retrieved_at", "lookup", "paper_chosen_by",
               "checked_at", "vericite_version", "git_commit", "selector_sha256", "label_sha256")


def csv_record(check: ReportCheck, row) -> dict:
    paper, provenance, scores = row.paper or {}, row.abstract_provenance or {}, row.scores or {}
    return {
        "row_id": row.row_id, "paragraph": row.location.paragraph, "sentence": row.location.sentence,
        "claim_sentence": row.claim_sentence, "claim_text_for_model": row.claim_text_for_model or "",
        "citation_marker": row.citation_marker or "", "reference_number": row.reference_number or "",
        "bibliography_text": row.bibliography_text or "", "paper_title": paper.get("title") or "",
        "paper_doi": paper.get("doi") or "", "paper_year": paper.get("year") or "", "paper_url": paper.get("url") or "",
        "provider_paper_id": paper.get("provider_paper_id") or "", "result": result_label(row),
        "status": row.status or "", "verdict": row.verdict or "", "verdict_reason": row.verdict_reason or "",
        "review_reason": row.review_reason or "",
        "evidence_sentence_ids": " ".join(str(e["sentence_id"]) for e in row.evidence),
        "evidence_text": " | ".join(e["text"] for e in row.evidence),
        "raw_score_SUPPORTS": scores.get("SUPPORTS", ""), "raw_score_NEI": scores.get("NEI", ""),
        "raw_score_CONTRADICTS": scores.get("CONTRADICTS", ""),
        "calibrated_confidence": confidence(row) if confidence(row) is not None else "",
        "warning": warning_text(row),
        "model_verdict_before_ai": row.model_verdict or "",
        "ai_judge_label": (row.ai_judgement or {}).get("label", ""),
        "ai_judge_used": "yes" if (row.ai_judgement or {}).get("used") else ("no" if row.ai_judgement else ""),
        "ai_judge_note": judge_text(row),
        "calibration_temperature": check.calibration["temperature"] if check.calibration and row.calibrated_scores else "",
        "abstract_source": provenance.get("source") or "", "abstract_provider": provenance.get("provider") or "",
        "retrieved_at": provenance.get("retrieved_at") or "", "lookup": provenance.get("lookup") or "",
        "paper_chosen_by": chosen_by(row), "checked_at": check.checked_at, "vericite_version": check.vericite_version,
        "git_commit": check.git_commit or "", "selector_sha256": check.models.detail.get("selector_sha256", ""),
        "label_sha256": check.models.detail.get("label_sha256", ""),
    }


FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Text a spreadsheet could run as a formula gets a leading apostrophe (CSV injection; review R3)."""
    return f"'{value}" if isinstance(value, str) and value.startswith(FORMULA_STARTS) else value


def export_csv(check: ReportCheck) -> bytes:
    """UTF-8 with a byte-order mark so Excel shows Greek letters and accents correctly (D-061)."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for row in check.rows:
        writer.writerow({key: safe_cell(value) for key, value in csv_record(check, row).items()})
    return buffer.getvalue().encode("utf-8-sig")


MARKDOWN_SPECIAL = set("\\`*_<>|$~")  # emphasis, code, HTML, tables, Streamlit math


def md(text) -> str:
    """Report and paper text shown as plain text inside Markdown (page and export).

    Escapes only what can create structure: `< >` (HTML and autolinks), `* _ ~` (emphasis), `` ` ``
    (code), `|` (tables), `$` (Streamlit math), `\\`, and the `](` that turns `[text](url)` into a link
    or `![x](url)` into a remote image (review R4). Citation markers like [1] and ordinary punctuation
    stay readable. Whitespace is collapsed, so report text never starts a line: no headings, lists or
    link definitions can be created."""
    text = "".join(f"\\{ch}" if ch in MARKDOWN_SPECIAL else ch for ch in " ".join(str(text).split()))
    return text.replace("](", "]\\(")


# Plain-language explanations of every reason code (Phase 9 mapping, Phase 10 lookup, Phase 11 model).
LOOKUP_REASON_TEXT = {
    "no_evidence_selected": "No sentence of the abstract was selected as evidence, so the model's verdict is NEI.",
    "no_abstract_published": "The paper was found, but neither Semantic Scholar nor PubMed has its abstract.",
    "rate_limited": "The paper service was busy (rate limit). Run the lookup again later.",
    "network_unavailable": "The paper service could not be reached. Check the internet connection and try again.",
    "service_error": "The paper service returned an error. Try again later.",
    "malformed_response": "The paper service sent an unreadable answer. Try again later.",
    "offline": "Offline mode: the paper was not in the cache or the abstracts file.",
    "doi_not_found": "Neither Semantic Scholar nor PubMed knows this DOI. The citation may be wrong or fabricated — check it.",
    "title_not_found": "No paper with a similar title was found. The citation may be wrong or fabricated — check it.",
    "doi_and_title_not_found": "Neither the DOI nor the title was found. The citation may be wrong or fabricated — check it.",
    "ambiguous_match": "Several papers could match this reference; choose one in the app or check by hand.",
    "title_mismatch": "The DOI belongs to a paper whose title differs from the cited title — possibly the wrong paper.",
    "doi_not_found_title_matched": "The DOI is unknown, but a paper with the cited title exists; confirm it is the same paper.",
    "no_identifier": "The reference has no DOI and no clearly marked title, so it could not be looked up.",
    "model_unavailable": "The models could not be loaded, so this pair was not checked.",
    "invalid_input": "The sentence or abstract was empty, so this pair was not checked.",
}


def reason_text(code: str | None) -> str:
    """'unexpected_error (KeyError)' and other codes -> a sentence a reader understands."""
    if not code or code in ("evidence_selected", "ai_judge_override"):  # the override is explained by judge_text()
        return ""
    from vericite.report.mapping import REVIEW_TEXT
    base = code.split(" ")[0]
    if base == "unexpected_error":
        return f"The model failed on this pair ({code[len(base):].strip(' ()') or 'error'}); other pairs were checked."
    return LOOKUP_REASON_TEXT.get(base) or REVIEW_TEXT.get(base) or code


def source_text(row) -> str:
    """Where the abstract came from, named by provider (also when it was served from the local cache)."""
    provenance = row.abstract_provenance or {}
    provider = {"semantic_scholar": "Semantic Scholar", "pubmed": "PubMed", "user_file": "your abstracts file"}.get(
        provenance.get("provider"), provenance.get("provider") or "unknown")
    parts = [provider]
    if provenance.get("pmid"):
        parts.append(f"PMID {provenance['pmid']}")
    when = provenance.get("retrieved_at")
    if when and when not in ("offline file", "not cached"):
        parts.append(f"retrieved {str(when)[:10]}")
    if provenance.get("source") == "cache":
        parts.append("from the local cache")
    if provenance.get("selected_by") == "user":
        parts.append("paper chosen by you")
    return ", ".join(parts)


def paper_link_targets(row) -> list[tuple[str, str]]:
    """(name, URL) pairs built by VeriCite from identifiers — never URLs copied from the report.
    Identifiers are percent-encoded, so no character of a DOI can break out of a link."""
    paper, provenance = row.paper or {}, row.abstract_provenance or {}
    links = []
    if paper.get("doi"):
        links.append(("DOI", "https://doi.org/" + urllib.parse.quote(str(paper["doi"]), safe="/:;._-")))
    if provenance.get("pmid"):
        links.append(("PubMed", f"https://pubmed.ncbi.nlm.nih.gov/{urllib.parse.quote(str(provenance['pmid']), safe='')}/"))
    paper_id = paper.get("provider_paper_id") or ""
    if paper.get("provider") == "semantic_scholar" and paper_id:
        links.append(("Semantic Scholar", "https://www.semanticscholar.org/paper/" + urllib.parse.quote(paper_id, safe="")))
    return links


def paper_links(row) -> list[str]:
    return [f"[{name}]({url})" for name, url in paper_link_targets(row)]


def report_pairs(check: ReportCheck) -> tuple[list, list, dict]:
    """(sentence-reference rows, uncited rows, row_id -> number 1..n) — the numbering every view shares."""
    pairs = [r for r in check.rows if r.reference_number is not None or r.status not in ("UNCITED", None)]
    uncited = [r for r in check.rows if r.status == "UNCITED"]
    return pairs, uncited, {row.row_id: i for i, row in enumerate(pairs, start=1)}


SEVERITY = ("CONTRADICTS", "CITATION_NOT_FOUND", "NEEDS_REVIEW", "UNSUPPORTED_CITATION_STYLE", "VERIFICATION_ERROR",
            "ABSTRACT_UNAVAILABLE", "NEI", "SUPPORTS", "UNCITED", "NOT_CHECKED")


def highlighted_blocks(document, check: ReportCheck) -> list[dict]:
    """The report as text blocks split into pieces: {"text", "result" (None = plain), "numbers"}.

    Sentence positions come from the Phase 9 rows (block index + character offsets in the block's
    normalized text). A sentence citing several papers gets the most serious of its results.
    """
    _, _, numbers = report_pairs(check)
    spans: dict[tuple[int, int, int], list] = {}
    for row in check.rows:
        loc = row.location
        spans.setdefault((loc.paragraph, loc.char_start, loc.char_end), []).append(row)
    blocks = []
    for block in document.blocks:
        text, pieces, position = block.normalized_text, [], 0
        for (_, start, end), rows in sorted((k, v) for k, v in spans.items() if k[0] == block.index):
            if start < position:  # never overlap; keep the first
                continue
            if start > position:
                pieces.append({"text": text[position:start], "result": None, "numbers": []})
            result = min((result_label(r) for r in rows), key=SEVERITY.index)
            pieces.append({"text": text[start:end], "result": result,
                           "numbers": [numbers[r.row_id] for r in rows if r.row_id in numbers]})
            position = end
        if position < len(text):
            pieces.append({"text": text[position:], "result": None, "numbers": []})
        blocks.append({"kind": block.kind, "pieces": pieces})
    return blocks


ATTENTION_ORDER = ("CONTRADICTS", "CITATION_NOT_FOUND", "NEEDS_REVIEW", "UNSUPPORTED_CITATION_STYLE", "NEI",
                   "ABSTRACT_UNAVAILABLE", "VERIFICATION_ERROR")
RESULT_HEADINGS = {
    "CONTRADICTS": "Contradicted by the cited abstract", "CITATION_NOT_FOUND": "Cited paper not found",
    "NEEDS_REVIEW": "Needs your review", "UNSUPPORTED_CITATION_STYLE": "Citation style not supported",
    "NEI": "Not established by the cited abstract (NEI)", "ABSTRACT_UNAVAILABLE": "Abstract not available — not checked",
    "VERIFICATION_ERROR": "Not checked (model error)", "SUPPORTS": "Supported by the cited abstract",
}


def pair_section(number: int, row) -> list[str]:
    label = result_label(row)
    lines = [f"### {number}. {RESULT_HEADINGS.get(label, label)} — citation {md(row.citation_marker or '')}", "",
             f"> {md(row.claim_sentence)}", ""]
    if row.reference_number is not None:
        lines.append(f"**Cited reference {row.reference_number}:** {md(row.bibliography_text)}")
        lines.append("")
    if row.paper:
        paper = row.paper
        title = md(paper.get("title") or "(no title)")
        links = paper_links(row)
        lines += [f"**Paper found:** {title} ({paper.get('year') or 'year unknown'})"
                  + (" · " + " · ".join(links) if links else ""), ""]
        if row.abstract_provenance and row.abstract_provenance.get("sentence_count"):
            lines += [f"**Abstract from:** {source_text(row)}", ""]
    explanation = reason_text(row.review_reason or row.verdict_reason)
    if row.verdict:
        shown = confidence_text(row)
        lines.append(f"**Verdict: {row.verdict}**" + (f" · confidence {shown} (calibrated)" if shown else "")
                     + (f" — {explanation}" if explanation else ""))
        if warning_text(row):
            lines += ["", f"> ⚠ **{warning_text(row)}**"]
        if judge_text(row):
            lines += ["", f"**{md(judge_text(row))}**"]
            for quote in (row.ai_judgement or {}).get("quotes") or []:
                lines += ["", f"> AI quote: {md(quote)}"]
        if verdict_reliability_note(row):
            lines += ["", f"*{verdict_reliability_note(row)}*"]
    elif explanation:
        lines.append(f"**Why not checked:** {explanation}")
    lines.append("")
    if row.evidence:
        lines.append("Evidence the model selected from the abstract:")
        lines.append("")
        for item in row.evidence:
            lines.append(f"> ({item['sentence_id']}) {md(item['text'])}")
            lines.append(">")
        lines[-1] = ""
    if row.scores:
        raw = " · ".join(f"{k} {v:.2f}" for k, v in row.scores.items())
        lines += [f"Model scores (raw, **not calibrated**, not the chance of being true): {raw}", ""]
    return lines


def export_markdown(check: ReportCheck) -> str:
    """A report a person can read top to bottom: overview first, problems before agreements,
    plain-language reasons, links to check every paper, uncited sentences listed at the end."""
    counts = summary(check)
    pairs, uncited, numbered = report_pairs(check)
    lines = [f"# VeriCite check of “{md(check.report_filename)}”", "",
             f"Checked {check.checked_at[:16].replace('T', ' ')} UTC · VeriCite {check.vericite_version}"
             f" · code {check.git_commit or 'unknown'}", "", LIMITATIONS, "",
             "## At a glance", "", summary_line(counts) + ".",
             "These counts describe what the model concluded; they are **not** a score for how correct the report is.", "",
             "| # | Sentence (shortened) | Cited | Result |", "|---|---|---|---|"]
    for row in pairs:
        sentence = row.claim_text_for_model or row.claim_sentence
        short = sentence if len(sentence) <= 90 else sentence[:87].rstrip() + "…"
        lines.append(f"| {numbered[row.row_id]} | {md(short)} | {md(row.citation_marker or '—')} | {result_label(row)} |")
    lines.append("")
    attention = [r for label in ATTENTION_ORDER for r in pairs if result_label(r) == label]
    attention.sort(key=lambda r: not needs_attention(r))  # likely misreads first (stable within each result)
    supported = [r for r in pairs if result_label(r) == "SUPPORTS"]
    if attention:
        lines += ["## Check these first", "",
                  "Contradicted, unclear or unchecked citations, most serious first.", ""]
        for row in attention:
            lines += pair_section(numbered[row.row_id], row)
    if supported:
        lines += ["## Supported by the cited abstract", "",
                  "The model found supporting evidence. It can still be wrong — read the evidence.", ""]
        for row in supported:
            lines += pair_section(numbered[row.row_id], row)
    if uncited:
        lines += ["## Sentences without a citation (not checked)", ""]
        lines += [f"- {md(row.claim_sentence)}" for row in uncited]
        lines.append("")
    detail = check.models.detail
    lines += ["## About this check", "",
              f"- Scores: {check.score_note}.",
              f"- {calibration_note(check.calibration)}",
              f"- {md(judge_note(check))}",
              "- Each sentence is compared only with the abstract of the paper it cites; a sentence citing two "
              "papers is checked twice, once per paper."]
    if check.models.available:
        lines.append(f"- Models: {detail.get('selector_checkpoint')} (sha256 {str(detail.get('selector_sha256'))[:12]}…) "
                     f"and {detail.get('label_checkpoint')} (sha256 {str(detail.get('label_sha256'))[:12]}…), "
                     f"evidence threshold {detail.get('threshold')}.")
    else:
        lines.append(f"- Models: not available — {md(detail.get('cause', ''))}")
    lines.append("")
    return "\n".join(lines)


def export_json(check: ReportCheck) -> bytes:
    return json.dumps(check.to_dict(), indent=2, ensure_ascii=False).encode("utf-8")


# --- data housekeeping ---------------------------------------------------------------------------

def display_cache_path(data_dir: Path, repo_root: Path) -> str:
    path = cache_path(data_dir)
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return "<data dir>/cache/papers.sqlite"


def clear_paper_cache(data_dir: Path) -> bool:
    return clear_cache(data_dir)

