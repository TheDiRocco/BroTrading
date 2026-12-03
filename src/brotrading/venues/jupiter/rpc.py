"""Lectures d'un RPC Solana (JSON-RPC 2.0), en lecture seule.

`getBalance` donne les SOL natifs ; `getTokenAccountsByOwner` (programmes Token et Token-2022,
encodage `jsonParsed`) donne les jetons. Seuls les jetons connus de la config sont gardés.
`getSignatureStatuses` et `getBlockHeight` disent si une transaction signée a atterri, et si elle
peut encore atterrir (D-027).
"""

from __future__ import annotations

import itertools
from decimal import Decimal
from typing import Any

from brotrading import net
from brotrading.venues.jupiter.instruments import Token

TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105 - adresse publique
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105 - adresse publique
SOL_MINT = "So11111111111111111111111111111111111111112"


class RpcError(RuntimeError):
    """RPC Solana injoignable ou réponse illisible (message sans l'URL, qui peut porter une clé)."""


class SolanaRpc:
    def __init__(self, url: str, timeout: float = 15.0) -> None:
        self._url = url
        self._ids = itertools.count(1)
        self._client = net.async_client(timeout=timeout)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, params: list[Any]) -> Any:
        payload = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params}
        try:
            response = await self._client.post(self._url, json=payload)
        except Exception as exc:  # noqa: BLE001 - toute panne réseau devient une RpcError lisible
            raise RpcError(f"RPC Solana injoignable ({type(exc).__name__})") from None
        if response.status_code != 200:
            raise RpcError(f"RPC Solana : HTTP {response.status_code} sur {method}")
        try:
            body = response.json()
        except ValueError:
            raise RpcError(f"RPC Solana : réponse illisible sur {method}") from None
        if not isinstance(body, dict) or "error" in body or "result" not in body:
            error = body.get("error") if isinstance(body, dict) else None
            message = error.get("message") if isinstance(error, dict) else "réponse illisible"
            raise RpcError(f"RPC Solana : {method} : {message}")
        return body["result"]

    async def signature_status(self, signature: str) -> dict[str, Any] | None:
        """Statut d'une transaction (`slot`, `err`, `confirmationStatus`), ou None si inconnue du RPC."""
        result = await self._call("getSignatureStatuses", [[signature], {"searchTransactionHistory": True}])
        try:
            found = result["value"][0]
        except (KeyError, IndexError, TypeError):
            raise RpcError("RPC Solana : getSignatureStatuses : réponse illisible") from None
        if found is not None and not isinstance(found, dict):
            raise RpcError("RPC Solana : getSignatureStatuses : réponse illisible")
        return found

    async def block_height(self) -> int:
        """Hauteur de bloc courante (engagement « confirmed »)."""
        result = await self._call("getBlockHeight", [{"commitment": "confirmed"}])
        if isinstance(result, bool) or not isinstance(result, int):
            raise RpcError("RPC Solana : getBlockHeight : réponse illisible")
        return result

    async def balances(self, owner: str, tokens: list[Token]) -> dict[str, Decimal]:
        """Solde total de chaque jeton demandé (0 s'il n'y a aucun compte)."""
        by_mint = {token.mint: token for token in tokens}
        units: dict[str, int] = {token.symbol: 0 for token in tokens}
        result = await self._call("getBalance", [owner, {"commitment": "confirmed"}])
        lamports = result.get("value") if isinstance(result, dict) else result
        sol = by_mint.get(SOL_MINT)
        if sol is not None:
            units[sol.symbol] += int(lamports or 0)
        for program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
            result = await self._call(
                "getTokenAccountsByOwner",
                [owner, {"programId": program}, {"encoding": "jsonParsed", "commitment": "confirmed"}],
            )
            for account in (result or {}).get("value", []) or []:
                try:
                    info = account["account"]["data"]["parsed"]["info"]
                    token = by_mint.get(info["mint"])
                    amount = int(info["tokenAmount"]["amount"])
                except (KeyError, TypeError, ValueError):
                    continue
                if token is not None:
                    units[token.symbol] += amount
        return {token.symbol: token.from_units(units[token.symbol]) for token in tokens}
