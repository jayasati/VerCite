"""Resolve each cited reference to a paper and its abstract (Phase 10; D-054, D-056, D-057, D-067).

Order: DOI lookup -> (DOI unknown or absent) title search with the reliably extracted title ->
otherwise NEEDS_REVIEW / no_identifier. Failed requests are kept apart from "not found":
only a successful answer saying "no such paper" gives CITATION_NOT_FOUND. A paper without an
abstract gives ABSTRACT_UNAVAILABLE — never an empty or invented abstract, and never NEI.
No model is called here.

PubMed (D-067) is asked by DOI only: when Semantic Scholar has the paper but no abstract, when it
does not know the DOI, or when it fails. A DOI is "not found" only if both sources say so.
"""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from vericite.lookup.cache import PaperCache, now_utc
from vericite.lookup.matching import WEAK, decide_title_match, doi_paper_matches_reference, normalize_title, title_similarity
from vericite.lookup.pubmed import PubMedClient, unglue_sentences
from vericite.lookup.semantic_scholar import FAILED, FOUND, SemanticScholarClient
from vericite.report.schema import NEEDS_REVIEW, ReferenceEntry, ReportMapping
from vericite.text import split_sentences

PROVIDER = "semantic_scholar"
PUBMED = "pubmed"
CITATION_NOT_FOUND = "CITATION_NOT_FOUND"
ABSTRACT_UNAVAILABLE = "ABSTRACT_UNAVAILABLE"
RESOLVED = "RESOLVED"  # paper and abstract obtained; awaiting verification (Phase 11)

FAILURE_RETRIEVAL_STATUS = {"rate_limited": "rate_limited"}  # every other failure -> network_error


@dataclass(frozen=True)
class Resolution:
    reference_number: int
    status: str  # RESOLVED | CITATION_NOT_FOUND | ABSTRACT_UNAVAILABLE | NEEDS_REVIEW
    reason: str | None
    retrieval_status: str  # PRODUCT_SPEC §7 values
    lookup: str | None  # "doi" | "title" | "offline_file" | None
    query_sent: str | None  # exactly what was sent to the provider (a DOI or a title), for audit
    paper: dict | None = None  # provider, provider_paper_id, doi, title, year, authors, url
    abstract: str | None = None
    abstract_sentences: tuple[str, ...] = ()
    provenance: dict | None = None
    candidates: tuple[dict, ...] = ()
    candidate_papers: tuple[dict, ...] = ()  # full records behind `candidates` (with abstracts), same order


SELECTABLE_REASONS = ("ambiguous_match", "title_mismatch", "doi_not_found_title_matched")


def provider_of(data: dict) -> str:
    return PUBMED if data.get("pmid") and not data.get("paperId") else PROVIDER


def paper_record(data: dict) -> dict:
    paper_id = data.get("paperId") or (f"PMID:{data['pmid']}" if data.get("pmid") else None)
    return {"provider": provider_of(data), "provider_paper_id": paper_id,
            "doi": (data.get("externalIds") or {}).get("DOI"), "title": data.get("title"),
            "year": data.get("year"), "authors": [a.get("name") for a in data.get("authors") or [] if isinstance(a, dict)],
            "url": data.get("url")}


def lookup_provenance(source: str, retrieved_at: str, lookup: str, provider: str = PROVIDER) -> dict:
    return {"provider": provider, "source": source, "retrieved_at": retrieved_at, "lookup": lookup}


def failure_resolution(number: int, response, lookup: str, query: str) -> Resolution:
    return Resolution(number, ABSTRACT_UNAVAILABLE, response.reason, FAILURE_RETRIEVAL_STATUS.get(response.reason, "network_error"),
                      lookup, query, provenance={"provider": PROVIDER, "detail": response.detail, "attempts": response.attempts})


