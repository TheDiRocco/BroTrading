"""Client HTTP de Kalshi (`/trade-api/v2`), D-026.

Hôtes : production `external-api.kalshi.com`, démo `external-api.demo.kalshi.co`. La lecture publique
(papier, `markets kalshi`) passe par la production, sans clé ; en live, tout suit `environment`.

Seuls les chemins `/portfolio/*` sont signés (`KalshiSigner`), juste avant chaque envoi : l'horodatage
reste frais même après une attente du limiteur. Un seul limiteur par client espace toutes les requêtes
(données et ordres) ; un 429 le met en pause pour tous.

Lectures (`_read`) : nouveaux essais bornés sur réseau, 429 et 5xx. Envois et lectures de suivi
(`once`) : un seul envoi, jamais de nouvel essai ; l'issue est classée par l'exécution (I4). `once`
dit si la requête a pu partir : une signature impossible, un échec de connexion ou un `ConnectTimeout`
n'ont rien envoyé (D-032, M1). Sa garde (`guard`) passe juste après l'attente du limiteur, avant la
signature et l'envoi (D-032, m1). Ni l'identifiant de clé ni la signature n'apparaissent dans un
message.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from brotrading import net
from brotrading.redact import mask_secrets
from brotrading.venues.jupiter.http import RateLimiter, _backoff, wait_hint
from brotrading.venues.kalshi.auth import KalshiSigner

PROD_URL = "https://external-api.kalshi.com/trade-api/v2"
DEMO_URL = "https://external-api.demo.kalshi.co/trade-api/v2"
DEFAULT_RATE = 10.0
READ_ATTEMPTS = 6
SEARCH_PAGES = 5
PAGE_LIMIT = 200
SUBACCOUNT = 0


def base_url(environment: str) -> str:
    return PROD_URL if environment == "production" else DEMO_URL


class KalshiError(RuntimeError):
    """Réponse refusée ou illisible de Kalshi, ou abandon après des essais (message en français)."""

    def __init__(self, message: str, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


@dataclass
class Reply:
    """Issue brute d'un envoi unique : statut HTTP (None si le réseau a échoué) et corps JSON lu."""

    status: int | None
    body: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    readable: bool = True  # faux si le corps n'est pas un objet JSON
    sent: bool = True  # faux si rien n'a pu partir (signature impossible, connexion jamais établie)


def error_text(response: httpx.Response) -> str:
    """Message d'erreur de Kalshi : `{error: {code, message}}`, `{code, message}` ou `{error: "…"}`."""
    try:
        body = response.json()
    except ValueError:
        return mask_secrets(response.text[:200])
    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict):
            parts = [str(error[key]) for key in ("code", "message") if error.get(key)]
            if parts:
                return mask_secrets(" : ".join(parts)[:200])
        elif error:
            return mask_secrets(str(error)[:200])
    return mask_secrets(str(body)[:200])


