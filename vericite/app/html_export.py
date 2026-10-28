"""One self-contained HTML file per report check (D-070): readable in any browser, easy to send.

No scripts and no external resources (fonts, images, CSS). Every piece of report, reference and
paper text is HTML-escaped; every link is built by VeriCite from an identifier (DOI, PMID,
Semantic Scholar id), never copied from the report. Light and dark colour schemes; results are
always written as words, never shown by colour alone.
"""

import html
import re

from vericite.app import logic
from vericite.report.check import ReportCheck

RESULT_CLASS = {
    "SUPPORTS": "ok", "CONTRADICTS": "bad", "NEI": "nei", "CITATION_NOT_FOUND": "review", "NEEDS_REVIEW": "review",
    "UNSUPPORTED_CITATION_STYLE": "review", "ABSTRACT_UNAVAILABLE": "none", "VERIFICATION_ERROR": "none",
    "UNCITED": "uncited", "NOT_CHECKED": "none",
}

CSS = """
:root{--bg:#fcfcfb;--card:#ffffff;--ink:#16161a;--ink2:#55545c;--line:#e2e1dc;--link:#1f5fbf;
--ok-bg:#e2f3e8;--ok:#166235;--bad-bg:#fbe3e0;--bad:#a1221a;--nei-bg:#fbf0d5;--nei:#7d5300;
--review-bg:#eee6fa;--review:#5a2a9c;--none-bg:#ecebe7;--none:#4a4a46}
@media (prefers-color-scheme:dark){:root{--bg:#141417;--card:#1c1c20;--ink:#ececf0;--ink2:#a9a8b2;--line:#34343a;
--link:#7fb0ff;--ok-bg:#163b25;--ok:#8fdcaa;--bad-bg:#4a1d1a;--bad:#ffaca4;--nei-bg:#3d3112;--nei:#f3cf7c;
--review-bg:#33244b;--review:#d4b8ff;--none-bg:#2b2b30;--none:#c9c8cf}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:920px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.6rem;margin:0 0 4px}h2{font-size:1.25rem;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:1.02rem;margin:0 0 10px}
a{color:var(--link)}
.meta,.small{color:var(--ink2);font-size:.88rem}
.limits{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--nei);padding:12px 16px;margin:16px 0;border-radius:6px}
table{border-collapse:collapse;width:100%;font-size:.93rem}
th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--ink2);font-weight:600}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:.78rem;font-weight:700;letter-spacing:.02em;white-space:nowrap}
.r-ok .badge,.badge.r-ok{background:var(--ok-bg);color:var(--ok)}.r-bad .badge,.badge.r-bad{background:var(--bad-bg);color:var(--bad)}
.r-nei .badge,.badge.r-nei{background:var(--nei-bg);color:var(--nei)}.r-review .badge,.badge.r-review{background:var(--review-bg);color:var(--review)}
.r-none .badge,.badge.r-none{background:var(--none-bg);color:var(--none)}.badge.r-uncited{background:transparent;color:var(--ink2);border:1px dashed var(--line)}
.report{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:8px 20px}
.report p{margin:12px 0}.report h3{margin:16px 0 4px}
a.hl{color:inherit;text-decoration:none;border-radius:3px;padding:1px 2px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
a.hl.r-ok{background:var(--ok-bg)}a.hl.r-bad{background:var(--bad-bg)}a.hl.r-nei{background:var(--nei-bg)}
a.hl.r-review{background:var(--review-bg)}a.hl.r-none{background:var(--none-bg)}
a.hl sup{font-weight:700;color:var(--ink2);margin-left:2px}
a.hl:hover,a.hl:focus{outline:2px solid var(--link)}
.uncited{text-decoration:underline dotted var(--ink2);text-underline-offset:3px}
.legend{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--none);border-radius:6px;padding:14px 18px;margin:14px 0}
.card.r-ok{border-left-color:var(--ok)}.card.r-bad{border-left-color:var(--bad)}.card.r-nei{border-left-color:var(--nei)}
.card.r-review{border-left-color:var(--review)}
.card:target{outline:3px solid var(--link)}
blockquote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--line);color:var(--ink)}
blockquote.claim{font-size:1.02rem;border-left-color:var(--ink2)}
.evidence blockquote{background:var(--bg)}
.evidence .n{color:var(--ink2);font-weight:700;margin-right:4px}
.scores{color:var(--ink2);font-size:.86rem}
.warn{background:var(--nei-bg);color:var(--nei);padding:8px 12px;border-radius:6px}
.judge{border:1px dashed var(--line);border-radius:6px;padding:4px 12px;margin:8px 0}
ul.uncited-list li{margin:4px 0;color:var(--ink2)}
@media print{a.hl{outline:none}.card{break-inside:avoid}}
"""


