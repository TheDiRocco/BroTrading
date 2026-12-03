"""Recherche web de la stratégie : un port synchrone (`ResearchProvider`), un adaptateur Firecrawl
auto-hébergé (`research.firecrawl`) et une façade non bloquante (`Research`, D-033).

La stratégie n'appelle que la façade (`self.research.scrape(url)`, `.search(requête)`, `.health()`) :
chaque appel rend un identifiant de requête tout de suite, le travail se fait dans un pool de threads,
et le résultat (`ResearchResult`) arrive dans `on_research(result)`, sur le thread du nœud, par la
`SignalHub`. Un échec est un résultat (`ok=False`, `error`), jamais une exception dans la stratégie.

Brancher un autre moteur de recherche = écrire un autre `ResearchProvider` (trois méthodes).
"""

from __future__ import annotations

import itertools
import logging
import threading
from dataclasses import dataclass
from typing import Any, Protocol

from brotrading.pool import DaemonPool
from brotrading.signals.hub import SignalHub, printable

log = logging.getLogger("brotrading.research")

__all__ = ["Page", "Research", "ResearchError", "ResearchProvider", "ResearchResult", "SearchHit"]


class ResearchError(Exception):
    """Recherche impossible : moteur injoignable, réponse en erreur ou illisible."""


@dataclass(frozen=True)
class Page:
    url: str
    markdown: str
    title: str | None = None
    status_code: int | None = None


@dataclass(frozen=True)
class SearchHit:
    kind: str  # « web », « news » ou « images »
    url: str
    title: str | None = None
    description: str | None = None
    markdown: str | None = None


class ResearchProvider(Protocol):
    def health(self) -> None:
        """Lève `ResearchError` si le moteur ne répond pas."""

    def scrape(self, url: str) -> Page: ...

    def search(self, query: str, limit: int = 5) -> list[SearchHit]: ...


@dataclass(frozen=True)
class ResearchResult:
    request_id: str
    kind: str  # « scrape », « search » ou « health »
    query: str
    ok: bool
    data: Any = None  # Page, list[SearchHit] ou None
    error: str | None = None


class Research:
    """Façade de la stratégie : rend la main sans attendre ; le résultat passe par la file."""

    def __init__(self, provider: ResearchProvider, hub: SignalHub, max_parallel: int = 2) -> None:
        self.provider = provider
        self._hub = hub
        self._pool = DaemonPool(max(1, int(max_parallel)), "brotrading-research")
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"Research(provider={self.provider!r})"

    def scrape(self, url: str) -> str:
        """Lit une page (markdown) ; rend l'identifiant de la requête."""
        return self._submit("scrape", url, lambda: self.provider.scrape(url))

    def search(self, query: str, limit: int = 5) -> str:
        """Cherche sur le web ; rend l'identifiant de la requête."""
        return self._submit("search", query, lambda: self.provider.search(query, limit=limit))

    def health(self) -> str:
        """Vérifie que le moteur répond ; rend l'identifiant de la requête."""
        return self._submit("health", "", self.provider.health)

    def close(self) -> None:
        self._pool.close()

    def _submit(self, kind: str, query: str, work: Any) -> str:
        with self._lock:
            request_id = f"{kind}-{next(self._ids)}"
        if not self._pool.submit(lambda: self._run(request_id, kind, query, work)):
            self._deliver(ResearchResult(request_id, kind, query, False, None, "recherche arrêtée"))
        return request_id

    def _run(self, request_id: str, kind: str, query: str, work: Any) -> None:
        try:
            data = work()
        except ResearchError as exc:
            result = ResearchResult(request_id, kind, query, False, None, str(exc))
        except Exception as exc:  # noqa: BLE001 - un moteur fautif ne casse pas le bot
            result = ResearchResult(request_id, kind, query, False, None, f"{type(exc).__name__}: {exc}")
        else:
            result = ResearchResult(request_id, kind, query, True, data, None)
        if not result.ok:
            log.warning("recherche %s en échec : %s", kind, printable(result.error, 300))
        self._deliver(result)

    def _deliver(self, result: ResearchResult) -> None:
        if not self._hub.put_research(result):
            log.warning("résultat de recherche perdu (file pleine) : %s %s", result.kind, result.request_id)
