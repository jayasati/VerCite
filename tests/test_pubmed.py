"""PubMed as the second abstract source (D-067): fake HTTP layer only, no network.

The ESearch JSON and EFetch XML below are synthetic, shaped like the real answers observed on
2026-10-27 (TEST_LOG run 140). DOIs use the fake 10.1234 prefix.
"""

import json
import urllib.parse

import pytest

from vericite.lookup.cache import PaperCache, cache_path
from vericite.lookup.http import FAILED, FOUND, NOT_FOUND, HttpResult
from vericite.lookup.pubmed import PubMedClient, parse_article
from vericite.lookup.resolve import ABSTRACT_UNAVAILABLE, CITATION_NOT_FOUND, RESOLVED, Resolver, lookup_mapping, select_candidate
from vericite.report.schema import NEEDS_REVIEW
from tests.test_lookup import FakeClock, FakeTransport, client_with, ok, paper, refs, report_mapping, status

DOI_1 = "10.1234/fake.0001"  # reference 1 of tests/test_lookup.py REPORT
DOI_4 = "10.1234/fake.0004"  # reference 4


def esearch(*pmids) -> HttpResult:
    return ok({"header": {"type": "esearch"}, "esearchresult": {"count": str(len(pmids)), "retmax": str(len(pmids)),
                                                                "retstart": "0", "idlist": list(pmids)}})


def efetch(pmid, doi, title, parts=(("RESULTS", "Drug X lowered the outcome."), ("CONCLUSION", "It worked."))) -> HttpResult:
    abstract = "".join(f'<AbstractText Label="{label}">{text}</AbstractText>' for label, text in parts)
    xml = f"""<?xml version="1.0"?><PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal>
<ArticleTitle>{title}</ArticleTitle><Abstract>{abstract}</Abstract>
<AuthorList><Author><LastName>Smith</LastName><ForeName>Jane</ForeName></Author></AuthorList></Article></MedlineCitation>
<PubmedData><ArticleIdList><ArticleId IdType="pubmed">{pmid}</ArticleId><ArticleId IdType="doi">{doi}</ArticleId></ArticleIdList></PubmedData>
</PubmedArticle></PubmedArticleSet>"""
    return HttpResult(200, {}, xml.encode("utf-8"))


def pubmed_with(routes):
    transport, clock = FakeTransport(routes), FakeClock()
    return PubMedClient(transport=transport, sleep=clock.sleep, clock=clock), transport


def term_part(doi):
    return "esearch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "term": f'"{doi}"[aid]'})


VITAMIN_TITLE = "Vitamin D and fracture risk in older adults"
S2_NO_ABSTRACT = {"/paper/DOI:10.1234/fake.0001": ok(paper("P1", VITAMIN_TITLE, abstract=None, doi="10.1234/FAKE.0001"))}
PUBMED_HAS_IT = {term_part(DOI_1): esearch("111"), "id=111": efetch("111", DOI_1, VITAMIN_TITLE)}


# --- client ------------------------------------------------------------------------------------

def test_paper_for_doi_found_and_abstract_parts_joined_without_labels():
    client, transport = pubmed_with(PUBMED_HAS_IT)
    response = client.paper_for_doi(DOI_1)
    assert response.outcome == FOUND
    record = response.data
    assert (record["pmid"], record["title"], record["year"]) == ("111", VITAMIN_TITLE, 2020)
    assert record["abstract"] == "Drug X lowered the outcome. It worked."
    assert record["abstract_sections"] == ["RESULTS", "CONCLUSION"]
    assert record["externalIds"] == {"DOI": DOI_1, "PubMed": "111"}
    assert record["authors"] == [{"name": "Jane Smith"}]
    search_url, fetch_url = (url for url, _ in transport.calls)
    assert urllib.parse.parse_qs(urllib.parse.urlparse(search_url).query) == \
        {"db": ["pubmed"], "term": [f'"{DOI_1}"[aid]'], "retmode": ["json"], "tool": ["vericite"]}
    assert urllib.parse.parse_qs(urllib.parse.urlparse(fetch_url).query) == \
        {"db": ["pubmed"], "id": ["111"], "retmode": ["xml"], "tool": ["vericite"]}