def with_abstract(number: int, data: dict, lookup: str, query: str, source: str, retrieved_at: str,
                  candidates: tuple = ()) -> Resolution:
    paper = paper_record(data)
    abstract = (data.get("abstract") or "").strip()
    if data.get("pmid"):  # PubMed text (also older cached copies): add missing spaces between sentences
        abstract = unglue_sentences(abstract)
    provenance = {"provider": paper["provider"], "provider_paper_id": paper["provider_paper_id"], "doi": paper["doi"],
                  **({"pmid": data["pmid"]} if data.get("pmid") else {}),
                  "returned_title": paper["title"], "retrieved_at": retrieved_at, "source": source, "lookup": lookup}
    if not abstract:
        return Resolution(number, ABSTRACT_UNAVAILABLE, "no_abstract_published", "abstract_missing", lookup, query,
                          paper=paper, provenance=provenance, candidates=candidates)
    sentences = tuple(split_sentences(abstract))
    provenance.update(sentence_count=len(sentences), splitter="vericite.text.split_sentences")
    return Resolution(number, RESOLVED, None, "resolved", lookup, query, paper=paper, abstract=abstract,
                      abstract_sentences=sentences, provenance=provenance, candidates=candidates)


class Resolver:
    """Resolves references with Semantic Scholar, optionally PubMed, a cache and an optional
    offline abstracts file."""

    def __init__(self, client: SemanticScholarClient | None, cache: PaperCache | None,
                 offline_abstracts: dict | None = None, offline: bool = False, refresh: bool = False,
                 pubmed: PubMedClient | None = None):
        self.client = None if offline else client
        self.pubmed = None if offline else pubmed
        self.cache = cache
        self.refresh = refresh  # skip cached answers (fresh ones are still written)
        self._this_run = {}  # key -> answer: duplicate DOIs/titles are asked once per run, failures included
        self.offline_abstracts = {k.lower(): v for k, v in (offline_abstracts or {}).items()}

    def _cached_or_fetch(self, key: str, fetch, client, provider: str = PROVIDER):
        if key not in self._this_run:
            self._this_run[key] = self._cached_or_fetch_once(key, fetch, client, provider)
        return self._this_run[key]

    def _cached_or_fetch_once(self, key: str, fetch, client, provider: str):
        if self.cache and not self.refresh:
            hit = self.cache.get(key)
            if hit:
                return FOUND, hit[0], "cache", hit[1], None
        if client is None:
            return None, None, None, None, None
        response = fetch()
        if response.outcome == FOUND:
            empty_search = response.data.get("data") == []  # "not found" is never cached
            retrieved_at = (self.cache.put(key, provider, response.data) if self.cache and not empty_search
                            else now_utc().isoformat(timespec="seconds"))
            return FOUND, response.data, f"{provider}_api", retrieved_at, response
        return response.outcome, None, None, None, response

    def _by_doi(self, entry: ReferenceEntry):
        doi = entry.doi_normalized
        return self._cached_or_fetch(f"doi:{doi}", lambda: self.client.get_by_doi(doi), self.client)

    def _by_title(self, entry: ReferenceEntry):
        return self._cached_or_fetch(f"title:{normalize_title(entry.title)}",
                                     lambda: self.client.search_title(entry.title), self.client)

    def _pubmed(self, doi: str):
        doi = doi.lower()
        return self._cached_or_fetch(f"pubmed:doi:{doi}", lambda: self.pubmed.paper_for_doi(doi), self.pubmed, PUBMED)

    def _with_abstract(self, number, data, lookup, query, source, retrieved_at, candidates=()) -> Resolution:
        return self.complete_abstract(with_abstract(number, data, lookup, query, source, retrieved_at, candidates))

    def complete_abstract(self, resolution: Resolution) -> Resolution:
        """The paper is known but has no abstract: ask PubMed by the paper's DOI (D-067).

        Used only if PubMed's record has the same DOI (checked in the client) and a title close to
        the known one. A PubMed failure is reported (it may work on a retry); "not found" or no
        abstract there leaves the row ABSTRACT_UNAVAILABLE (no_abstract_published).
        """
        doi = (resolution.paper or {}).get("doi")
        if resolution.reason != "no_abstract_published" or not doi or self.pubmed is None:
            return resolution
        outcome, data, source, retrieved_at, response = self._pubmed(doi)
        provenance = resolution.provenance or {}
        if outcome == FAILED:
            return replace(resolution, reason=response.reason,
                           retrieval_status=FAILURE_RETRIEVAL_STATUS.get(response.reason, "network_error"),
                           provenance={**provenance, "pubmed": response.reason})
        known_title = resolution.paper.get("title") or ""
        if outcome != FOUND or not data.get("abstract") or \
                (known_title and title_similarity(data.get("title") or "", known_title) < WEAK):
            return replace(resolution, provenance={**provenance, "pubmed": "no_abstract" if outcome == FOUND else "not_found"})
        abstract = unglue_sentences(data["abstract"])
        sentences = tuple(split_sentences(abstract))
        provenance = {**provenance, "provider": PUBMED, "metadata_provider": resolution.paper.get("provider"),
                      "pmid": data.get("pmid"), "source": source, "metadata_retrieved_at": provenance.get("retrieved_at"),
                      "retrieved_at": retrieved_at, "abstract_sections": data.get("abstract_sections", []),
                      "sentence_count": len(sentences), "splitter": "vericite.text.split_sentences"}
        return replace(resolution, status=RESOLVED, reason=None, retrieval_status="resolved", abstract=abstract,
                       abstract_sentences=sentences, provenance=provenance)

    def _pubmed_paper(self, entry: ReferenceEntry):
        """Semantic Scholar has no answer for this DOI: the same DOI in PubMed (D-067).

        Returns (resolution or None, failed PubMed response or None)."""
        if self.pubmed is None:
            return None, None
        outcome, data, source, retrieved_at, response = self._pubmed(entry.doi_normalized)
        if outcome == FAILED:
            return None, response
        if outcome != FOUND:
            return None, None
        if not doi_paper_matches_reference(data, entry.title, entry.raw_text):
            return Resolution(entry.number, NEEDS_REVIEW, "title_mismatch", "title_mismatch", "doi", entry.doi,
                              paper=paper_record(data), candidates=(paper_record(data),),
                              provenance=lookup_provenance(source, retrieved_at, "doi", PUBMED), candidate_papers=(data,)), None
        return with_abstract(entry.number, data, "doi", entry.doi, source, retrieved_at), None

    def resolve(self, entry: ReferenceEntry) -> Resolution:
        number = entry.number
        if entry.doi_normalized:
            offline = self.offline_abstracts.get(entry.doi_normalized)
            if offline is not None:
                data = {"paperId": None, "title": offline.get("title"), "abstract": offline.get("abstract"),
                        "year": offline.get("year"), "externalIds": {"DOI": entry.doi}, "url": None}
                resolution = with_abstract(number, data, "offline_file", entry.doi, "user_file", "offline file")
                return replace(resolution, paper={**resolution.paper, "provider": "user_file"},
                               provenance={**resolution.provenance, "provider": "user_file"})
            outcome, data, source, retrieved_at, response = self._by_doi(entry)
            if outcome is None:
                return Resolution(number, ABSTRACT_UNAVAILABLE, "offline", "network_error", "doi", None)
            if outcome == FAILED:  # Semantic Scholar unavailable: PubMed may still know the DOI
                from_pubmed, _ = self._pubmed_paper(entry)
                return from_pubmed or failure_resolution(number, response, "doi", entry.doi)
            if outcome == FOUND:
                if not doi_paper_matches_reference(data, entry.title, entry.raw_text):
                    return Resolution(number, NEEDS_REVIEW, "title_mismatch", "title_mismatch", "doi", entry.doi,
                                      paper=paper_record(data), candidates=(paper_record(data),),
                                      provenance=lookup_provenance(source, retrieved_at, "doi"), candidate_papers=(data,))
                return self._with_abstract(number, data, "doi", entry.doi, source, retrieved_at)
            # DOI unknown to Semantic Scholar: PubMed by DOI, then the title, else not found.
            from_pubmed, pubmed_failure = self._pubmed_paper(entry)
            if from_pubmed:
                return from_pubmed
            if pubmed_failure:  # one source said "not found", the other could not answer: not a verdict
                return failure_resolution(number, pubmed_failure, "doi", entry.doi)
            if not entry.title:
                return Resolution(number, CITATION_NOT_FOUND, "doi_not_found", "not_found", "doi", entry.doi)
            title_resolution = self._resolve_title(entry)
            if title_resolution.status == RESOLVED or title_resolution.retrieval_status == "abstract_missing":
                return replace(title_resolution, status=NEEDS_REVIEW, reason="doi_not_found_title_matched",
                               retrieval_status="ambiguous", candidates=(title_resolution.paper,))
            if title_resolution.status == CITATION_NOT_FOUND:
                return replace(title_resolution, reason="doi_and_title_not_found")
            return title_resolution
        if entry.title:
            return self._resolve_title(entry)
        return Resolution(number, NEEDS_REVIEW, "no_identifier", "no_identifier", None, None)

    def _resolve_title(self, entry: ReferenceEntry) -> Resolution:
        number = entry.number
        outcome, data, source, retrieved_at, response = self._by_title(entry)
        if outcome is None:
            return Resolution(number, ABSTRACT_UNAVAILABLE, "offline", "network_error", "title", None)
        if outcome == FAILED:
            return failure_resolution(number, response, "title", entry.title)
        decision = decide_title_match(data.get("data", []), entry.title, entry.raw_text)
        if decision.outcome == "resolved":
            resolution = self._with_abstract(number, decision.paper, "title", entry.title, source, retrieved_at,
                                             decision.candidates)
            return replace(resolution, candidate_papers=(decision.paper,))
        if decision.outcome == "ambiguous":
            return Resolution(number, NEEDS_REVIEW, "ambiguous_match", "ambiguous", "title", entry.title,
                              candidates=decision.candidates, candidate_papers=decision.papers,
                              provenance=lookup_provenance(source, retrieved_at, "title"))
        return Resolution(number, CITATION_NOT_FOUND, "title_not_found", "not_found", "title", entry.title)


