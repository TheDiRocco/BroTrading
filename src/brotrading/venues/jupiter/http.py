"""Client HTTP de l'API Jupiter : Swap V2 (`/order`, `/execute`) et Tokens V2 (`/search`).

Débit (O-054) :
- un limiteur partagé espace toutes les requêtes `/order` et `/search` (0,5 req/s sans clé, F-005) ;
  `/execute` a son propre limiteur, comme son quota chez Jupiter ;
- un 429 pause le limiteur pour tous les appelants : `x-ratelimit-reset` (horodatage Unix de la
  fin de la fenêtre, documenté par Jupiter) ou `Retry-After` s'ils sont donnés, sinon un recul
  exponentiel (0,5 s, 1 s, 2 s… jusqu'à 30 s) ; l'espacement minimal reste dû, même après
  `Retry-After: 0` ;
- une erreur réseau ou un 5xx sur une lecture : même recul ; le nombre d'essais est borné.

`/execute` n'est jamais relancé ici après une erreur réseau : c'est l'exécution qui décide (I4).
La clé API part dans l'en-tête `x-api-key` et n'apparaît dans aucun message.
"""

from __future__ import annotations

import asyncio
import email.utils
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from brotrading import net
from brotrading.redact import mask_secrets

BASE_URL = "https://api.jup.ag"
KEYLESS_RATE = 0.5
KEYED_RATE = 1.0
BACKOFF_START = 0.5
BACKOFF_MAX = 30.0
RETRY_AFTER_MAX = 120.0
READ_ATTEMPTS = 6
EXECUTE_429_ATTEMPTS = 3


class JupiterError(RuntimeError):
    """Réponse refusée ou illisible de Jupiter, ou abandon après des essais (message en français)."""

    def __init__(self, message: str, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class RateLimiter:
    """Espacement minimal entre deux requêtes, et pause partagée après un 429."""

    def __init__(self, rate: float) -> None:
        self.interval = 1.0 / rate
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            while True:
                delay = self._next - time.monotonic()
                if delay <= 0:
                    break
                await asyncio.sleep(delay)
            self._next = time.monotonic() + self.interval

    def pause(self, seconds: float) -> None:
        self._next = max(self._next, time.monotonic() + max(seconds, 0.0) + self.interval)


def _retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip()
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        seconds = when.timestamp() - time.time()
    return min(max(seconds, 0.0), RETRY_AFTER_MAX)


def wait_hint(headers: Any) -> float | None:
    """Attente demandée par un 429 : `x-ratelimit-reset` (doc Jupiter), sinon `Retry-After`."""
    reset = headers.get("x-ratelimit-reset")
    if reset is not None:
        try:
            when = float(reset)
        except ValueError:
            when = None
        if when is not None:
            if when > 1e12:  # millisecondes
                when /= 1000.0
            return min(max(when - time.time(), 0.0), RETRY_AFTER_MAX)
    return _retry_after(headers.get("Retry-After"))


def _backoff(failures: int) -> float:
    return min(BACKOFF_START * (2**failures), BACKOFF_MAX)


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return mask_secrets(response.text[:200])
    if isinstance(body, dict):
        for key in ("error", "errorMessage", "message"):
            if body.get(key):
                return mask_secrets(str(body[key])[:200])
    return mask_secrets(str(body)[:200])


@dataclass
class ExecuteReply:
    """Issue brute d'un `POST /execute` : statut HTTP (None si le réseau a échoué) et corps lu."""

    status: int | None
    body: dict[str, Any] = field(default_factory=dict)
    error: str = ""


class JupiterHttp:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        max_requests_per_sec: float | None = None,
        base_url: str = BASE_URL,
        timeout: float = 15.0,
    ) -> None:
        rate = max_requests_per_sec or (KEYED_RATE if api_key else KEYLESS_RATE)
        headers = {"x-api-key": api_key} if api_key else {}
        self._client = net.async_client(base_url, headers=headers, timeout=timeout)
        self._reads = RateLimiter(rate)
        self._executes = RateLimiter(max(rate, KEYED_RATE))
        self.rate = rate

    async def aclose(self) -> None:
        await self._client.aclose()

    async def order(
        self,
        *,
        input_mint: str,
        output_mint: str,
        amount: int,
        taker: str | None = None,
        slippage_bps: int | None = None,
    ) -> dict[str, Any]:
        """`GET /swap/v2/order` (ExactIn). Sans taker : une cotation, sans transaction."""
        params = {"inputMint": input_mint, "outputMint": output_mint, "amount": str(int(amount))}
        if taker:
            params["taker"] = taker
        if slippage_bps is not None:
            params["slippageBps"] = str(int(slippage_bps))
        body = await self._read("/swap/v2/order", params)
        if not isinstance(body, dict):
            raise JupiterError("/swap/v2/order : réponse illisible", body=body)
        return body

    async def search(self, query: str) -> list[dict[str, Any]]:
        """`GET /tokens/v2/search` : jetons par symbole, nom ou mint."""
        body = await self._read("/tokens/v2/search", {"query": query})
        if not isinstance(body, list):
            raise JupiterError("/tokens/v2/search : réponse illisible", body=body)
        return [item for item in body if isinstance(item, dict)]

    async def _read(self, path: str, params: dict[str, str]) -> Any:
        failures = 0
        last = ""
        for _ in range(READ_ATTEMPTS):
            await self._reads.wait()
            try:
                response = await self._client.get(path, params=params)
            except httpx.TransportError as exc:
                last = f"erreur réseau ({type(exc).__name__})"
                self._reads.pause(_backoff(failures))
                failures += 1
                continue
            if response.status_code == 429:
                last = "trop de requêtes (HTTP 429)"
                wait = wait_hint(response.headers)
                self._reads.pause(_backoff(failures) if wait is None else wait)
                failures += 1
                continue
            if response.status_code >= 500:
                last = f"HTTP {response.status_code} : {_error_text(response)}"
                self._reads.pause(_backoff(failures))
                failures += 1
                continue
            if response.status_code >= 400:
                status = response.status_code
                raise JupiterError(f"{path} : HTTP {status} : {_error_text(response)}", status=status)
            try:
                return response.json()
            except ValueError:
                status = response.status_code
                raise JupiterError(f"{path} : réponse qui n'est pas du JSON", status=status) from None
        raise JupiterError(f"{path} : abandon après {READ_ATTEMPTS} essais ({last})")

    async def execute(
        self, signed_transaction: str, request_id: str, guard: Callable[[], None] | None = None
    ) -> ExecuteReply:
        """`POST /swap/v2/execute`. Ne lève jamais, sauf `guard` : l'issue est classée par l'exécution.

        Un 429 n'a rien exécuté : on attend puis on renvoie les mêmes octets, quelques fois au plus. `guard`,
        appelée juste avant chaque essai, peut interdire l'envoi.
        """
        payload = {"signedTransaction": signed_transaction, "requestId": request_id}
        for attempt in range(EXECUTE_429_ATTEMPTS + 1):
            await self._executes.wait()
            if guard is not None:
                guard()
            try:
                response = await self._client.post("/swap/v2/execute", json=payload)
            except httpx.TransportError as exc:
                return ExecuteReply(None, error=f"erreur réseau ({type(exc).__name__})")
            if response.status_code == 429 and attempt < EXECUTE_429_ATTEMPTS:
                wait = wait_hint(response.headers)
                self._executes.pause(_backoff(attempt) if wait is None else wait)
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