@pytest.mark.parametrize("ids", [(), ("111", "222")])
def test_no_or_several_records_is_not_found(ids):
    client, transport = pubmed_with({"esearch.fcgi": esearch(*ids)})
    assert client.paper_for_doi(DOI_1).outcome == NOT_FOUND
    assert len(transport.calls) == 1  # never fetches a guess


def test_record_with_another_doi_is_not_accepted():
    client, _ = pubmed_with({"esearch.fcgi": esearch("111"), "efetch.fcgi": efetch("111", "10.1234/other", VITAMIN_TITLE)})
    response = client.paper_for_doi(DOI_1)
    assert (response.outcome, response.detail) == (NOT_FOUND, "record DOI differs")


@pytest.mark.parametrize("routes", [
    {"esearch.fcgi": HttpResult(200, {}, b"<html>not json</html>")},
    {"esearch.fcgi": ok({"esearchresult": {}})},
    {"esearch.fcgi": esearch("111"), "efetch.fcgi": HttpResult(200, {}, b"not xml <")},
    {"esearch.fcgi": esearch("111"), "efetch.fcgi": HttpResult(200, {}, b"<PubmedArticleSet/>")},
])
def test_malformed_answers_are_failures(routes):
    client, _ = pubmed_with(routes)
    response = client.paper_for_doi(DOI_1)
    assert (response.outcome, response.reason) == (FAILED, "malformed_response")


def test_rate_limit_retried_then_failure():
    client, transport = pubmed_with({"esearch.fcgi": status(429)})
    response = client.paper_for_doi(DOI_1)
    assert (response.outcome, response.reason) == (FAILED, "rate_limited") and len(transport.calls) == 4


def test_requests_respect_three_per_second():
    clock = FakeClock()
    client = PubMedClient(transport=FakeTransport(PUBMED_HAS_IT), sleep=clock.sleep, clock=clock)
    client.paper_for_doi(DOI_1)
    assert clock.sleeps == [pytest.approx(0.4)]  # second request waited; documented limit is 3 per second


def test_markup_inside_title_and_abstract_is_kept_as_text():
    xml = efetch("111", DOI_1, "Vitamin D<sub>3</sub> and <i>bone</i>", (("", "Levels of 25(OH)D<sup>2</sup> rose."),))
    import xml.etree.ElementTree as ET
    record = parse_article(ET.fromstring(xml.body))
    assert record["title"] == "Vitamin D3 and bone"
    assert "rose." in record["abstract"] and record["abstract_sections"] == []


# --- resolver ------------------------------------------------------------------------------------

def resolver(s2_routes, pubmed_routes, tmp_path=None):
    client, s2_transport, _ = client_with(s2_routes)
    pubmed, pubmed_transport = pubmed_with(pubmed_routes)
    cache = PaperCache(cache_path(tmp_path)) if tmp_path else None
    return Resolver(client, cache, pubmed=pubmed), s2_transport, pubmed_transport


def test_missing_abstract_is_filled_from_pubmed():
    res, _, _ = resolver(S2_NO_ABSTRACT, PUBMED_HAS_IT)
    resolution = res.resolve(refs(report_mapping())[1])
    assert (resolution.status, resolution.retrieval_status) == (RESOLVED, "resolved")
    assert resolution.abstract_sentences == ("Drug X lowered the outcome.", "It worked.")
    assert resolution.paper["provider"] == "semantic_scholar"  # metadata from Semantic Scholar
    provenance = resolution.provenance
    assert (provenance["provider"], provenance["metadata_provider"], provenance["pmid"], provenance["source"]) == \
        ("pubmed", "semantic_scholar", "111", "pubmed_api")


def test_pubmed_without_the_paper_keeps_abstract_unavailable():
    res, _, _ = resolver(S2_NO_ABSTRACT, {"esearch.fcgi": esearch()})
    resolution = res.resolve(refs(report_mapping())[1])
    assert (resolution.status, resolution.reason) == (ABSTRACT_UNAVAILABLE, "no_abstract_published")
    assert resolution.provenance["pubmed"] == "not_found"


def test_pubmed_record_without_abstract_keeps_abstract_unavailable():
    res, _, _ = resolver(S2_NO_ABSTRACT, {"esearch.fcgi": esearch("111"), "efetch.fcgi": efetch("111", DOI_1, VITAMIN_TITLE, ())})
    resolution = res.resolve(refs(report_mapping())[1])
    assert (resolution.reason, resolution.provenance["pubmed"]) == ("no_abstract_published", "no_abstract")


