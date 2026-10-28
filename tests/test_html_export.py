"""One-file HTML export and the highlighted report view (D-070): synthetic fixtures, fake pipeline."""

import re
from html.parser import HTMLParser

from vericite.app import logic
from vericite.app.html_export import export_html, report_view
from vericite.report.check import unavailable_models
from tests.test_app import fixture_check, offline_resolver
from tests.test_check_report import MODELS_OK, REPORT, FakePipeline

VOID = {"meta", "br", "img", "hr", "input", "link"}


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.mismatched, self.ids, self.hrefs, self.tags = [], [], set(), [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a":
            self.hrefs.append(attrs.get("href", ""))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.mismatched.append(tag)


def parsed(page: str) -> Structure:
    structure = Structure()
    structure.feed(page)
    return structure


def document_and_check(text: str | None = None, models=MODELS_OK):
    data = text.encode("utf-8") if text is not None else REPORT.read_bytes()
    document, mapping, _ = logic.read_upload("report.md", data)
    looked_up = logic.run_lookup(mapping, offline_resolver())
    return document, logic.run_verification(looked_up, FakePipeline(), models)


def test_page_is_well_formed_self_contained_and_links_resolve():
    document, check = document_and_check()
    page = export_html(check, document)
    structure = parsed(page)
    assert structure.stack == [] and structure.mismatched == []
    assert page.startswith("<!doctype html>") and '<meta charset="utf-8">' in page
    assert "<script" not in page and " src=" not in page and "<link" not in page  # nothing loaded from outside
    internal = [h for h in structure.hrefs if h.startswith("#")]
    assert internal and all(h[1:] in structure.ids for h in internal)
    external = {h.split("/")[2] for h in structure.hrefs if h.startswith("http")}
    assert external <= {"doi.org", "pubmed.ncbi.nlm.nih.gov", "www.semanticscholar.org"}


def test_every_pair_has_a_card_and_a_glance_row():
    document, check = document_and_check()
    page = export_html(check, document)
    pairs, uncited, numbers = logic.report_pairs(check)
    for number in numbers.values():
        assert f'id="pair-{number}"' in page and f'href="#pair-{number}"' in page
    assert page.count('<article class="card') == len(pairs) == 8
    assert all(f"<li>{row.claim_sentence}</li>" in page for row in uncited)
    for label in ("SUPPORTS", "CONTRADICTS", "NEI", "ABSTRACT_UNAVAILABLE", "NEEDS_REVIEW"):
        assert f">{label}</span>" in page  # results are words, not only colours


def test_highlighting_keeps_the_report_text_exactly():
    document, check = document_and_check()
    for block, shown in zip(document.blocks, logic.highlighted_blocks(document, check)):
        assert "".join(piece["text"] for piece in shown["pieces"]) == block.normalized_text
    pieces = [p for b in logic.highlighted_blocks(document, check) for p in b["pieces"] if p["result"]]
    two_citations = next(p for p in pieces if p["text"].startswith("Drug X was tested"))
    assert two_citations["numbers"] == [3, 4]  # one sentence, two papers, two rows
    assert two_citations["result"] == "NEI"
    uncited = next(p for p in pieces if p["text"].startswith("Regular exercise"))
    assert (uncited["result"], uncited["numbers"]) == ("UNCITED", [])


def test_most_serious_result_colours_a_shared_sentence():
    text = ("Drug X lowered systolic blood pressure in adults [1, 4].\n\n## References\n\n"
            "1. Doe, J. (2020). \"A synthetic randomised trial of Drug X in adults\". https://doi.org/10.1234/fake.1101\n"
            "4. Moe, C. (2018). \"Drug X and migraine: a synthetic note\". https://doi.org/10.1234/fake.1104\n")
    document, check = document_and_check(text)
    piece = next(p for b in logic.highlighted_blocks(document, check) for p in b["pieces"] if p["result"])
    assert piece["result"] == "ABSTRACT_UNAVAILABLE"  # SUPPORTS for [1], not checked for [4]: show the problem


INJECTION = '<script>alert(1)</script> <img src="http://example.invalid/x.png"> [a](http://example.invalid) " onmouseover="x'


def test_report_text_cannot_inject_html():
    text = (f"{INJECTION} Drug X lowered systolic blood pressure in adults [1].\n\n## References\n\n"
            "1. Doe, J. (2020). \"A synthetic randomised trial of Drug X in adults\" <b>x</b>. https://doi.org/10.1234/fake.1101\n")
    document, check = document_and_check(text)
    page = export_html(check, document)
    structure = parsed(page)
    assert "script" not in structure.tags and "img" not in structure.tags and "b" not in structure.tags
    assert "example.invalid" not in " ".join(structure.hrefs)
    assert "&lt;script&gt;" in page and 'onmouseover="x' not in page
    assert structure.stack == [] and structure.mismatched == []


def test_without_document_or_models():
    _, check = document_and_check(models=unavailable_models("synthetic: no checkpoints"))
    page = export_html(check)
    assert 'id="report"' not in page and "VERIFICATION_ERROR" in page and "no checkpoints" in page
    assert "No calibration applied" in page and parsed(page).stack == []


def test_report_view_alone_for_the_app():
    document, check = document_and_check()
    view = report_view(document, check)
    assert view.count('class="hl ') == 7 and view.count('class="uncited"') == 1
    assert re.search(r'class="hl r-bad" href="#pair-2"[^>]*>Drug X raised', view)
