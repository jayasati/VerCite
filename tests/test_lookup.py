"""Paper lookup and abstract retrieval (Phase 10): mocked transport, no network, no models.

Every Semantic Scholar answer here is a hand-written synthetic fixture shaped like the documented
responses (D-056); DOIs use the fake 10.1234 prefix. The optional live test at the bottom is
skipped unless VERICITE_LIVE_TESTS=1.
"""

import json
import os
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from vericite.lookup.cache import MAX_AGE_DAYS, PaperCache, cache_path, clear_cache
from vericite.lookup.matching import decide_title_match, doi_paper_matches_reference, normalize_title, title_similarity
from vericite.lookup.resolve import (ABSTRACT_UNAVAILABLE, CITATION_NOT_FOUND, RESOLVED, Resolver, lookup_mapping)
from vericite.lookup.semantic_scholar import (FAILED, FOUND, MAX_ATTEMPTS, NOT_FOUND, HttpResult,
                                              SemanticScholarClient)
from vericite.report.extract import extract_upload
from vericite.report.mapping import map_citations
from vericite.report.schema import NEEDS_REVIEW, UNCITED

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "test-key-must-never-appear-0123456789"

REPORT = """# Synthetic report

Vitamin D lowers the risk of fractures [1]. Aerobic exercise improves memory [2]. Coffee is fine [3].
Green tea is popular. Zinc shortens colds [4].

## References

1. Smith, J. (2020). "Vitamin D and fracture risk in older adults". Journal of Bones. https://doi.org/10.1234/FAKE.0001
2. Lee, K. (2019). "Aerobic exercise and memory in adults". Brain Journal.
3. Ng T. Coffee notes.
4. Patel, R. (2017). "Zinc lozenges and the common cold". doi:10.1234/fake.0004
"""


def paper(pid, title, abstract="First sentence of the abstract. Second sentence.", year=2020, doi=None,
          authors=("J. Smith",)):
    return {"paperId": pid, "title": title, "abstract": abstract, "year": year,
            "authors": [{"authorId": None, "name": a} for a in authors],
            "externalIds": {"DOI": doi} if doi else {}, "url": f"https://www.semanticscholar.org/paper/{pid}"}


def ok(body) -> HttpResult:
    return HttpResult(200, {}, json.dumps(body).encode("utf-8"))


def status(code, headers=None) -> HttpResult:
    return HttpResult(code, headers or {}, b'{"error": "synthetic"}')