def test_pubmed_record_with_a_different_title_is_not_used():
    res, _, _ = resolver(S2_NO_ABSTRACT, {"esearch.fcgi": esearch("111"),
                                          "efetch.fcgi": efetch("111", DOI_1, "Graph neural networks for traffic")})
    assert res.resolve(refs(report_mapping())[1]).status == ABSTRACT_UNAVAILABLE


def test_pubmed_failure_while_filling_is_reported_for_retry():
    res, _, _ = resolver(S2_NO_ABSTRACT, {"esearch.fcgi": status(429)})
    resolution = res.resolve(refs(report_mapping())[1])
    assert (resolution.status, resolution.reason, resolution.retrieval_status) == \
        (ABSTRACT_UNAVAILABLE, "rate_limited", "rate_limited")


def test_doi_unknown_to_semantic_scholar_but_in_pubmed_is_resolved():
    res, _, _ = resolver({"/paper/DOI:": status(404)}, PUBMED_HAS_IT)
    resolution = res.resolve(refs(report_mapping())[1])
    assert resolution.status == RESOLVED and resolution.status != CITATION_NOT_FOUND
    assert resolution.paper["provider"] == "pubmed" and resolution.paper["provider_paper_id"] == "PMID:111"
    assert resolution.provenance["provider"] == "pubmed" and resolution.provenance["pmid"] == "111"


def test_not_found_needs_both_sources():
    entry = refs(report_mapping(__import__("tests.test_lookup", fromlist=["REPORT"]).REPORT
                                .replace('"Zinc lozenges and the common cold". ', "")))[4]
    res, _, _ = resolver({"/paper/DOI:": status(404)}, {"esearch.fcgi": esearch()})
    assert (res.resolve(entry).status, res.resolve(entry).reason) == (CITATION_NOT_FOUND, "doi_not_found")
    res, _, _ = resolver({"/paper/DOI:": status(404)}, {"esearch.fcgi": status(503)})
    assert (res.resolve(entry).status, res.resolve(entry).reason) == (ABSTRACT_UNAVAILABLE, "service_error")


def test_semantic_scholar_failure_falls_back_to_pubmed():
    res, _, _ = resolver({"/paper/DOI:": status(429)}, PUBMED_HAS_IT)
    resolution = res.resolve(refs(report_mapping())[1])
    assert resolution.status == RESOLVED and resolution.provenance["provider"] == "pubmed"
    res, _, _ = resolver({"/paper/DOI:": status(429)}, {"esearch.fcgi": esearch()})
    assert res.resolve(refs(report_mapping())[1]).reason == "rate_limited"  # S2's failure is kept, not "not found"


def test_pubmed_paper_that_does_not_match_the_reference_needs_review():
    res, _, _ = resolver({"/paper/DOI:": status(404)},
                         {"esearch.fcgi": esearch("111"), "efetch.fcgi": efetch("111", DOI_1, "Graph neural networks for traffic")})
    resolution = res.resolve(refs(report_mapping())[1])
    assert (resolution.status, resolution.reason, resolution.provenance["provider"]) == (NEEDS_REVIEW, "title_mismatch", "pubmed")


def test_pubmed_not_asked_when_semantic_scholar_has_the_abstract():
    res, _, pubmed_transport = resolver({"/paper/DOI:": ok(paper("P1", VITAMIN_TITLE, doi="10.1234/FAKE.0001"))}, PUBMED_HAS_IT)
    assert res.resolve(refs(report_mapping())[1]).provenance["provider"] == "semantic_scholar"
    assert pubmed_transport.calls == []


def test_offline_sends_nothing_to_pubmed(tmp_path):
    # the cache already knows the paper (without abstract): offline, PubMed must still not be asked
    cache = PaperCache(cache_path(tmp_path))
    cache.put(f"doi:{DOI_1}", "semantic_scholar", paper("P1", VITAMIN_TITLE, abstract=None, doi="10.1234/FAKE.0001"))
    client, _, _ = client_with(S2_NO_ABSTRACT)
    pubmed, pubmed_transport = pubmed_with(PUBMED_HAS_IT)
    resolution = Resolver(client, cache, offline=True, pubmed=pubmed).resolve(refs(report_mapping())[1])
    assert pubmed_transport.calls == []
    assert (resolution.status, resolution.reason) == (ABSTRACT_UNAVAILABLE, "no_abstract_published")


