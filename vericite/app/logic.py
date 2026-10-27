"""Everything the app does, as plain functions (Phase 12, D-061). The Streamlit page only calls these.

No logic about citations, papers or models lives here either: it calls the Phase 8-11 code and
turns the results into tables, labels and export files.
"""

import csv
import io
import json
from pathlib import Path

from vericite.lookup.cache import PaperCache, cache_path, clear_cache
from vericite.lookup.resolve import SELECTABLE_REASONS, Resolver, lookup_mapping, select_candidate
from vericite.lookup.semantic_scholar import default_client
from vericite.report.check import ReportCheck, load_models, verify_mapping
from vericite.report.extract import ExtractionError, extract_upload
from vericite.report.mapping import map_citations
from vericite.report.schema import NEEDS_REVIEW, ReportMapping

LIMITATIONS = (
    "**Limitations.** VeriCite reads only the cited paper's **abstract** — not the full text, tables or "
    "figures. Its models were trained on **biomedical** claims and may do worse on other topics. The "
    "scores shown are **raw model outputs, not calibrated**: they are not the chance that a claim is true. "
    "Verdicts **can be wrong** — check the evidence yourself before relying on a result.")

PRIVACY = (
    "- Your report is read **in memory** for this browser session. VeriCite does not write it to disk; "
    "closing the tab or uploading another file discards it.\n"
    "- Only DOIs and, for references without a DOI, the extracted paper **title** are sent to Semantic "
    "Scholar. Your sentences never leave this computer.\n"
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

def make_resolver(data_dir: Path, offline: bool, abstracts_json: bytes | None = None) -> Resolver:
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
                    offline=offline)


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


def apply_choices(looked_up: ReportMapping, choices: dict[int, int | None]) -> ReportMapping:
    """choices: reference number -> candidate index, or None to keep it in review."""
    for number, index in sorted(choices.items()):
        if index is not None:
            looked_up = select_candidate(looked_up, number, index)
    return looked_up


# --- step 4: verification ----------------------------------------------------------------------

def load_pipeline(checkpoint_dir: Path, device: str):
    return load_models(checkpoint_dir, device)


def run_verification(looked_up: ReportMapping, pipeline, models, progress=None) -> ReportCheck:
    return verify_mapping(looked_up, pipeline, models, progress)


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
               "evidence_sentence_ids", "evidence_text", "raw_score_SUPPORTS", "raw_score_NEI", "raw_score_CONTRADICTS",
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


MARKDOWN_SPECIAL = set("\\`*_{}[]()<>#+-.!|~$:")


def md(text) -> str:
    """Report and paper text shown as plain text inside Markdown (page and export): every character
    Markdown, HTML or Streamlit's $math$ could interpret is escaped, so no link, image, heading or
    table can be injected by a report (review R4). Whitespace is collapsed to single spaces."""
    return "".join(f"\\{ch}" if ch in MARKDOWN_SPECIAL else ch for ch in " ".join(str(text).split()))


def export_markdown(check: ReportCheck) -> str:
    counts = summary(check)
    lines = [f"# VeriCite results — {md(check.report_filename)}", "",
             f"Checked {check.checked_at} · VeriCite {check.vericite_version} · commit {check.git_commit or 'unknown'}",
             "", LIMITATIONS, "", f"Scores: {check.score_note}.", "",
             "No overall accuracy is computed: counts of verdicts are not a measure of how correct the report is.", "",
             "## Summary", "", "| Result | Count | Meaning |", "|---|---|---|"]
    lines += [f"| {k} | {v} | {RESULTS[k]} |" for k, v in counts["by_result"].items()]
    lines += ["", summary_line(counts) + ".", ""]
    if check.models.available:
        detail = check.models.detail
        lines += [f"Models: {detail.get('selector_checkpoint')} (sha256 {str(detail.get('selector_sha256'))[:12]}…), "
                  f"{detail.get('label_checkpoint')} (sha256 {str(detail.get('label_sha256'))[:12]}…), "
                  f"threshold {detail.get('threshold')}", ""]
    else:
        lines += [f"Models: not available — {md(check.models.detail.get('cause', ''))}", ""]
    lines += ["## Results", ""]
    for row in check.rows:
        label = result_label(row)
        lines += [f"### {row.row_id} — {label}", "", f"- **Sentence:** {md(row.claim_sentence)}"]
        if row.reference_number is not None:
            lines.append(f"- **Citation:** {md(row.citation_marker)} → reference {row.reference_number}: {md(row.bibliography_text)}")
        if row.paper:
            paper = row.paper
            lines.append(f"- **Paper:** {md(paper.get('title') or '(no title)')} ({paper.get('year') or 'year ?'}), "
                         f"DOI {md(paper.get('doi') or '—')}; paper chosen by: {chosen_by(row)}")
            provenance = row.abstract_provenance or {}
            lines.append(f"- **Abstract source:** {md(provenance.get('source') or '—')}, retrieved {md(provenance.get('retrieved_at') or '—')}")
        if row.review_reason or row.verdict_reason:
            lines.append(f"- **Reason:** {md(row.review_reason or row.verdict_reason)}")
        for item in row.evidence:
            lines.append(f"- **Evidence (sentence {item['sentence_id']}):** {md(item['text'])}")
        if row.scores:
            raw = ", ".join(f"{k} {v:.3f}" for k, v in row.scores.items())
            lines.append(f"- **Raw model scores (uncalibrated):** {raw}")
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