class FakeTransport:
    """Answers by matching the request URL; a list answer is consumed one item per call."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers)))
        for needle, answer in self.routes.items():
            if needle in url:
                if isinstance(answer, list):
                    answer = answer.pop(0) if len(answer) > 1 else answer[0]
                if isinstance(answer, BaseException):
                    raise answer
                return answer
        raise AssertionError(f"unexpected request {url}")


class FakeClock:
    """Monotonic time that moves only when the client sleeps (or a test advances it)."""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def client_with(routes, api_key=None):
    transport = FakeTransport(routes)
    clock = FakeClock()
    client = SemanticScholarClient(api_key=api_key, transport=transport, sleep=clock.sleep, clock=clock)
    return client, transport, clock.sleeps


def doi_url_part(doi):
    return "/paper/DOI:" + doi


def search_part(title):
    return "/paper/search?" + urllib.parse.urlencode({"query": title})


def report_mapping(text=REPORT):
    return map_citations(extract_upload("report.md", text.encode("utf-8")))


def refs(mapping):
    return {e.number: e for e in mapping.references}


ROUTES_ALL_GOOD = {
    doi_url_part("10.1234/fake.0001"): ok(paper("P1", "Vitamin D and fracture risk in older adults", doi="10.1234/FAKE.0001")),
    search_part("Aerobic exercise and memory in adults"): ok({"total": 1, "offset": 0, "data": [
        paper("P2", "Aerobic Exercise and Memory in Adults", year=2019, authors=("K. Lee",))]}),
    doi_url_part("10.1234/fake.0004"): ok(paper("P4", "Zinc lozenges and the common cold", year=2017,
                                               doi="10.1234/fake.0004", authors=("R. Patel",))),
}


# --- client: documented responses, failures kept apart from "not found" -------------------

def test_exact_doi_match():
    client, transport, _ = client_with(ROUTES_ALL_GOOD)
    response = client.get_by_doi("10.1234/fake.0001")
    assert response.outcome == FOUND and response.data["paperId"] == "P1"
    url = transport.calls[0][0]
    assert url.startswith("https://api.semanticscholar.org/graph/v1/paper/DOI:10.1234/fake.0001?fields=")


def test_unknown_doi_is_not_found_not_a_failure():
    client, _, _ = client_with({"/paper/DOI:": status(404)})
    assert client.get_by_doi("10.1234/fake.9999").outcome == NOT_FOUND


def test_timeout_is_retried_then_reported_as_network_failure():
    client, transport, sleeps = client_with({"/paper/DOI:": TimeoutError("synthetic timeout")})
    response = client.get_by_doi("10.1234/fake.0001")
    assert (response.outcome, response.reason, response.attempts) == (FAILED, "network_unavailable", MAX_ATTEMPTS)
    assert len(transport.calls) == MAX_ATTEMPTS
    assert sleeps == [2.0, 4.0, 8.0]  # exponential back-off between attempts


def test_rate_limit_honours_retry_after_and_recovers():
    good = ok(paper("P1", "Vitamin D and fracture risk in older adults"))
    client, transport, sleeps = client_with({"/paper/DOI:": [status(429, {"Retry-After": "3"}), good]})
    response = client.get_by_doi("10.1234/fake.0001")
    assert response.outcome == FOUND and response.attempts == 2
    assert sleeps == [3.0]


def test_persistent_rate_limit_is_a_failure_not_not_found():
    client, transport, sleeps = client_with({"/paper/DOI:": status(429)})
    response = client.get_by_doi("10.1234/fake.0001")
    assert (response.outcome, response.reason) == (FAILED, "rate_limited")
    assert len(transport.calls) == MAX_ATTEMPTS


def test_retry_after_is_capped():
    client, _, sleeps = client_with({"/paper/DOI:": status(503, {"Retry-After": "600"})})
    assert client.get_by_doi("10.1234/fake.0001").reason == "service_error"
    assert sleeps == [30.0, 30.0, 30.0]


def test_other_http_errors_are_not_retried():
    client, transport, _ = client_with({"/paper/DOI:": status(400)})
    assert client.get_by_doi("10.1234/fake.0001").reason == "service_error"
    assert len(transport.calls) == 1


@pytest.mark.parametrize("body", [b"<html>not json</html>", b'{"title": "no paperId"}', b"[]"])
def test_malformed_doi_response(body):
    client, _, _ = client_with({"/paper/DOI:": HttpResult(200, {}, body)})
    response = client.get_by_doi("10.1234/fake.0001")
    assert (response.outcome, response.reason) == (FAILED, "malformed_response")


@pytest.mark.parametrize("body", [{"total": 1}, {"data": "x"}, {"data": [{"title": "no id"}]}])
def test_malformed_search_response(body):
    client, _, _ = client_with({"/paper/search": ok(body)})
    assert client.search_title("Any title").reason == "malformed_response"


def test_search_sends_only_the_title():
    client, transport, _ = client_with({"/paper/search": ok({"total": 0, "offset": 0, "data": []})})
    client.search_title("Aerobic exercise and memory in adults")
    query = urllib.parse.parse_qs(urllib.parse.urlparse(transport.calls[0][0]).query)
    assert query["query"] == ["Aerobic exercise and memory in adults"]
    assert set(query) == {"query", "limit", "fields"}


def test_api_key_goes_only_in_the_header():
    client, transport, _ = client_with(ROUTES_ALL_GOOD, api_key=FAKE_KEY)
    client.get_by_doi("10.1234/fake.0001")
    url, headers = transport.calls[0]
    assert headers["x-api-key"] == FAKE_KEY and FAKE_KEY not in url
    client2, transport2, _ = client_with(ROUTES_ALL_GOOD)
    client2.get_by_doi("10.1234/fake.0001")
    assert "x-api-key" not in transport2.calls[0][1]


def test_requests_are_spaced_out():
    clock = FakeClock()
    client = SemanticScholarClient(transport=FakeTransport(ROUTES_ALL_GOOD), sleep=clock.sleep, clock=clock)
    client.get_by_doi("10.1234/fake.0001")
    clock.now += 0.3
    client.get_by_doi("10.1234/fake.0004")
    assert clock.sleeps == [pytest.approx(0.8)]  # 1.1 s minimum interval minus 0.3 s already elapsed


# --- matching -------------------------------------------------------------------------

def test_title_normalisation_ignores_case_punctuation_and_accents():
    assert normalize_title("Café: A *Study*!") == "cafe a study"
    assert title_similarity("Vitamin D and Fracture Risk.", "vitamin d and fracture risk") == 1.0


def test_exact_title_match_is_resolved():
    decision = decide_title_match([paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("K. Lee",))],
                                  "Aerobic exercise and memory in adults", "Lee, K. (2019). ...")
    assert decision.outcome == "resolved" and decision.paper["paperId"] == "A"


def test_two_close_titles_are_ambiguous_with_candidates():
    papers = [paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("K. Lee",)),
              paper("B", "Aerobic exercise and memory in older adults", year=2019, authors=("K. Lee",))]
    decision = decide_title_match(papers, "Aerobic exercise and memory in adults", "Lee, K. (2019).")
    assert decision.outcome == "ambiguous" and decision.paper is None
    assert [c["provider_paper_id"] for c in decision.candidates] == ["A", "B"]


def test_year_conflict_blocks_an_exact_title():
    decision = decide_title_match([paper("A", "Aerobic exercise and memory in adults", year=2009)],
                                  "Aerobic exercise and memory in adults", "Lee, K. (2019).")
    assert decision.outcome == "ambiguous"  # weakly similar, so shown for review, never auto-picked


def test_author_disagreement_blocks_auto_resolution():
    decision = decide_title_match([paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("Z. Quinn",))],
                                  "Aerobic exercise and memory in adults", "Lee, K. (2019).")
    assert decision.outcome == "ambiguous"


def test_unrelated_results_are_not_found():
    decision = decide_title_match([paper("A", "Deep learning for protein folding")],
                                  "Aerobic exercise and memory in adults", "Lee, K. (2019).")
    assert decision.outcome == "not_found" and decision.candidates == ()


def test_doi_result_checked_against_reference():
    assert doi_paper_matches_reference(paper("A", "Vitamin D and fracture risk in older adults"),
                                       "Vitamin D and fracture risk in older adults", "...")
    assert not doi_paper_matches_reference(paper("A", "Graph neural networks for traffic"),
                                           "Vitamin D and fracture risk in older adults", "...")
    # no reliable title: compare with the words of the raw reference
    assert doi_paper_matches_reference(paper("A", "Coffee notes"), None, "Ng T. Coffee notes. doi:10.1234/x")
    assert not doi_paper_matches_reference(paper("A", "Quantum chromodynamics lattice"), None, "Ng T. Coffee notes.")


# --- resolver: statuses, provenance, cache -------------------------------------------------

def resolver_with(routes, tmp_path, **kwargs):
    client, transport, _ = client_with(routes)
    return Resolver(client, PaperCache(cache_path(tmp_path)), **kwargs), transport


def test_full_report_lookup(tmp_path):
    resolver, transport = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    mapping, resolutions = lookup_mapping(report_mapping(), resolver)
    by_ref = {r.reference_number: r for r in mapping.rows if r.reference_number}
    assert by_ref[1].status is None and by_ref[1].retrieval_status == "resolved"
    assert by_ref[1].paper["provider_paper_id"] == "P1"
    assert by_ref[1].abstract_provenance["lookup"] == "doi"
    assert by_ref[1].abstract_provenance["source"] == "semantic_scholar_api"
    assert by_ref[2].status is None and by_ref[2].abstract_provenance["lookup"] == "title"
    assert (by_ref[3].status, by_ref[3].review_reason) == (NEEDS_REVIEW, "no_identifier")
    assert by_ref[4].status is None
    assert resolutions[1].abstract_sentences == ("First sentence of the abstract.", "Second sentence.")
    assert [r.status for r in mapping.rows if r.reference_number is None] == [UNCITED]
    assert mapping.counts()["mapped_pairs"] == 3 and mapping.counts()["citation_not_found"] == 0
    assert len(mapping.resolutions) == 4
    # reference 3 had no identifier, so nothing was sent for it
    assert len(transport.calls) == 3


def test_paper_without_abstract_is_abstract_unavailable_not_nei(tmp_path):
    routes = {doi_url_part("10.1234/fake.0001"): ok(paper("P1", "Vitamin D and fracture risk in older adults", abstract=None))}
    resolver, _ = resolver_with(routes, tmp_path)
    res = resolver.resolve(refs(report_mapping())[1])
    assert (res.status, res.reason, res.retrieval_status) == (ABSTRACT_UNAVAILABLE, "no_abstract_published", "abstract_missing")
    assert res.abstract is None and res.abstract_sentences == () and res.paper["provider_paper_id"] == "P1"


def test_blank_abstract_is_also_unavailable(tmp_path):
    routes = {doi_url_part("10.1234/fake.0001"): ok(paper("P1", "Vitamin D and fracture risk in older adults", abstract="  "))}
    resolver, _ = resolver_with(routes, tmp_path)
    assert resolver.resolve(refs(report_mapping())[1]).status == ABSTRACT_UNAVAILABLE


def test_no_result_for_title_is_citation_not_found(tmp_path):
    resolver, _ = resolver_with({"/paper/search": ok({"total": 0, "offset": 0, "data": []})}, tmp_path)
    res = resolver.resolve(refs(report_mapping())[2])
    assert (res.status, res.reason, res.retrieval_status) == (CITATION_NOT_FOUND, "title_not_found", "not_found")


def test_unknown_doi_without_title_is_citation_not_found(tmp_path):
    text = REPORT.replace('"Zinc lozenges and the common cold". ', "")
    entry = refs(report_mapping(text))[4]
    assert entry.title is None
    resolver, _ = resolver_with({"/paper/DOI:": status(404)}, tmp_path)
    assert resolver.resolve(entry).reason == "doi_not_found"


def test_unknown_doi_with_matching_title_needs_review(tmp_path):
    routes = {"/paper/DOI:": status(404),
              "/paper/search": ok({"total": 1, "offset": 0, "data": [
                  paper("P4", "Zinc lozenges and the common cold", year=2017, authors=("R. Patel",))]})}
    resolver, _ = resolver_with(routes, tmp_path)
    res = resolver.resolve(refs(report_mapping())[4])
    assert (res.status, res.reason) == (NEEDS_REVIEW, "doi_not_found_title_matched")
    assert res.candidates[0]["provider_paper_id"] == "P4"


def test_unknown_doi_and_unknown_title(tmp_path):
    routes = {"/paper/DOI:": status(404), "/paper/search": ok({"total": 0, "offset": 0, "data": []})}
    resolver, _ = resolver_with(routes, tmp_path)
    res = resolver.resolve(refs(report_mapping())[4])
    assert (res.status, res.reason) == (CITATION_NOT_FOUND, "doi_and_title_not_found")


def test_doi_pointing_to_a_different_paper_needs_review(tmp_path):
    routes = {doi_url_part("10.1234/fake.0001"): ok(paper("PX", "Graph neural networks for traffic forecasting"))}
    resolver, _ = resolver_with(routes, tmp_path)
    res = resolver.resolve(refs(report_mapping())[1])
    assert (res.status, res.reason) == (NEEDS_REVIEW, "title_mismatch") and res.abstract is None


def test_ambiguous_title_needs_review_with_candidates(tmp_path):
    routes = {"/paper/search": ok({"total": 2, "offset": 0, "data": [
        paper("A", "Aerobic exercise and memory in adults", year=2019, authors=("K. Lee",)),
        paper("B", "Aerobic exercise and memory in older adults", year=2019, authors=("K. Lee",))]})}
    resolver, _ = resolver_with(routes, tmp_path)
    mapping, _ = lookup_mapping(report_mapping(REPORT.replace("[1]", "").replace("[3]", "").replace("[4]", "")), resolver)
    row = next(r for r in mapping.rows if r.reference_number == 2)
    assert (row.status, row.review_reason, row.retrieval_status) == (NEEDS_REVIEW, "ambiguous_match", "ambiguous")
    assert row.paper is None
    assert [c["provider_paper_id"] for c in mapping.resolutions[0].candidates] == ["A", "B"]


@pytest.mark.parametrize("answer, reason, retrieval", [
    (TimeoutError("synthetic"), "network_unavailable", "network_error"),
    (status(429), "rate_limited", "rate_limited"),
    (status(500), "service_error", "network_error"),
    (HttpResult(200, {}, b"not json"), "malformed_response", "network_error"),
])
def test_failures_are_abstract_unavailable_never_not_found(tmp_path, answer, reason, retrieval):
    resolver, _ = resolver_with({"/paper/DOI:": answer}, tmp_path)
    res = resolver.resolve(refs(report_mapping())[1])
    assert (res.status, res.reason, res.retrieval_status) == (ABSTRACT_UNAVAILABLE, reason, retrieval)
    assert res.status != CITATION_NOT_FOUND


def test_cache_hit_avoids_the_network(tmp_path):
    resolver, transport = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    lookup_mapping(report_mapping(), resolver)
    assert len(transport.calls) == 3
    resolver2, transport2 = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    mapping, resolutions = lookup_mapping(report_mapping(), resolver2)
    assert transport2.calls == []
    assert resolutions[1].provenance["source"] == "cache"
    assert resolutions[1].status == RESOLVED


def test_failures_and_not_found_are_not_cached(tmp_path):
    resolver, _ = resolver_with({"/paper/DOI:": status(429), "/paper/search": ok({"total": 0, "data": []})}, tmp_path)
    lookup_mapping(report_mapping(), resolver)
    cache = PaperCache(cache_path(tmp_path))
    # neither the 429s nor the empty ("not found") title search are cached
    assert cache.count() == 0


def test_refresh_ignores_cache(tmp_path):
    resolver, _ = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    lookup_mapping(report_mapping(), resolver)
    resolver2, transport2 = resolver_with(ROUTES_ALL_GOOD, tmp_path, refresh=True)
    lookup_mapping(report_mapping(), resolver2)
    assert len(transport2.calls) == 3


def test_cache_expiry(tmp_path):
    now = datetime(2026, 10, 27, tzinfo=timezone.utc)
    cache = PaperCache(cache_path(tmp_path), clock=lambda: now)
    cache.put("doi:x", "semantic_scholar", {"paperId": "X"})
    assert cache.get("doi:x")[0] == {"paperId": "X"}
    later = PaperCache(cache_path(tmp_path), clock=lambda: now + timedelta(days=MAX_AGE_DAYS + 1))
    assert later.get("doi:x") is None


def test_cache_clear(tmp_path):
    PaperCache(cache_path(tmp_path)).put("doi:x", "semantic_scholar", {"paperId": "X"})
    assert clear_cache(tmp_path) is True
    assert not cache_path(tmp_path).exists()
    assert clear_cache(tmp_path) is False


def test_cache_never_stores_key_or_report_text(tmp_path):
    client, _, _ = client_with(ROUTES_ALL_GOOD, api_key=FAKE_KEY)
    resolver = Resolver(client, PaperCache(cache_path(tmp_path)))
    lookup_mapping(report_mapping(), resolver)
    raw = cache_path(tmp_path).read_bytes()
    assert FAKE_KEY.encode() not in raw
    assert b"Vitamin D lowers the risk" not in raw and b"Green tea" not in raw


def test_only_dois_and_titles_leave_the_laptop(tmp_path):
    resolver, transport = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    lookup_mapping(report_mapping(), resolver)
    sent = " ".join(urllib.parse.unquote_plus(url) for url, _ in transport.calls)
    for private in ("Vitamin D lowers", "improves memory", "Green tea", "Smith", "Journal of Bones", "Coffee"):
        assert private not in sent


def test_offline_mode_sends_nothing(tmp_path):
    client, transport, _ = client_with(ROUTES_ALL_GOOD)
    resolver = Resolver(client, PaperCache(cache_path(tmp_path)), offline=True)
    mapping, resolutions = lookup_mapping(report_mapping(), resolver)
    assert transport.calls == []
    assert (resolutions[1].status, resolutions[1].reason) == (ABSTRACT_UNAVAILABLE, "offline")


def test_offline_abstracts_file(tmp_path):
    abstracts = {"10.1234/FAKE.0001": {"title": "Vitamin D and fracture risk in older adults",
                                       "abstract": "Synthetic abstract one. Synthetic abstract two.", "year": 2020}}
    resolver = Resolver(None, PaperCache(cache_path(tmp_path)), abstracts, offline=True)
    res = resolver.resolve(refs(report_mapping())[1])
    assert res.status == RESOLVED and res.provenance["source"] == "user_file"
    assert res.paper["provider"] == "user_file"
    assert res.abstract_sentences == ("Synthetic abstract one.", "Synthetic abstract two.")


def test_phase9_review_rows_are_left_unchanged(tmp_path):
    text = REPORT.replace("Zinc shortens colds [4].", "Zinc shortens colds [9].")
    before = report_mapping(text)
    review_rows = [r for r in before.rows if r.status == NEEDS_REVIEW]
    assert review_rows  # [9] is not in the reference list
    resolver, transport = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    after, _ = lookup_mapping(before, resolver)
    assert [r for r in after.rows if r.row_id in {x.row_id for x in review_rows}] == review_rows


def test_each_reference_is_looked_up_once(tmp_path):
    text = REPORT.replace("Coffee is fine [3].", "Coffee is fine [1].")
    resolver, transport = resolver_with(ROUTES_ALL_GOOD, tmp_path)
    lookup_mapping(report_mapping(text), resolver)
    assert sum("fake.0001" in url for url, _ in transport.calls) == 1


def test_duplicate_doi_in_two_references_is_fetched_once_even_without_cache():
    text = REPORT.replace("doi:10.1234/fake.0004", "https://doi.org/10.1234/FAKE.0001").replace(
        '"Zinc lozenges and the common cold"', '"Vitamin D and fracture risk in older adults"')
    client, transport, _ = client_with({"/paper/DOI:": status(429), "/paper/search": ok({"total": 0, "data": []})})
    mapping, resolutions = lookup_mapping(report_mapping(text), Resolver(client, None))
    assert sum("/paper/DOI:" in url for url, _ in transport.calls) == MAX_ATTEMPTS  # one lookup, not two
    assert resolutions[1].reason == resolutions[4].reason == "rate_limited"


# --- command line ----------------------------------------------------------------------

def run_cli(*args, env_extra=None):
    env = {**os.environ, "VERICITE_DATA_DIR": env_extra} if env_extra else None
    return subprocess.run([sys.executable, "-m", "vericite", *args], cwd=REPO_ROOT, capture_output=True,
                          text=True, encoding="utf-8", env=env)


def test_cli_offline_lookup_with_abstracts_file(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(REPORT, encoding="utf-8")
    abstracts = tmp_path / "abstracts.json"
    abstracts.write_text(json.dumps({"10.1234/fake.0001": {"title": "Vitamin D and fracture risk in older adults",
                                                          "abstract": "One. Two."}}), encoding="utf-8")
    result = run_cli("lookup-report", str(report), "--offline", "--abstracts", str(abstracts), env_extra=str(tmp_path))
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    statuses = {r["reference_number"]: (r["status"], r["review_reason"]) for r in output["rows"] if r["reference_number"]}
    assert statuses == {1: (None, None), 2: (ABSTRACT_UNAVAILABLE, "offline"), 3: (NEEDS_REVIEW, "no_identifier"),
                        4: (ABSTRACT_UNAVAILABLE, "offline")}
    assert output["counts"]["abstract_unavailable"] == 2


def test_cli_clear_cache(tmp_path):
    PaperCache(cache_path(tmp_path)).put("doi:x", "semantic_scholar", {"paperId": "X"})
    result = run_cli("clear-cache", env_extra=str(tmp_path))
    assert result.returncode == 0 and "deleted" in result.stdout
    assert run_cli("clear-cache", env_extra=str(tmp_path)).stdout.strip() == "no cache file to delete"


def test_cli_missing_abstracts_file(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(REPORT, encoding="utf-8")
    result = run_cli("lookup-report", str(report), "--offline", "--abstracts", str(tmp_path / "nope.json"),
                     env_extra=str(tmp_path))
    assert result.returncode == 2 and result.stderr.startswith("cannot_read")


# --- optional live smoke test (network; skipped by default) ------------------------------

@pytest.mark.skipif(os.environ.get("VERICITE_LIVE_TESTS") != "1", reason="live API test; set VERICITE_LIVE_TESTS=1")
def test_live_semantic_scholar_doi():
    from vericite.lookup.semantic_scholar import default_client

    response = default_client().get_by_doi("10.18653/v1/N18-3011")  # DOI used in the Semantic Scholar docs
    assert response.outcome in (FOUND, FAILED)  # FAILED (e.g. 429) is allowed; NOT_FOUND would be wrong
    if response.outcome == FOUND:
        assert "Literature Graph" in response.data["title"]