def test_pubmed_answer_is_cached(tmp_path):
    res, _, first = resolver(S2_NO_ABSTRACT, PUBMED_HAS_IT, tmp_path)
    res.resolve(refs(report_mapping())[1])
    assert len(first.calls) == 2
    res2, _, second = resolver(S2_NO_ABSTRACT, PUBMED_HAS_IT, tmp_path)
    resolution = res2.resolve(refs(report_mapping())[1])
    assert second.calls == [] and resolution.provenance["source"] == "cache" and resolution.status == RESOLVED


def test_only_dois_and_pmids_go_to_pubmed():
    s2 = {**S2_NO_ABSTRACT, "/paper/DOI:": status(404), "/paper/search": ok({"total": 0, "data": []})}
    res, _, pubmed_transport = resolver(s2, {**PUBMED_HAS_IT, "esearch.fcgi": esearch()})
    lookup_mapping(report_mapping(), res)
    sent = " ".join(urllib.parse.unquote_plus(url) for url, _ in pubmed_transport.calls)
    for private in ("Vitamin D lowers", "Green tea", "Smith", "Journal of Bones", "fracture risk"):
        assert private not in sent
    assert all(("[aid]" in urllib.parse.unquote_plus(url)) or ("id=" in url) for url, _ in pubmed_transport.calls)


def test_chosen_candidate_without_abstract_is_filled_from_pubmed():
    from tests.test_app import AMBIGUOUS_REPORT
    from vericite.app import logic
    candidate_b = "Aerobic exercise and memory in older adults"
    routes = {"esearch.fcgi": esearch("222"), "efetch.fcgi": efetch("222", "10.1234/fake.0b", candidate_b)}
    s2 = {"/paper/search": ok({"total": 2, "offset": 0, "data": [
        paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("K. Lee",)),
        paper("B", candidate_b, year=2019, authors=("K. Lee",), abstract=None, doi="10.1234/fake.0b")]})}
    res, _, _ = resolver(s2, routes)
    _, mapping, _ = logic.read_upload("amb.md", AMBIGUOUS_REPORT.encode("utf-8"))
    looked_up = logic.run_lookup(mapping, res)
    chosen = select_candidate(looked_up, 1, 1, res)
    row = next(r for r in chosen.rows if r.row_id == "b1-s0-r1")
    assert row.status is None and row.abstract_provenance["provider"] == "pubmed"
    assert row.abstract_provenance["selected_by"] == "user"
    without = select_candidate(looked_up, 1, 1)  # no resolver: behaviour as before
    assert next(r for r in without.rows if r.row_id == "b1-s0-r1").status == ABSTRACT_UNAVAILABLE


def test_glued_pubmed_sentences_are_split_but_numbers_untouched():
    from vericite.lookup.pubmed import unglue_sentences
    assert unglue_sentences("high risk (4%).There is evidence") == "high risk (4%). There is evidence"
    assert unglue_sentences("CI 0.90 to 0.99).In terms") == "CI 0.90 to 0.99). In terms"
    for unchanged in ("risk ratio 1.00, CI 0.95", "in the U.S. and", "e.g. Smith", "p=0.86); however"):
        assert unglue_sentences(unchanged) == unchanged


def test_glued_sentences_in_a_cached_pubmed_abstract_are_split_on_use():
    glued = efetch("111", DOI_1, VITAMIN_TITLE, (("", "First part (4%).Second part starts here."),))
    res, _, _ = resolver(S2_NO_ABSTRACT, {"esearch.fcgi": esearch("111"), "efetch.fcgi": glued})
    # the client already unglues; simulate an older cache entry that still holds the glued text
    res._this_run[f"pubmed:doi:{DOI_1}"] = ("found", {**res.pubmed.paper_for_doi(DOI_1).data,
                                                      "abstract": "First part (4%).Second part starts here."},
                                           "cache", "2026-10-27T00:00:00+00:00", None)
    resolution = res.resolve(refs(report_mapping())[1])
    assert resolution.abstract_sentences == ("First part (4%).", "Second part starts here.")