class KalshiHttp:
    def __init__(
        self,
        base: str = PROD_URL,
        signer: KalshiSigner | None = None,
        *,
        max_requests_per_sec: float | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.rate = max_requests_per_sec or DEFAULT_RATE
        self.host = urlsplit(base).hostname or ""
        self._prefix = urlsplit(base).path.rstrip("/")
        self._client = net.async_client(base, timeout=timeout)
        self._limiter = RateLimiter(self.rate)
        self._signer = signer

    def __repr__(self) -> str:
        return f"KalshiHttp({self.host}, signée={self._signer is not None})"

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(self, method: str, path: str) -> dict[str, str]:
        if not path.startswith("/portfolio"):
            return {}
        if self._signer is None:
            raise KalshiError(f"{path} : requête privée sans clé d'API Kalshi")
        return self._signer.headers(method, self._prefix + path)

    async def _send(
        self, method: str, path: str, params: dict[str, Any] | None, payload: dict[str, Any] | None
    ) -> httpx.Response:
        await self._limiter.wait()
        headers = self._headers(method, path)  # signé après l'attente : horodatage frais
        return await self._client.request(method, path, params=params, json=payload, headers=headers)

    # --- lectures avec nouveaux essais ---------------------------------------------------------------

    async def _read(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        failures = 0
        last = ""
        for _ in range(READ_ATTEMPTS):
            try:
                response = await self._send("GET", path, params, None)
            except httpx.TransportError as exc:
                last = f"erreur réseau ({type(exc).__name__})"
                self._limiter.pause(_backoff(failures))
                failures += 1
                continue
            status = response.status_code
            if status == 429:
                last = "trop de requêtes (HTTP 429)"
                wait = wait_hint(response.headers)
                self._limiter.pause(_backoff(failures) if wait is None else max(wait, _backoff(failures)))
                failures += 1
                continue
            if status >= 500:
                last = f"HTTP {status} : {error_text(response)}"
                self._limiter.pause(_backoff(failures))
                failures += 1
                continue
            if status >= 400:
                raise KalshiError(f"{path} : HTTP {status} : {error_text(response)}", status=status)
            try:
                body = response.json()
            except ValueError:
                raise KalshiError(f"{path} : réponse qui n'est pas du JSON", status=status) from None
            if not isinstance(body, dict):
                raise KalshiError(f"{path} : réponse illisible", status=status, body=body)
            return body
        raise KalshiError(f"{path} : abandon après {READ_ATTEMPTS} essais ({last})")

    async def market(self, ticker: str) -> dict[str, Any]:
        body = await self._read(f"/markets/{ticker}")
        market = body.get("market")
        if not isinstance(market, dict):
            raise KalshiError(f"/markets/{ticker} : marché absent de la réponse", body=body)
        return market

    async def orderbook(self, ticker: str) -> dict[str, Any]:
        body = await self._read(f"/markets/{ticker}/orderbook", {"depth": "0"})
        book = body.get("orderbook_fp")
        return book if isinstance(book, dict) else {}

    async def markets_page(self, cursor: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
        params: dict[str, Any] = {"status": "open", "limit": str(PAGE_LIMIT)}
        if cursor:
            params["cursor"] = cursor
        body = await self._read("/markets", params)
        markets = body.get("markets")
        rows = [m for m in markets if isinstance(m, dict)] if isinstance(markets, list) else []
        following = body.get("cursor")
        return rows, (str(following) if following else None)

    @staticmethod
    def _shard(exchange_index: int) -> dict[str, Any]:
        return {"subaccount": str(SUBACCOUNT), "exchange_index": str(exchange_index)}

    async def balance(self, exchange_index: int) -> dict[str, Any]:
        return await self._read("/portfolio/balance", self._shard(exchange_index))

    async def positions(self, exchange_index: int) -> list[dict[str, Any]]:
        body = await self._read("/portfolio/positions", {"limit": "1000", **self._shard(exchange_index)})
        rows = body.get("market_positions")
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    async def resting_orders(self, exchange_index: int) -> list[dict[str, Any]]:
        """Ordres au repos (une seule lecture : un simple signalement ne retarde pas la connexion)."""
        params = {"status": "resting", "limit": "1000", **self._shard(exchange_index)}
        reply = await self.once("GET", "/portfolio/orders", params)
        rows = reply.body.get("orders") if reply.status == 200 and reply.readable else None
        if not isinstance(rows, list):
            why = reply.error or f"HTTP {reply.status}"
            raise KalshiError(f"/portfolio/orders : {why}", status=reply.status)
        return [r for r in rows if isinstance(r, dict)]

    # --- envois uniques ----------------------------------------------------------------------------

    async def once(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        guard: Callable[[], None] | None = None,
    ) -> Reply:
        """Un seul envoi, sans nouvel essai (même sur 429). Ne lève que si `guard` lève : la garde passe
        après l'attente du limiteur, juste avant la signature et l'envoi, et peut encore tout arrêter."""
        await self._limiter.wait()
        if guard is not None:
            guard()
        try:
            headers = self._headers(method, path)  # signé après l'attente : horodatage frais
        except Exception as exc:  # noqa: BLE001 - signature impossible : rien n'est parti
            why = str(exc) if isinstance(exc, KalshiError) else f"signature impossible ({type(exc).__name__})"
            return Reply(None, error=mask_secrets(why), sent=False)
        try:
            response = await self._client.request(method, path, params=params, json=payload, headers=headers)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            return Reply(None, error=f"connexion impossible ({type(exc).__name__})", sent=False)
        except httpx.TransportError as exc:
            return Reply(None, error=f"erreur réseau ({type(exc).__name__})")
        if response.status_code == 429:
            wait = wait_hint(response.headers)
            self._limiter.pause(_backoff(0) if wait is None else wait)
        try:
            body = response.json()
        except ValueError:
            body = None
        readable = isinstance(body, dict)
        error = "" if response.status_code < 400 else error_text(response)
        return Reply(response.status_code, body if readable else {}, error, readable)

    async def create_order(self, payload: dict[str, Any], guard: Callable[[], None] | None = None) -> Reply:
        return await self.once("POST", "/portfolio/events/orders", payload=payload, guard=guard)

    async def cancel_order(self, order_id: str, ticker: str, exchange_index: int) -> Reply:
        params = {**self._shard(exchange_index), "market_ticker": ticker}
        return await self.once("DELETE", f"/portfolio/events/orders/{order_id}", params)

    async def order(self, order_id: str) -> Reply:
        return await self.once("GET", f"/portfolio/orders/{order_id}")

    async def orders_for(
        self, ticker: str, exchange_index: int, min_ts: int | None = None, cursor: str | None = None
    ) -> Reply:
        """Une page des ordres du ticker, créés depuis `min_ts` (secondes Unix) si donné."""
        params = {"ticker": ticker, "limit": str(PAGE_LIMIT), **self._shard(exchange_index)}
        if min_ts is not None:
            params["min_ts"] = str(min_ts)
        if cursor:
            params["cursor"] = cursor
        return await self.once("GET", "/portfolio/orders", params)

    async def fills_for(self, order_id: str, exchange_index: int) -> Reply:
        params = {"order_id": order_id, "limit": "1000", **self._shard(exchange_index)}
        return await self.once("GET", "/portfolio/fills", params)