def esc(text) -> str:
    return html.escape(" ".join(str(text or "").split()), quote=True)


def bold_markdown(text: str) -> str:
    """Our own constants use **bold**; turn it into <strong> after escaping."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text, quote=False))


def badge(label: str) -> str:
    return f'<span class="badge r-{RESULT_CLASS.get(label, "none")}">{esc(label)}</span>'


def links_html(row) -> str:
    return " · ".join(f'<a href="{html.escape(url, quote=True)}" rel="noopener noreferrer">{esc(name)}</a>'
                      for name, url in logic.paper_link_targets(row))


def report_view(document, check: ReportCheck) -> str:
    parts = []
    for block in logic.highlighted_blocks(document, check):
        pieces = []
        for piece in block["pieces"]:
            text = esc(piece["text"])
            label = piece["result"]
            if label is None:
                pieces.append(text)
            elif label == "UNCITED":
                pieces.append(f'<span class="uncited" title="No citation — not checked">{text}</span>')
            else:
                numbers = piece["numbers"]
                target = f"#pair-{numbers[0]}" if numbers else "#"
                sup = ",".join(str(n) for n in numbers)
                pieces.append(f'<a class="hl r-{RESULT_CLASS.get(label, "none")}" href="{target}" '
                              f'title="{esc(label)} — click for the evidence">{text}<sup>{sup}</sup></a>')
        tag = "h3" if block["kind"] == "heading" else "p"
        parts.append(f"<{tag}>{''.join(pieces)}</{tag}>")
    legend = "".join(badge(label) for label in ("SUPPORTS", "CONTRADICTS", "NEI", "NEEDS_REVIEW", "ABSTRACT_UNAVAILABLE"))
    return (f'<h2 id="report">The report, with results</h2><div class="legend">{legend}'
            f'{badge("UNCITED")}</div><p class="small">Each cited sentence is coloured by its result; the small '
            f'number is its row below — click the sentence to jump to its evidence. Dotted underline = no citation.</p>'
            f'<div class="report">{"".join(parts)}</div>')


def pair_card(number: int, row) -> str:
    label = logic.result_label(row)
    out = [f'<article class="card r-{RESULT_CLASS.get(label, "none")}" id="pair-{number}">',
           f'<h3>{badge(label)} {number}. {esc(logic.RESULT_HEADINGS.get(label, label))} — citation '
           f'{esc(row.citation_marker or "—")}</h3>',
           f'<blockquote class="claim">{esc(row.claim_sentence)}</blockquote>']
    if row.reference_number is not None:
        out.append(f"<p><strong>Cited reference {row.reference_number}:</strong> {esc(row.bibliography_text)}</p>")
    if row.paper:
        paper = row.paper
        links = links_html(row)
        out.append(f"<p><strong>Paper found:</strong> {esc(paper.get('title') or '(no title)')} "
                   f"({esc(paper.get('year') or 'year unknown')})" + (f" · {links}" if links else "") + "</p>")
        if row.abstract_provenance and row.abstract_provenance.get("sentence_count"):
            out.append(f"<p><strong>Abstract from:</strong> {esc(logic.source_text(row))}</p>")
    explanation = logic.reason_text(row.review_reason or row.verdict_reason)
    if row.verdict:
        shown = logic.confidence_text(row)
        out.append(f"<p><strong>Verdict: {esc(row.verdict)}</strong>"
                   + (f" · confidence <strong>{esc(shown)}</strong> (calibrated)" if shown else "")
                   + (f" — {esc(explanation)}" if explanation else "") + "</p>")
        if logic.warning_text(row):
            out.append(f'<p class="warn"><strong>⚠ {esc(logic.warning_text(row))}</strong></p>')
        if logic.verdict_reliability_note(row):
            out.append(f'<p class="small">{esc(logic.verdict_reliability_note(row))}</p>')
        if logic.judge_text(row):
            quotes = "".join(f"<blockquote>AI quote: {esc(q)}</blockquote>" for q in (row.ai_judgement or {}).get("quotes") or [])
            out.append(f'<div class="judge"><p><strong>{esc(logic.judge_text(row))}</strong></p>{quotes}</div>')
    elif explanation:
        out.append(f"<p><strong>Why not checked:</strong> {esc(explanation)}</p>")
    if row.evidence:
        quotes = "".join(f'<blockquote><span class="n">({item["sentence_id"]})</span>{esc(item["text"])}</blockquote>'
                         for item in row.evidence)
        out.append(f'<div class="evidence"><p class="small">Evidence the model selected from the abstract:</p>{quotes}</div>')
    if row.scores:
        raw = " · ".join(f"{esc(k)} {v:.2f}" for k, v in row.scores.items())
        out.append(f'<p class="scores">Raw model scores (not calibrated): {raw}</p>')
    out.append("</article>")
    return "".join(out)


def export_html(check: ReportCheck, document=None) -> str:
    """The full page. With the extracted document, the report itself is shown with highlights."""
    counts = logic.summary(check)
    pairs, uncited, numbers = logic.report_pairs(check)
    glance = "".join(
        f'<tr><td><a href="#pair-{numbers[r.row_id]}">{numbers[r.row_id]}</a></td>'
        f"<td>{esc(r.claim_text_for_model or r.claim_sentence)}</td><td>{esc(r.citation_marker or '—')}</td>"
        f"<td>{badge(logic.result_label(r))}{(' ' + esc(logic.confidence_text(r))) if logic.confidence_text(r) else ''}"
        f"{' ⚠ likely misread' if r.consistency_warning else ''}</td></tr>"
        for r in pairs)
    attention = [r for label in logic.ATTENTION_ORDER for r in pairs if logic.result_label(r) == label]
    attention.sort(key=lambda r: not logic.needs_attention(r))  # likely misreads first
    supported = [r for r in pairs if logic.result_label(r) == "SUPPORTS"]
    sections = []
    if attention:
        sections.append('<h2 id="attention">Check these first</h2><p class="small">Contradicted, unclear or unchecked '
                        "citations, most serious first.</p>" + "".join(pair_card(numbers[r.row_id], r) for r in attention))
    if supported:
        sections.append('<h2 id="supported">Supported by the cited abstract</h2><p class="small">The model found '
                        "supporting evidence. It can still be wrong — read the evidence.</p>"
                        + "".join(pair_card(numbers[r.row_id], r) for r in supported))
    if uncited:
        sections.append('<h2 id="uncited">Sentences without a citation (not checked)</h2><ul class="uncited-list">'
                        + "".join(f"<li>{esc(r.claim_sentence)}</li>" for r in uncited) + "</ul>")
    detail = check.models.detail
    models = (f"{esc(detail.get('selector_checkpoint'))} (sha256 {esc(str(detail.get('selector_sha256'))[:12])}…) and "
              f"{esc(detail.get('label_checkpoint'))} (sha256 {esc(str(detail.get('label_sha256'))[:12])}…), evidence "
              f"threshold {esc(detail.get('threshold'))}" if check.models.available
              else f"not available — {esc(detail.get('cause', ''))}")
    about = (f'<h2 id="about">About this check</h2><ul><li>{esc(logic.calibration_note(check.calibration))}</li>'
             f"<li>{esc(logic.judge_note(check))}</li>"
             f"<li>Raw scores: {esc(check.score_note)}.</li>"
             "<li>Each sentence is compared only with the abstract of the paper it cites; a sentence citing two papers "
             f"is checked twice, once per paper.</li><li>Models: {models}.</li></ul>")
    title = f"VeriCite check of “{check.report_filename}”"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title>'
            f"<style>{CSS}</style></head><body><main>"
            f"<header><h1>{esc(title)}</h1><p class=\"meta\">Checked {esc(check.checked_at[:16].replace('T', ' '))} UTC · "
            f"VeriCite {esc(check.vericite_version)} · code {esc(check.git_commit or 'unknown')}</p></header>"
            f'<aside class="limits">{bold_markdown(logic.LIMITATIONS)}</aside>'
            f'<h2 id="glance">At a glance</h2><p>{esc(logic.summary_line(counts))}.</p>'
            f'<p class="small">These counts describe what the model concluded; they are <strong>not</strong> a score for '
            f"how correct the report is.</p>"
            f"<table><thead><tr><th>#</th><th>Sentence</th><th>Cited</th><th>Result</th></tr></thead><tbody>{glance}</tbody></table>"
            + (report_view(document, check) if document is not None else "")
            + "".join(sections) + about + "</main></body></html>")
