"""A minimal Semantic Scholar Academic Graph API client (D-056), standard library only.

Documented behaviour used (api.semanticscholar.org/graph/v1/swagger.json, read 2026-10-27):
- GET /graph/v1/paper/DOI:<doi>?fields=...          one paper, or HTTP 404 when unknown
- GET /graph/v1/paper/search?query=<title>&limit=&fields=   {"total", "offset", "next", "data": [...]}
  ("total=0 ... data is a list of 0 papers" when nothing matches)
- optional API key in the header `x-api-key` (case-sensitive)
Rate limits (semanticscholar.org/product/api): unauthenticated 1000 requests/s shared among all
unauthenticated users; API key 1 request/s; "may also be further throttled during heavy use".

What leaves the laptop (D-045, D-054): only a DOI, or a reference's extracted title.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from vericite.config import REPO_ROOT, read_env_file

BASE_URL = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,abstract,year,authors,externalIds,url"
SEARCH_LIMIT = 5
TIMEOUT_SECONDS = 20
MAX_ATTEMPTS = 4  # first try + 3 retries
MIN_SECONDS_BETWEEN_REQUESTS = 1.1  # the documented 1 request/s for a key, plus a margin
USER_AGENT = "VeriCite/0.1 (final-year student project; citation checking)"
API_KEY_VARIABLE = "SEMANTIC_SCHOLAR_API_KEY"

FOUND, NOT_FOUND, FAILED = "found", "not_found", "failed"


@dataclass(frozen=True)
class ProviderResponse:
    outcome: str  # FOUND | NOT_FOUND | FAILED
    data: dict | None = None  # parsed JSON body when FOUND
    reason: str | None = None  # for FAILED: network_unavailable | rate_limited | service_error | malformed_response
    detail: str | None = None
    attempts: int = 1


@dataclass(frozen=True)
class HttpResult:
    status: int
    headers: dict
    body: bytes


def urllib_transport(url: str, headers: dict, timeout: float) -> HttpResult:
    """The only function that touches the network. Tests replace it."""
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResult(response.status, dict(response.headers), response.read())
    except urllib.error.HTTPError as error:
        return HttpResult(error.code, dict(error.headers or {}), error.read() or b"")


def api_key_from_environment() -> str | None:
    """Environment variable first, then the git-ignored .env. Never printed or stored."""
    key = os.environ.get(API_KEY_VARIABLE) or read_env_file(REPO_ROOT / ".env").get(API_KEY_VARIABLE) or ""
    return key.strip() or None


def paper_has_identity(data) -> bool:
    return isinstance(data, dict) and isinstance(data.get("paperId"), str) and bool(data["paperId"])


@dataclass
class SemanticScholarClient:
    api_key: str | None = None
    transport: object = urllib_transport
    sleep: object = time.sleep
    clock: object = time.monotonic
    min_interval: float = MIN_SECONDS_BETWEEN_REQUESTS
    requested_urls: list = field(default_factory=list)  # for tests and audits: what was sent
    _last_request: float | None = None

    def _headers(self) -> dict:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self.min_interval - (self.clock() - self._last_request)
            if wait > 0:
                self.sleep(wait)
        self._last_request = self.clock()

    def _get(self, path: str, params: dict) -> ProviderResponse:
        url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._throttle()
            self.requested_urls.append(url)
            try:
                result = self.transport(url, self._headers(), TIMEOUT_SECONDS)
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                failure = ProviderResponse(FAILED, reason="network_unavailable", detail=type(error).__name__, attempts=attempt)
                retry_after = None
            else:
                if result.status == 200:
                    try:
                        return ProviderResponse(FOUND, data=json.loads(result.body.decode("utf-8")), attempts=attempt)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        return ProviderResponse(FAILED, reason="malformed_response", detail="body is not JSON", attempts=attempt)
                if result.status == 404:
                    return ProviderResponse(NOT_FOUND, attempts=attempt)
                if result.status == 429 or result.status >= 500:
                    reason = "rate_limited" if result.status == 429 else "service_error"
                    failure = ProviderResponse(FAILED, reason=reason, detail=f"HTTP {result.status}", attempts=attempt)
                    retry_after = result.headers.get("Retry-After") or result.headers.get("retry-after")
                else:
                    return ProviderResponse(FAILED, reason="service_error", detail=f"HTTP {result.status}", attempts=attempt)
            if attempt < MAX_ATTEMPTS:
                delay = float(retry_after) if retry_after and str(retry_after).isdigit() else 2.0 ** attempt
                self.sleep(min(delay, 30.0))
        return failure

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
