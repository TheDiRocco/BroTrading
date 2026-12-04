"""Aiguillage des doublures pour `brotrading doctor` (IT-16, lot 7b, D-033).

Le doctor lit plusieurs plateformes dans la même commande, alors que `brotrading.net.TRANSPORT` est unique
et que chaque doublure gelée ne sert que ses propres hôtes. `Router` envoie chaque requête à la doublure
de son hôte (pour `api.jup.ag`, de son chemin) et note **toutes** les requêtes, de tous les hôtes, dans
`calls` (méthode, hôte, chemin, paramètres, plateforme) : l'oracle y vérifie qu'aucune requête n'est autre
que GET, et qu'aucune ne part vers un hôte inattendu (RPC Solana, Polygon…).

Aiguillage :
- `api.jup.ag`, chemins `/prediction/…` : Jupiter Prediction (doublure gelée `jupiter_predict_double`) ;
- `api.jup.ag`, autres chemins : Jupiter Swap (`jupiter_double`, ou sa sous-classe `jupiter_hostile`) ;
- `external-api.kalshi.com` et `external-api.demo.kalshi.co` : Kalshi (`kalshi_double`) ;
- `gamma-api.polymarket.com` : recherche Gamma (`polymarket_double.search_transport`) ;
- `FIRECRAWL_HOST` : Firecrawl (`GET /health/liveness` → `{"status": "ok"}`, forme de `test_it15_research`) ;
- tout autre hôte : noté « inconnu », réponse 404.

Une doublure absente (None) répond 404, en notant la requête.

Pannes (`faults`), par clé : "down" = hôte injoignable (`httpx.ConnectError`), un entier = ce statut HTTP
(corps `{"error": "panne de la doublure"}`). Clés : "jupiter" (toutes les requêtes Swap), "jupiter_order"
(seulement `GET /swap/v2/order` avec `taker`), "jupiter_predict", "kalshi", "polymarket", "firecrawl".

Une doublure asynchrone (`jupiter_hostile.HostileDouble.ahandle`) est menée à son terme aussi sous un
client synchrone, tant qu'elle n'attend rien (c'est le cas de `/swap/v2/order`).

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

import inspect
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

FIRECRAWL_HOST = "firecrawl.doublure.test"
FIRECRAWL_URL = f"http://{FIRECRAWL_HOST}:3002"
JUPITER_HOST = "api.jup.ag"
KALSHI_HOSTS = ("external-api.kalshi.com", "external-api.demo.kalshi.co")
GAMMA_HOST = "gamma-api.polymarket.com"

Handler = Callable[[httpx.Request], Any]


def _drive(result: Any) -> Any:
    """Résultat d'un gestionnaire : une réponse, ou une coroutine menée à son terme sans boucle."""
    if not inspect.iscoroutine(result):
        return result
    try:
        result.send(None)
    except StopIteration as stop:
        return stop.value
    result.close()
    raise RuntimeError("doublure asynchrone qui attend : à appeler par un client asynchrone")


class RouterTransport(httpx.MockTransport):
    """`MockTransport` dont le chemin synchrone accepte aussi un gestionnaire asynchrone."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.read()
        response = _drive(self.handler(request))
        if not isinstance(response, httpx.Response):
            raise TypeError("la doublure doit rendre une httpx.Response")
        return response


def firecrawl_handler(request: httpx.Request) -> httpx.Response:
    if request.method == "GET" and request.url.path == "/health/liveness":
        return httpx.Response(200, json={"status": "ok"})
    return httpx.Response(404, json={"success": False, "error": "route inconnue"})


class Router:
    def __init__(
        self,
        *,
        jupiter: Handler | None = None,
        jupiter_predict: Handler | None = None,
        kalshi: Handler | None = None,
        polymarket: Handler | None = None,
        firecrawl: Handler | None = firecrawl_handler,
        faults: dict[str, Any] | None = None,
    ) -> None:
        self.handlers: dict[str, Handler | None] = {
            "jupiter": jupiter,
            "jupiter_predict": jupiter_predict,
            "kalshi": kalshi,
            "polymarket": polymarket,
            "firecrawl": firecrawl,
        }
        self.faults = dict(faults or {})
        self.calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def transport(self) -> RouterTransport:
        return RouterTransport(self.handle)

    @staticmethod
    def platform(request: httpx.Request) -> str:
        host, path = request.url.host, request.url.path
        if host == JUPITER_HOST:
            return "jupiter_predict" if path.startswith("/prediction/") else "jupiter"
        if host in KALSHI_HOSTS:
            return "kalshi"
        if host == GAMMA_HOST:
            return "polymarket"
        if host == FIRECRAWL_HOST:
            return "firecrawl"
        return "inconnu"

    def _fault(self, platform: str, request: httpx.Request) -> Any:
        if (
            platform == "jupiter"
            and "jupiter_order" in self.faults
            and request.url.path.endswith("/swap/v2/order")
            and request.url.params.get("taker")
        ):
            return self.faults["jupiter_order"]
        return self.faults.get(platform)

    def handle(self, request: httpx.Request) -> Any:
        platform = self.platform(request)
        entry = {
            "t": time.monotonic(),
            "method": request.method,
            "host": request.url.host,
            "port": request.url.port,
            "path": request.url.path,
            "params": dict(request.url.params),
            "platform": platform,
        }
        with self._lock:
            self.calls.append(entry)
        fault = self._fault(platform, request)
        if fault == "down":
            raise httpx.ConnectError("hôte injoignable (doublure)", request=request)
        if isinstance(fault, int):
            return httpx.Response(fault, json={"error": "panne de la doublure"})
        handler = self.handlers.get(platform)
        if handler is None:
            return httpx.Response(404, json={"error": "hôte inconnu de la doublure"})
        return handler(request)

    # --- lectures pour l'oracle ----------------------------------------------------------------------

    def of(self, platform: str) -> list[dict[str, Any]]:
        with self._lock:
            return [c for c in self.calls if c["platform"] == platform]

    def methods(self) -> set[str]:
        with self._lock:
            return {c["method"] for c in self.calls}

    def platforms(self) -> set[str]:
        with self._lock:
            return {c["platform"] for c in self.calls}