def lookup_mapping(mapping: ReportMapping, resolver: Resolver) -> tuple[ReportMapping, dict[int, Resolution]]:
    """Resolve every reference cited by a mapped row (status None) and update those rows.

    Rows already NEEDS_REVIEW or UNCITED from Phase 9 are left exactly as they were.
    """
    by_number = {e.number: e for e in mapping.references}
    needed = sorted({r.reference_number for r in mapping.rows if r.status is None})
    resolutions = {n: resolver.resolve(by_number[n]) for n in needed}

    rows = []
    for row in mapping.rows:
        if row.status is not None:
            rows.append(row)
            continue
        res = resolutions[row.reference_number]
        status = None if res.status == RESOLVED else res.status  # None = ready for verification
        rows.append(replace(row, status=status, review_reason=res.reason, retrieval_status=res.retrieval_status,
                            paper=res.paper, abstract_provenance=res.provenance))
    return replace(mapping, rows=tuple(rows), resolutions=tuple(resolutions.values())), resolutions


def select_candidate(mapping: ReportMapping, reference_number: int, index: int,
                     resolver: Resolver | None = None) -> ReportMapping:
    """The user chose candidate `index` for a reference waiting in review (P-17, D-063).

    Only that reference's lookup-review rows change (Phase 9 review rows never do). The chosen
    paper goes through the same abstract handling as an automatic match (with a resolver: PubMed
    when it has no abstract, D-067), and the provenance records that a person chose it.
    Verification happens later, as for any resolved row.
    """
    current = next((r for r in mapping.resolutions if r.reference_number == reference_number), None)
    if current is None or current.status != NEEDS_REVIEW or current.reason not in SELECTABLE_REASONS:
        raise ValueError(f"reference {reference_number} has no candidates to choose from")
    if not 0 <= index < len(current.candidate_papers):
        raise ValueError(f"reference {reference_number} has no candidate {index}")
    before = current.provenance or {}
    chosen = with_abstract(reference_number, current.candidate_papers[index], "user_selected_candidate",
                           current.query_sent, before.get("source", "unknown"), before.get("retrieved_at", "unknown"),
                           current.candidates)
    if resolver is not None:
        chosen = resolver.complete_abstract(chosen)
    chosen = replace(chosen, candidate_papers=current.candidate_papers,
                     provenance={**chosen.provenance, "selected_by": "user", "candidate_index": index,
                                 "review_reason_before": current.reason})
    rows = []
    for row in mapping.rows:
        if (row.reference_number == reference_number and row.status == NEEDS_REVIEW
                and row.review_reason == current.reason and row.retrieval_status != "not_attempted"):
            row = replace(row, status=None if chosen.status == RESOLVED else chosen.status, review_reason=chosen.reason,
                          retrieval_status=chosen.retrieval_status, paper=chosen.paper,
                          abstract_provenance=chosen.provenance)
        rows.append(row)
    resolutions = tuple(chosen if r.reference_number == reference_number else r for r in mapping.resolutions)
    return replace(mapping, rows=tuple(rows), resolutions=resolutions)


def load_offline_abstracts(path: Path) -> dict:
    """JSON object {doi: {"title": ..., "abstract": ..., "year": ...}} supplied by the user."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the abstracts file must be a JSON object keyed by DOI")
    return data


def resolutions_to_dict(resolutions: dict[int, Resolution]) -> list[dict]:
    return [asdict(r) for r in resolutions.values()]
