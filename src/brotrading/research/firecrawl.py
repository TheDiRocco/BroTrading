"""Adaptateur Firecrawl auto-hébergé (API v2), en client httpx synchrone (RECHERCHE F-061, F-062).

Routes : `GET /health/liveness`, `POST /v2/scrape`, `POST /v2/search`. La clé `firecrawl_api_key`
est facultative (un Firecrawl local n'en demande pas) ; si elle est rangée, elle part en en-tête
`Authorization: Bearer`, et n'apparaît ni au journal ni dans `repr`.
"""

from __future__ import annotations

from typing import Any

import httpx

from brotrading import net
from brotrading.research import Page, ResearchError, SearchHit

SEARCH_KINDS = ("web", "news", "images")


class FirecrawlProvider:
    def __init__(self, base_url: str, api_key: str | None = None, timeout_secs: float = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_secs = float(timeout_secs)
        self._api_key = api_key or None

    def __repr__(self) -> str:
        key = "avec clé" if self._api_key else "sans clé"
        return f"FirecrawlProvider({self.base_url!r}, {key})"

    # --- Port ResearchProvider --------------------------------------------------------------------

    def health(self) -> None:
        self._call("GET", "/health/liveness")

    def scrape(self, url: str) -> Page:
        payload = {"url": url, "formats": ["markdown"], "onlyMainContent": True}
        body = self._call("POST", "/v2/scrape", payload)
        data = body.get("data")
        if not isinstance(data, dict):
            raise ResearchError("Firecrawl : réponse de scrape sans document")
        metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        status = metadata.get("statusCode")
        return Page(
            url=str(metadata.get("sourceURL") or metadata.get("url") or url),
            markdown=str(data.get("markdown") or ""),
            title=_text(metadata.get("title")),
            status_code=status if isinstance(status, int) else None,
        )

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        body = self._call("POST", "/v2/search", {"query": query, "limit": int(limit)})
        data = body.get("data")
        if isinstance(data, list):
            groups: list[tuple[str, Any]] = [("web", data)]
        elif isinstance(data, dict):
            groups = [(kind, data.get(kind)) for kind in SEARCH_KINDS]
        else:
            raise ResearchError("Firecrawl : réponse de recherche illisible")
        hits = []
        for kind, items in groups:
            for item in items or []:
                if isinstance(item, dict):
                    hit = _hit(kind, item)
                    if hit is not None:
                        hits.append(hit)
        return hits

    # --- HTTP -------------------------------------------------------------------------------------

    def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else None
        try:
            with net.client(self.base_url, headers=headers, timeout=self.timeout_secs) as client:
                response = client.request(method, path, json=payload)
        except httpx.TimeoutException:
            raise ResearchError(
                f"Firecrawl indisponible ({self.base_url}) : pas de réponse en {self.timeout_secs:g} s"
            ) from None
        except httpx.HTTPError as exc:
            reason = str(exc) or type(exc).__name__
            raise ResearchError(f"Firecrawl indisponible ({self.base_url}) : {reason}") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise ResearchError(f"Firecrawl : réponse illisible (HTTP {response.status_code})")
        if response.status_code >= 400 or body.get("success") is False:
            error = _text(body.get("error")) or response.reason_phrase or "erreur"
            raise ResearchError(f"Firecrawl : {error} (HTTP {response.status_code})")
        return body


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _hit(kind: str, item: dict[str, Any]) -> SearchHit | None:
    metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    url = _text(item.get("url")) or _text(item.get("imageUrl")) or _text(metadata.get("sourceURL"))
    if url is None:
        return None
    return SearchHit(
        kind=kind,
        url=url,
        title=_text(item.get("title")) or _text(metadata.get("title")),
        description=_text(item.get("description")) or _text(item.get("snippet"))
        or _text(metadata.get("description")),
        markdown=_text(item.get("markdown")),
    )
