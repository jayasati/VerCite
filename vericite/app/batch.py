"""Check every report in a folder (D-070): one model load, one shared lookup, one summary table.

    python -m vericite check-folder <folder> [--offline] [--abstracts f] [--refresh] [--device cpu|cuda]
                                             [--output-dir d]

For each .txt/.md/.docx file (not recursive) it writes <name>_vericite.html/.csv/.md/.json, then
summary.csv and summary.md with one line per report: result counts and what happened to the cited
references (found, not found, wrong paper, no abstract, lookup failed). A DOI cited in several reports
is looked up once (the resolver remembers answers within the run, and the cache across runs).

Counts describe what VeriCite concluded; they are not accuracy. "Not found" means neither Semantic
Scholar nor PubMed knows the DOI or title — a reason to check the reference, not proof of fabrication.
"""

import csv
import io
from pathlib import Path

from vericite.app import logic
from vericite.app.html_export import export_html

SUPPORTED = (".txt", ".md", ".docx")
RESULT_COLUMNS = tuple(label for label in logic.RESULTS if label != "NOT_CHECKED")
REFERENCE_COLUMNS = ("refs_cited", "refs_found_with_abstract", "refs_not_found", "refs_wrong_paper",
                     "refs_need_review", "refs_no_abstract", "refs_lookup_failed")
COLUMNS = ("file", "status", "sentence_reference_pairs", "verified_by_model", *RESULT_COLUMNS,
           "uncited_sentences", "references_in_list", *REFERENCE_COLUMNS)


def report_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith("."))


def output_stem(path: Path) -> str:
    """'a.md' and 'a.txt' in one folder must not overwrite each other's results."""
    return f"{path.stem}_{path.suffix.lower().lstrip('.')}_vericite"


def reference_outcomes(check) -> dict:
    counts = dict.fromkeys(REFERENCE_COLUMNS, 0)
    for resolution in check.resolutions:
        counts["refs_cited"] += 1
        reason = resolution.reason or ""
        if resolution.status == "RESOLVED":
            counts["refs_found_with_abstract"] += 1
        elif resolution.status == "CITATION_NOT_FOUND":
            counts["refs_not_found"] += 1
        elif reason == "title_mismatch":
            counts["refs_wrong_paper"] += 1
        elif resolution.status == "NEEDS_REVIEW":
            counts["refs_need_review"] += 1
        elif reason == "no_abstract_published":
            counts["refs_no_abstract"] += 1
        else:  # rate_limited, network_unavailable, service_error, malformed_response, offline
            counts["refs_lookup_failed"] += 1
    return counts


def summary_row(path: Path, check=None, error: str | None = None) -> dict:
    row = dict.fromkeys(COLUMNS, "")
    row.update(file=path.name, status=f"not checked: {error}" if error else "checked")
    if check is None:
        return row
    counts = logic.summary(check)
    row.update(sentence_reference_pairs=counts["claim_reference_pairs"], verified_by_model=counts["pairs_verified_by_model"],
               uncited_sentences=counts["uncited_sentences"], references_in_list=len(check.references),
               **{label: counts["by_result"].get(label, 0) for label in RESULT_COLUMNS}, **reference_outcomes(check))
    if not check.models.available:
        row["status"] = "checked without models (no verdicts)"
    return row


def totals(rows: list[dict]) -> dict:
    total = {"file": "TOTAL", "status": f"{sum(r['status'].startswith('checked') for r in rows)} of {len(rows)} checked"}
    for column in COLUMNS[2:]:
        total[column] = sum(r[column] for r in rows if isinstance(r[column], int))
    return total


def write_summary(rows: list[dict], output_dir: Path) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    for row in [*rows, totals(rows)]:
        writer.writerow({key: logic.safe_cell(value) for key, value in row.items()})
    (output_dir / "summary.csv").write_bytes(buffer.getvalue().encode("utf-8-sig"))
    shown = ("file", "status", "sentence_reference_pairs", "SUPPORTS", "CONTRADICTS", "NEI", "CITATION_NOT_FOUND",
             "NEEDS_REVIEW", "ABSTRACT_UNAVAILABLE", "refs_not_found", "refs_wrong_paper", "refs_no_abstract")
    lines = ["# VeriCite folder check", "", logic.LIMITATIONS, "",
             "Counts describe what VeriCite concluded; they are **not** accuracy. \"Not found\" means neither Semantic "
             "Scholar nor PubMed knows the DOI or title — check the reference before calling it fabricated.", "",
             "| " + " | ".join(shown) + " |", "|" + "---|" * len(shown)]
    for row in [*rows, totals(rows)]:
        lines.append("| " + " | ".join(logic.md(row[column]) for column in shown) + " |")
    lines += ["", "Full columns, including lookup failures and every status: summary.csv. One HTML report per file "
              "in this folder.", ""]
    (output_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def check_folder(folder: Path, output_dir: Path, resolver, pipeline, models, progress=print, judge=None,
                 judge_scope: str = "all") -> list[dict]:
    """Check each report; one failing file never stops the others. Returns the summary rows."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    files = report_files(folder)
    for number, path in enumerate(files, start=1):
        progress(f"[{number}/{len(files)}] {path.name}")
        try:
            data = path.read_bytes()
        except OSError as error:
            rows.append(summary_row(path, error=f"cannot read ({type(error).__name__})"))
            continue
        document, mapping, error = logic.read_upload(path.name, data)
        if error:
            rows.append(summary_row(path, error=error))
            continue
        check = logic.run_verification(logic.run_lookup(mapping, resolver), pipeline, models)
        if judge is not None:  # D-073: the AI second check, only when asked for
            check = logic.run_ai_judge(check, judge, scope=judge_scope)
        stem = output_stem(path)
        (output_dir / f"{stem}.html").write_text(export_html(check, document), encoding="utf-8")
        (output_dir / f"{stem}.md").write_text(logic.export_markdown(check), encoding="utf-8")
        (output_dir / f"{stem}.csv").write_bytes(logic.export_csv(check))
        (output_dir / f"{stem}.json").write_bytes(logic.export_json(check))
        rows.append(summary_row(path, check))
    write_summary(rows, output_dir)
    return rows
