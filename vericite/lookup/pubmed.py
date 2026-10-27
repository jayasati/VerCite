"""PubMed (NCBI E-utilities) as the second abstract source (P-16, D-067), standard library only.

Documented (dataguide.nlm.nih.gov/eutilities/utilities.html and pubmed.ncbi.nlm.nih.gov/help,
read 2026-10-27; the NCBI Bookshelf pages answered only with a browser check):
- base URL https://eutils.ncbi.nlm.nih.gov/entrez/eutils/ ; ESearch needs db + term (retmode=json
  supported); EFetch needs db + id, retmode=xml gives PubMed XML
- "Please do not post more than three URL requests per second"; `tool` and `email` are optional
  (we send tool=vericite and no e-mail address)
- PubMed field [aid] "includes article identifiers ... such as DOI"; put the DOI in double quotes and
  leave out "doi.org/"
Observed on 2026-10-27 (TEST_LOG run 140): ESearch JSON -> esearchresult.idlist (1 PMID per real DOI,
[] for an unknown one); EFetch XML -> PubmedArticle with ArticleTitle, Abstract/AbstractText parts
(with Label for structured abstracts) and PubmedData/ArticleIdList/ArticleId[@IdType="doi"].

What leaves the laptop: only a DOI (search) and the PMID PubMed returned for it (fetch).
A record is accepted only when PubMed returns exactly one PMID and that record carries the same DOI.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from vericite.lookup.http import FAILED, FOUND, NOT_FOUND, ProviderResponse, ThrottledClient

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
MIN_SECONDS_BETWEEN_REQUESTS = 0.4  # documented maximum: three requests per second
TOOL = "vericite"


def xml_body(body: bytes) -> ET.Element:
    return ET.fromstring(body)


def text_of(element: ET.Element | None) -> str:
    """All text inside an element (PubMed puts <i>, <sup> … inside titles and abstracts)."""
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


# Some PubMed abstracts run sentences together ("(4%).There is ..."), which the sentence splitter
# then treats as one sentence. Only a missing space is added: after . ! or ? that follows a lower-case
# letter, digit, ")" or "%", and is followed by a capitalised word. "0.95" and "U.S." are not touched.
GLUED_SENTENCE = re.compile(r"(?<=[a-z0-9)%\]])([.!?])(?=[A-Z][a-z])")


def unglue_sentences(text: str) -> str:
    return GLUED_SENTENCE.sub(r"\1 ", text)


def parse_article(root: ET.Element) -> dict | None:
    """The one PubmedArticle in an EFetch answer, in the same shape as a Semantic Scholar paper."""
    articles = root.findall("PubmedArticle")
    if len(articles) != 1:
        return None
    article = articles[0]
    pmid = article.findtext("MedlineCitation/PMID")
    parts = article.findall("MedlineCitation/Article/Abstract/AbstractText")
    ids = {(i.get("IdType") or "").lower(): (i.text or "").strip() for i in article.findall("PubmedData/ArticleIdList/ArticleId")}
    year = article.findtext("MedlineCitation/Article/Journal/JournalIssue/PubDate/Year")
    authors = []
    for author in article.findall("MedlineCitation/Article/AuthorList/Author"):
        name = " ".join(filter(None, [author.findtext("ForeName") or author.findtext("Initials"), author.findtext("LastName")]))
        authors.append({"name": name or author.findtext("CollectiveName") or ""})
    return {"paperId": None, "pmid": pmid, "title": text_of(article.find("MedlineCitation/Article/ArticleTitle")),
            # structured abstracts: the parts in order, without their labels (CONTEXT, RESULTS, ...)
            "abstract": " ".join(unglue_sentences(text_of(part)) for part in parts if text_of(part)),
            "abstract_sections": [part.get("Label") for part in parts if part.get("Label")],
            "year": int(year) if year and year.isdigit() else None, "authors": authors,
            "externalIds": {"DOI": ids.get("doi"), "PubMed": pmid},
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None}


@dataclass
class PubMedClient(ThrottledClient):
    min_interval: float = MIN_SECONDS_BETWEEN_REQUESTS
    base_url: str = BASE_URL

    def pmid_for_doi(self, doi: str) -> ProviderResponse:
        response = self._get("/esearch.fcgi", {"db": "pubmed", "term": f'"{doi}"[aid]', "retmode": "json", "tool": TOOL})
        if response.outcome != FOUND:
            return response
        result = response.data.get("esearchresult") if isinstance(response.data, dict) else None
        ids = result.get("idlist") if isinstance(result, dict) else None
        if not isinstance(ids, list):
            return ProviderResponse(FAILED, reason="malformed_response", detail="no idlist", attempts=response.attempts)
        if len(ids) != 1:  # none, or several records for one DOI: never pick one
            return ProviderResponse(NOT_FOUND, detail=f"{len(ids)} PubMed records", attempts=response.attempts)
        return ProviderResponse(FOUND, data={"pmid": str(ids[0])}, attempts=response.attempts)

    def article(self, pmid: str) -> ProviderResponse:
        response = self._get("/efetch.fcgi", {"db": "pubmed", "id": pmid, "retmode": "xml", "tool": TOOL}, parse=xml_body)
        if response.outcome != FOUND:
            return response
        record = parse_article(response.data)
        if record is None:
            return ProviderResponse(FAILED, reason="malformed_response", detail="no single PubmedArticle", attempts=response.attempts)
        return ProviderResponse(FOUND, data=record, attempts=response.attempts)

    def paper_for_doi(self, doi: str) -> ProviderResponse:
        """FOUND only when exactly one PubMed record has this DOI; data is the parsed record."""
        found = self.pmid_for_doi(doi)
        if found.outcome != FOUND:
            return found
        fetched = self.article(found.data["pmid"])
        if fetched.outcome != FOUND:
            return fetched
        if (fetched.data["externalIds"].get("DOI") or "").lower() != doi.lower():
            return ProviderResponse(NOT_FOUND, detail="record DOI differs", attempts=fetched.attempts)
        return fetched
