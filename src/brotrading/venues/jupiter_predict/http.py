"""Client HTTP de Jupiter Prediction (`https://api.jup.ag/prediction/v1`, clé `x-api-key`).

Sans clé, l'API accepte les lectures à 0,5 requête par seconde (vérifié le 2026-12-22) : assez pour suivre une
série de tours en papier.

Débit (O-087) : un seul limiteur par plateforme espace toutes les requêtes ; un 429 le met en pause
pour tous (`Retry-After`, sinon recul exponentiel), comme le client Swap du lot 3.

Lectures de données (`/markets`, `/orderbook`, `/events`, `/positions`, `/history`) : nouveaux
essais bornés sur réseau, 429 et 5xx. Écritures (`POST /orders`, `DELETE /positions`, `/execute`)
et lecture du statut d'un ordre : un seul envoi, sauf un 429 (rien n'a été fait) ; l'issue est
classée par l'exécution (I4). La clé n'apparaît dans aucun message.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from brotrading import net
from brotrading.venues.jupiter.http import (
    EXECUTE_429_ATTEMPTS,
    KEYED_RATE,
    KEYLESS_RATE,
    READ_ATTEMPTS,
    ExecuteReply,
    JupiterError,
    RateLimiter,
    _backoff,
    _error_text,
    wait_hint,
)

BASE_URL = "https://api.jup.ag/prediction/v1"
TOKENS_URL = "https://api.jup.ag/tokens/v2/search"  # même hôte, même clé, même quota
TOKENS_TIMEOUT_SECS = 5.0
SEARCH_LIMIT = 10
Guard = Callable[[], None]


class PredictHttp:
    def __init__(
        self,
        api_key: str | None,
        *,
        max_requests_per_sec: float | None = None,
        base_url: str = BASE_URL,
        timeout: float = 15.0,
    ) -> None:
        self.rate = max_requests_per_sec or (KEYED_RATE if api_key else KEYLESS_RATE)
        headers = {"x-api-key": api_key} if api_key else {}
        self._client = net.async_client(base_url, headers=headers, timeout=timeout)
        self._limiter = RateLimiter(self.rate)

    async def aclose(self) -> None:
        await self._client.aclose()

    # --- lectures ----------------------------------------------------------------------------------

    async def _read(self, path: str, params: dict[str, str] | None = None) -> Any:
        failures = 0
        last = ""
        for _ in range(READ_ATTEMPTS):
            await self._limiter.wait()
            try:
                response = await self._client.get(path, params=params)
            except httpx.TransportError as exc:
                last = f"erreur réseau ({type(exc).__name__})"
                self._limiter.pause(_backoff(failures))
                failures += 1
                continue
            if response.status_code == 429:
                last = "trop de requêtes (HTTP 429)"
                wait = wait_hint(response.headers)
                self._limiter.pause(_backoff(failures) if wait is None else wait)
                failures += 1
                continue
            if response.status_code >= 500:
                last = f"HTTP {response.status_code} : {_error_text(response)}"
                self._limiter.pause(_backoff(failures))
                failures += 1
                continue
            if response.status_code >= 400:
                status = response.status_code
                raise JupiterError(f"{path} : HTTP {status} : {_error_text(response)}", status=status)
            try:
                return response.json()
            except ValueError:
                raise JupiterError(
                    f"{path} : réponse qui n'est pas du JSON", status=response.status_code
                ) from None
        raise JupiterError(f"{path} : abandon après {READ_ATTEMPTS} essais ({last})")

    async def _read_dict(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        body = await self._read(path, params)
        if not isinstance(body, dict):
            raise JupiterError(f"{path} : réponse illisible", body=body)
        return body

    async def _read_list(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        body = await self._read_dict(path, params)
        data = body.get("data")
        if not isinstance(data, list):
            raise JupiterError(f"{path} : liste `data` absente", body=body)
        return [item for item in data if isinstance(item, dict)]

    async def market(self, market_id: str) -> dict[str, Any]:
        return await self._read_dict(f"/markets/{market_id}")

    async def orderbook(self, market_id: str) -> dict[str, Any] | None:
        """Carnet du marché, ou None si Jupiter n'en donne pas (`null`)."""
        body = await self._read(f"/orderbook/{market_id}")
        return body if isinstance(body, dict) else None

    async def trading_active(self) -> bool:
        body = await self._read_dict("/trading-status")
        return body.get("trading_active") is True

    async def search_events(self, query: str, limit: int = SEARCH_LIMIT) -> list[dict[str, Any]]:
        return await self._read_list("/events/search", {"query": query, "limit": str(limit)})

    async def timed_events(self, asset: str, tag: str) -> list[dict[str, Any]]:
        """Tours passés, en cours et à venir, marchés compris. La première route n'est pas documentée ; si
        elle disparaît, la route documentée donne au moins le tour en cours."""
        try:
            return await self._read_list("/events/crypto/timed", {"subcategory": asset, "tags": tag})
        except JupiterError as exc:
            if exc.status not in (400, 404):
                raise
        return await self._read_list("/events", {
            "provider": "polymarket", "category": "crypto", "subcategory": asset, "tags": tag,
            "filter": "live", "includeMarkets": "true", "start": "0", "end": "10",
        })

    async def token(self, mint: str) -> Any:
        """Le jeton `mint` et ses statistiques, ou None. Un seul essai, et aucune pause commune, même après un
        429 : cette donnée d'étude ne doit jamais retenir le carnet, qui verra lui-même son quota."""
        await self._limiter.wait()
        try:
            response = await self._client.get(TOKENS_URL, params={"query": mint}, timeout=TOKENS_TIMEOUT_SECS)
        except httpx.TransportError as exc:
            raise JupiterError(f"erreur réseau ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise JupiterError(f"HTTP {response.status_code}", status=response.status_code)
        try:
            body = response.json()
        except ValueError:
            raise JupiterError("réponse qui n'est pas du JSON", status=200) from None
        found = body if isinstance(body, list) else []
        return next((item for item in found if isinstance(item, dict) and item.get("id") == mint), None)

    async def event_markets(self, event_id: str) -> list[dict[str, Any]]:
        return await self._read_list(f"/events/{event_id}/markets")

    async def positions(
        self, owner: str, market_id: str | None = None, is_yes: bool | None = None
    ) -> list[dict[str, Any]]:
        params = {"ownerPubkey": owner}
        if market_id is not None:
            params["marketId"] = market_id
        if is_yes is not None:
            params["isYes"] = "true" if is_yes else "false"
        return await self._read_list("/positions", params)

    async def history(self, owner: str, position_pubkey: str) -> list[dict[str, Any]]:
        return await self._read_list("/history", {"ownerPubkey": owner, "positionPubkey": position_pubkey})

    # --- envois uniques ----------------------------------------------------------------------------

    async def _once(
        self, method: str, path: str, payload: dict[str, Any] | None = None, guard: Guard | None = None
    ) -> ExecuteReply:
        """Un envoi (et de nouveaux essais sur 429 seulement). Ne lève jamais, sauf `guard` : appelée après
        chaque attente, juste avant chaque essai, elle peut interdire l'envoi."""
        for attempt in range(EXECUTE_429_ATTEMPTS + 1):
            await self._limiter.wait()
            if guard is not None:
                guard()
            try:
                response = await self._client.request(method, path, json=payload)
            except httpx.TransportError as exc:
                return ExecuteReply(None, error=f"erreur réseau ({type(exc).__name__})")
            if response.status_code == 429 and attempt < EXECUTE_429_ATTEMPTS:
                wait = wait_hint(response.headers)
                self._limiter.pause(_backoff(attempt) if wait is None else wait)
                continue
            try:
                body = response.json()
            except ValueError:
                body = {}
            if not isinstance(body, dict):
                body = {}
            error = "" if response.status_code < 400 else _error_text(response)
            return ExecuteReply(response.status_code, body, error)
        return ExecuteReply(429, error="trop de requêtes (HTTP 429)")

    async def create_order(self, payload: dict[str, Any], guard: Guard | None = None) -> ExecuteReply:
        return await self._once("POST", "/orders", payload, guard)

    async def close_position(self, position_pubkey: str, owner: str) -> ExecuteReply:
        return await self._once("DELETE", f"/positions/{position_pubkey}", {"ownerPubkey": owner})

    async def execute(
        self, signed_transaction: str, context: Any, request_id: str, guard: Guard | None = None
    ) -> ExecuteReply:
        payload = {"signedTransaction": signed_transaction, "context": context, "requestId": request_id}
        return await self._once("POST", "/execute", payload, guard)

    async def order_status(self, order_pubkey: str) -> ExecuteReply:
        return await self._once("GET", f"/orders/status/{order_pubkey}")
