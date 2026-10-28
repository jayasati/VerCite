"""VeriCite local app (Phase 12, D-061). Start with `python -m vericite app`.

A thin page: every decision is made in vericite/app/logic.py and the Phase 8-11 code. One
workflow, top to bottom: upload -> preview -> find papers (+ choose candidates) -> verify ->
results -> download.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:  # `streamlit run` puts only this file's folder on the path
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from vericite.app import html_export, logic  # noqa: E402
from vericite.config import load_settings  # noqa: E402
from vericite.report.check import default_device  # noqa: E402

SETTINGS = load_settings()
KEEP_IN_REVIEW = "Keep for review (do not verify)"  # radio value None


class ModelsUnavailable(Exception):
    def __init__(self, models):
        super().__init__(models.detail.get("cause", ""))
        self.models = models


@st.cache_resource(show_spinner=False)
def cached_models(device: str):
    """Loaded once per app run and device; failures are not cached, so a fix is picked up."""
    pipeline, models = logic.load_pipeline(SETTINGS.checkpoint_dir, device)
    if not models.available:
        raise ModelsUnavailable(models)
    return pipeline, models


def reset_after(stage: str) -> None:
    order = ["document", "mapping", "upload_error", "looked_up", "resolver", "check"]
    for key in order[order.index(stage):]:
        st.session_state.pop(key, None)


def sidebar() -> dict:
    with st.sidebar:
        st.header("Settings")
        offline = st.checkbox("Offline (no network: cache and abstracts file only)", key="offline")
        abstracts = st.file_uploader("Optional abstracts file (JSON keyed by DOI)", type=["json"], key="abstracts")
        device = st.radio("Run the models on", ["auto", "cpu", "cuda"], horizontal=True, key="device")
        st.header("Your data")
        st.markdown(logic.PRIVACY.format(cache=logic.display_cache_path(SETTINGS.data_dir, REPO_ROOT)))
        if st.button("Clear paper cache", key="clear_cache"):
            deleted = logic.clear_paper_cache(SETTINGS.data_dir)
            st.success("Paper cache deleted." if deleted else "There was no paper cache to delete.")
    return {"offline": offline, "abstracts": abstracts.getvalue() if abstracts else None,
            "device": default_device() if device == "auto" else device,
            "ai_scope": logic.ai_check_scope()}  # D-074: from .env only; the key is never asked for or shown here


def step_upload() -> None:
    st.subheader("1 · Upload a report")
    uploaded = st.file_uploader("Report file (.txt, .md or .docx; PDF is not supported)",
                                type=["txt", "md", "docx", "pdf"], key="report")
    if uploaded is None:
        reset_after("document")
        st.session_state.pop("upload_marker", None)
        return
    marker = uploaded.file_id  # new for every upload, even of a same-named, same-sized file (review R2)
    if st.session_state.get("upload_marker") != marker:
        reset_after("document")
        st.session_state.upload_marker = marker
        document, mapping, error = logic.read_upload(uploaded.name, uploaded.getvalue())
        st.session_state.update(document=document, mapping=mapping, upload_error=error)
    if st.session_state.get("upload_error"):
        st.error(f"This file cannot be checked: {st.session_state.upload_error}")


def step_preview(mapping, document) -> None:
    st.subheader("2 · What VeriCite found in the report")
    counts = mapping.counts()
    st.write(f"{len(document.blocks)} text blocks · {counts['references']} references · "
             f"{counts['mapped_pairs']} cited sentence–reference pairs · {counts['needs_review']} need review · "
             f"{counts['uncited_sentences']} uncited sentences")
    for warning in [*mapping.extraction_warnings, *(f"{w.code}: {w.detail}" for w in mapping.warnings)]:
        st.warning(logic.md(warning))
    text_tab, refs_tab, cites_tab = st.tabs(["Extracted text", "References", "Citations"])
    text_tab.dataframe(logic.text_preview(document), hide_index=True, width="stretch")
    refs_tab.dataframe(logic.references_table(mapping), hide_index=True, width="stretch")
    cites_tab.dataframe(logic.citations_table(mapping), hide_index=True, width="stretch")


def step_lookup(mapping, settings: dict) -> None:
    st.subheader("3 · Find the cited papers")
    st.caption("Sends only DOIs and extracted titles to Semantic Scholar, and DOIs to PubMed for missing "
               "abstracts; results are cached.")
    if st.button("Find papers" if "looked_up" not in st.session_state else "Look up again", key="lookup"):
        reset_after("looked_up")
        try:
            resolver = logic.make_resolver(SETTINGS.data_dir, settings["offline"], settings["abstracts"])
        except ValueError as error:
            st.error(str(error))
            return
        with st.status("Looking up papers (about 1 second per paper online)…") as status:
            st.session_state.looked_up = logic.run_lookup(mapping, resolver)
            st.session_state.resolver = resolver  # reused if the user picks a candidate without an abstract
            status.update(label="Paper lookup finished", state="complete")
    looked_up = st.session_state.get("looked_up")
    if looked_up is None:
        return
    st.dataframe(logic.lookup_table(looked_up), hide_index=True, width="stretch")
    failures = logic.lookup_failures(looked_up)
    if failures:
        st.warning("Could not reach the paper service for: " + ", ".join(failures) +
                   ". These are not 'not found' — press **Look up again** later (found papers are cached).")
    items = logic.review_items(looked_up)
    if items:
        st.markdown("**Choose the right paper** (optional). Only a paper you choose is verified; the result "
                    "is marked as your choice.")
    for item in items:
        labels = [logic.md(label) for label in item["candidates"]]
        st.radio(f"\\[{item['reference_number']}\\] {logic.md(item['as_written'])} — reason: {item['reason']}",
                 [None, *range(len(labels))], key=f"choice_{item['reference_number']}",
                 format_func=lambda i, labels=labels: KEEP_IN_REVIEW if i is None else labels[i],
                 on_change=forget_results)


def forget_results() -> None:
    """A changed paper choice makes earlier verdicts stale (review R6): drop them until Verify is pressed."""
    st.session_state.pop("check", None)


def current_choices(looked_up) -> dict:
    """reference number -> chosen candidate index, or None (kept in review)."""
    return {item["reference_number"]: st.session_state.get(f"choice_{item['reference_number']}")
            for item in logic.review_items(looked_up)}


def step_verify(looked_up, settings: dict) -> None:
    st.subheader("4 · Verify")
    if not st.button("Verify the cited sentences", key="verify"):
        return
    chosen = logic.apply_choices(looked_up, current_choices(looked_up), st.session_state.get("resolver"))
    with st.status(f"Loading the models on {settings['device']} (first time 15–30 s)…") as status:
        try:
            pipeline, models = cached_models(settings["device"])
        except ModelsUnavailable as error:
            pipeline, models = None, error.models
            st.error(f"The models could not be loaded, so no verdicts were produced: {logic.md(models.detail.get('cause'))}. "
                     "Mapping and lookup results are kept below.")
        bar = st.progress(0.0, text="Verifying…")
        progress = lambda done, total: bar.progress(min(done / max(total, 1), 1.0), text=f"Verified {done} pair(s)")
        st.session_state.check = logic.run_verification(chosen, pipeline, models, progress)
        status.update(label="Verification finished" if models.available else "Finished without models",
                      state="complete" if models.available else "error")
    # D-074: after the model, the AI second check runs automatically (key and setting from .env only);
    # the results below are shown once both steps are finished.
    if settings["ai_scope"] != "off" and models.available and not settings["offline"]:
        judge = logic.make_judge()
        if judge is not None:
            with st.status("Second check of the verdicts…") as status:
                bar = st.progress(0.0, text="Checking…")
                st.session_state.check = logic.run_ai_judge(
                    st.session_state.check, judge,
                    lambda done, total: bar.progress(min(done / max(total, 1), 1.0), text=f"Checked {done} of {total}"),
                    scope=settings["ai_scope"])
                status.update(label="Verification finished", state="complete")


def step_results(check) -> None:
    st.subheader("5 · Results")
    counts = logic.summary(check)
    st.write(logic.summary_line(counts) + ". Counts are not an accuracy score for the report.")
    st.caption(logic.calibration_note(check.calibration))
    if check.ai_judge:
        st.caption(logic.judge_note(check))
    columns = st.columns(max(len(counts["by_result"]), 1))
    for column, (label, number) in zip(columns, counts["by_result"].items()):
        column.metric(label, number, help=logic.RESULTS[label])
    document = st.session_state.get("document")
    if document is not None:
        with st.expander("The report, with results highlighted", expanded=True):
            # escaped by html_export, then sanitised again by st.html (DOMPurify, no JavaScript)
            st.html(f"<style>{html_export.CSS}</style>" + html_export.report_view(document, check))
    present = list(counts["by_result"])
    shown = st.multiselect("Show results", present, default=present, key="filter")
    table = logic.results_table(check, shown)
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Open a row below to see the cited paper, the abstract's source, the evidence and the raw scores. "
               "The number before each row matches the small number in the highlighted report.")
    _, _, numbers = logic.report_pairs(check)
    for item in table:
        number = numbers.get(item["row"])
        if number:
            st.html(f'<span id="pair-{number}"></span>')  # target of the highlighted sentence's link
        prefix = f"{number} · " if number else ""
        with st.expander(f"{prefix}{item['result']} · {logic.md(item['sentence'][:90])}"):
            show_details(logic.row_details(check, item["row"]))


def show_details(details: dict) -> None:
    """Report, reference and paper text always goes through logic.md(): shown as text, never as
    Markdown a report could abuse (links, remote images, math; review R4)."""
    md = logic.md
    row = details["row"]
    shown = logic.confidence_text(row)
    st.markdown(f"**{details['result']}**" + (f" · confidence **{shown}** (calibrated)" if shown else "")
                + f" — {details['meaning']}")
    st.markdown(f"**Sentence:** {md(row.claim_sentence)}")
    if row.reference_number is not None:
        st.markdown(f"**Citation** {md(row.citation_marker)} → reference {row.reference_number}: "
                    f"{md(details['bibliography'])}")
    if details["paper"]:
        paper = details["paper"]
        links = logic.paper_links(row)  # built from identifiers, never from report URLs
        st.markdown(f"**Paper found:** {md(paper.get('title') or '(no title)')} ({paper.get('year') or 'year unknown'})"
                    + (" · " + " · ".join(links) if links else ""))
    if details["provenance"] and details["provenance"].get("sentence_count"):
        st.caption(f"Abstract from: {md(logic.source_text(row))}")
    explanation = logic.reason_text(row.review_reason or row.verdict_reason)
    if explanation:
        st.markdown(f"**{'Note' if row.verdict else 'Why not checked'}:** {md(explanation)}")
    if logic.warning_text(row):
        st.warning(logic.warning_text(row), icon="⚠️")
    if logic.verdict_reliability_note(row):
        st.caption(logic.verdict_reliability_note(row))
    if logic.judge_text(row):
        st.info(logic.judge_text(row))
        for quote in (row.ai_judgement or {}).get("quotes") or []:
            st.markdown(f"> AI quote: {md(quote)}")
    if details["candidates"]:
        st.markdown("**Candidates found:**\n" + "\n".join(f"- {md(logic.candidate_label(c))}" for c in details["candidates"]))
    if row.verdict:
        if row.evidence:
            st.markdown("**Evidence sentences selected by the model:**")
            for item in row.evidence:
                st.markdown(f"> ({item['sentence_id']}) {md(item['text'])}")
        if row.scores:
            st.markdown("**Raw model scores — not calibrated** (the confidence above is the calibrated one):")
            st.dataframe([{k: round(v, 4) for k, v in row.scores.items()}], hide_index=True)
    if details["abstract_sentences"] and row.paper:
        evidence_ids = {item["sentence_id"] for item in row.evidence}
        st.markdown("**Abstract** (evidence in bold):\n\n" + " ".join(
            f"**{md(s)}**" if i in evidence_ids else md(s) for i, s in enumerate(details["abstract_sentences"])))


def step_download(check) -> None:
    st.subheader("6 · Download")
    stem = Path(check.report_filename).stem
    first, left, middle, right = st.columns(4)
    first.download_button("Report (HTML, one file)", html_export.export_html(check, st.session_state.get("document")).encode("utf-8"),
                          f"{stem}_vericite.html", "text/html", key="dl_html")
    left.download_button("CSV (one row per pair)", logic.export_csv(check), f"{stem}_vericite.csv", "text/csv", key="dl_csv")
    middle.download_button("Readable summary (Markdown)", logic.export_markdown(check).encode("utf-8"),
                           f"{stem}_vericite.md", "text/markdown", key="dl_md")
    right.download_button("Full result (JSON)", logic.export_json(check), f"{stem}_vericite.json", "application/json",
                          key="dl_json")


def main() -> None:
    st.set_page_config(page_title="VeriCite", layout="wide")
    st.title("VeriCite — do the cited abstracts support the report?")
    st.info(logic.LIMITATIONS)
    settings = sidebar()
    step_upload()
    mapping, document = st.session_state.get("mapping"), st.session_state.get("document")
    if mapping is None:
        return
    step_preview(mapping, document)
    step_lookup(mapping, settings)
    looked_up = st.session_state.get("looked_up")
    if looked_up is None:
        return
    step_verify(looked_up, settings)
    check = st.session_state.get("check")
    if check is not None:
        step_results(check)
        step_download(check)


main()
