"""The HTTP part shared by the paper sources (D-056, D-067): one network function, throttling,
retries, and the found / not found / failed outcomes. Standard library only.

Failures (network, timeout, HTTP 429/5xx after retries, unreadable body) are never "not found".
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

TIMEOUT_SECONDS = 20
MAX_ATTEMPTS = 4  # first try + 3 retries
USER_AGENT = "VeriCite/0.1 (final-year student project; citation checking)"

FOUND, NOT_FOUND, FAILED = "found", "not_found", "failed"


@dataclass(frozen=True)
class ProviderResponse:
    outcome: str  # FOUND | NOT_FOUND | FAILED
    data: dict | None = None  # parsed body when FOUND
    reason: str | None = None  # for FAILED: network_unavailable | rate_limited | service_error | malformed_response
    detail: str | None = None
    attempts: int = 1


@dataclass(frozen=True)
class HttpResult:
    status: int
    headers: dict
    body: bytes


def urllib_transport(url: str, headers: dict, timeout: float, data: bytes | None = None) -> HttpResult:
    """The only function that touches the network. Tests replace it. With `data` it is a POST."""
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResult(response.status, dict(response.headers), response.read())
    except urllib.error.HTTPError as error:
        return HttpResult(error.code, dict(error.headers or {}), error.read() or b"")


def json_body(body: bytes):
    return json.loads(body.decode("utf-8"))


@dataclass
class ThrottledClient:
    """Base for the paper sources: subclasses set `base_url` and `min_interval`."""

    api_key: str | None = None
    transport: object = urllib_transport
    sleep: object = time.sleep
    clock: object = time.monotonic
    min_interval: float = 1.0
    requested_urls: list = field(default_factory=list)  # for tests and audits: what was sent
    _last_request: float | None = None
    base_url: str = ""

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

    def _get(self, path: str, params: dict, parse=json_body) -> ProviderResponse:
        """GET with retries; HTTP 200 -> FOUND with `parse(body)`, 404 -> NOT_FOUND, else FAILED."""
        return self._send(f"{self.base_url}{path}?{urllib.parse.urlencode(params)}", None, parse)

    def _post(self, path: str, payload: dict, parse=json_body, timeout: float = TIMEOUT_SECONDS) -> ProviderResponse:
        """POST a JSON body, same retries and outcomes as `_get`."""
        return self._send(f"{self.base_url}{path}", json.dumps(payload).encode("utf-8"), parse, timeout)

    def _send(self, url: str, data: bytes | None, parse, timeout: float = TIMEOUT_SECONDS) -> ProviderResponse:
        headers = {**self._headers(), **({"Content-Type": "application/json"} if data is not None else {})}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._throttle()
            self.requested_urls.append(url)
            try:
                result = (self.transport(url, headers, timeout) if data is None
                          else self.transport(url, headers, timeout, data))
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                failure = ProviderResponse(FAILED, reason="network_unavailable", detail=type(error).__name__, attempts=attempt)
                retry_after = None
            else:
                if result.status == 200:
                    try:
                        return ProviderResponse(FOUND, data=parse(result.body), attempts=attempt)
                    except (UnicodeDecodeError, ValueError, SyntaxError):  # JSON / XML parse errors
                        return ProviderResponse(FAILED, reason="malformed_response", detail="unreadable body", attempts=attempt)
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
