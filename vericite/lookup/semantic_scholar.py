"""A minimal Semantic Scholar Academic Graph API client (D-056), standard library only.

Documented behaviour used (api.semanticscholar.org/graph/v1/swagger.json, read 2026-10-27):
- GET /graph/v1/paper/DOI:<doi>?fields=...          one paper, or HTTP 404 when unknown
- GET /graph/v1/paper/search?query=<title>&limit=&fields=   {"total", "offset", "next", "data": [...]}
  ("total=0 ... data is a list of 0 papers" when nothing matches)
- optional API key in the header `x-api-key` (case-sensitive)
Rate limits (semanticscholar.org/product/api): unauthenticated 1000 requests/s shared among all
unauthenticated users; API key 1 request/s; "may also be further throttled during heavy use".

What leaves the laptop (D-045, D-054): only a DOI, or a reference's extracted title.
Throttling, retries and outcomes are shared with the PubMed client (vericite/lookup/http.py).
"""

import os
import urllib.parse
from dataclasses import dataclass

from vericite.config import REPO_ROOT, read_env_file
from vericite.lookup.http import (FAILED, FOUND, MAX_ATTEMPTS, NOT_FOUND, TIMEOUT_SECONDS,  # noqa: F401 (re-exported)
                                  USER_AGENT, HttpResult, ProviderResponse, ThrottledClient, urllib_transport)

BASE_URL = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,abstract,year,authors,externalIds,url"
SEARCH_LIMIT = 5
MIN_SECONDS_BETWEEN_REQUESTS = 1.1  # the documented 1 request/s for a key, plus a margin
API_KEY_VARIABLE = "SEMANTIC_SCHOLAR_API_KEY"


def api_key_from_environment() -> str | None:
    """Environment variable first, then the git-ignored .env. Never printed or stored."""
    key = os.environ.get(API_KEY_VARIABLE) or read_env_file(REPO_ROOT / ".env").get(API_KEY_VARIABLE) or ""
    return key.strip() or None


def paper_has_identity(data) -> bool:
    return isinstance(data, dict) and isinstance(data.get("paperId"), str) and bool(data["paperId"])


@dataclass
class SemanticScholarClient(ThrottledClient):
    min_interval: float = MIN_SECONDS_BETWEEN_REQUESTS
    base_url: str = BASE_URL

    def get_by_doi(self, doi: str) -> ProviderResponse:
        """One paper by DOI. FOUND requires a paperId in the body, else malformed_response."""
        path = "/paper/DOI:" + urllib.parse.quote(doi, safe="/:().;-_")
        response = self._get(path, {"fields": FIELDS})
        if response.outcome == FOUND and not paper_has_identity(response.data):
            return ProviderResponse(FAILED, reason="malformed_response", detail="no paperId", attempts=response.attempts)
        return response

    def search_title(self, title: str) -> ProviderResponse:
        """Relevance search with ONLY the title as query. FOUND with data=[] means no candidate."""
        response = self._get("/paper/search", {"query": title, "limit": SEARCH_LIMIT, "fields": FIELDS})
        if response.outcome == NOT_FOUND:  # the documented "no result" is total=0, but be safe
            return ProviderResponse(FOUND, data={"total": 0, "data": []}, attempts=response.attempts)
        if response.outcome == FOUND:
            body = response.data
            if not isinstance(body, dict) or not isinstance(body.get("data"), list) \
                    or not all(paper_has_identity(paper) for paper in body["data"]):
                return ProviderResponse(FAILED, reason="malformed_response", detail="unexpected search body", attempts=response.attempts)
        return response


def default_client() -> SemanticScholarClient:
    return SemanticScholarClient(api_key=api_key_from_environment())
