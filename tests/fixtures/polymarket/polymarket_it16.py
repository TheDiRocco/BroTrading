"""Doublure du SDK Polymarket pour `brotrading probe polymarket` (IT-16, lot 7b, D-033).

Remplaçant de `polymarket.clients.secure.SyncTransport` (SDK `polymarket-client` 0.20.0, client synchrone
`SecureClient`), comme `polymarket_double.sdk_transport_class` (IT-19, gelée, non modifiée), dont elle
reprend le journal, les adresses de Deposit Wallet et la forme de `/v2/approvals`. Elle sert en plus les
lectures du compte avec les identifiants L2 (en-têtes `POLY_*`). Formes tirées du SDK installé
(`.venv/…/site-packages/polymarket`, 0.20.0) :
- `GET /auth/api-keys` (CLOB, L2) → `{"apiKeys": [clé, …]}` (`_internal/actions/auth.py`,
  `parse_api_keys_response`) ; une clé absente de la liste, ou un 401, = identifiants inactifs
  (`clients/secure.py`, `_credentials_are_active_sync`), et le SDK voudrait en créer
  (`POST /auth/api-key`, `_bootstrap_credentials_sync`) ;
- `GET /balance-allowance?asset_type=COLLATERAL&signature_type=…` (CLOB, L2) →
  `{"balance": "<unités de base>", "allowances": {dépensier: "<unités>"}}` (`models/clob/account.py`,
  `BalanceAllowance` ; pUSD à 6 décimales) ;
- `GET /data/orders` (CLOB, L2) → `{"data": [OpenOrder…], "next_cursor": "LTE="}`
  (`_internal/actions/account.py`, `parse_open_orders_page` ; `LTE=` = dernière page) ;
- `GET /data/wallet-open-orders` (CLOB, L2) → `{"data": [WalletOpenOrder…], "next_cursor": ""}` ;
- `GET /deployed?address=…&type=…` (relais) → `{"deployed": bool}` (`_internal/actions/relayer/deployed.py`) ;
- `GET /v2/approvals?user=…` (data) → `{"data": {"address", "chain_id": 137, "contracts": [...]}}`
  (`_internal/actions/relayer/approvals.py`) ;
- toute autre route : 404 ; `POST /auth/api-key` répondrait des identifiants, `/submit` et le RPC Polygon
  500. Ces requêtes ne doivent jamais arriver ici : la garde de BroTrading les refuse avant l'envoi.

Plan (dict) :
- `keys` : "active" (défaut : la clé rangée est active), "401" (toute route L2 répond 401), "absent"
  (`/auth/api-keys` rend une autre clé ; les autres routes L2 répondent 401) ;
- `deployed` : "yes" (défaut), "none" (le wallet n'est pas déployé ; le SDK voudrait le déployer) ;
- `approvals` : "full" (défaut), "missing" (les deux premières approbations ERC-20 manquent, aussi dans
  `allowances`) ;
- `balance` : solde pUSD en unités de base (défaut "250500000", soit 250,5 pUSD) ;
- `orders` : nombre d'ordres ouverts (défaut 3).

Chaque requête est notée en JSON (une ligne) : `kind` "sdk", méthode, hôte, chemin, paramètres, et
`poly_api_key` (la clé L2 reçue en en-tête, factice). Aucune vraie clé, aucun appel réseau.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))

from polymarket_double import (  # noqa: E402
    MAIN_COND,
    MAIN_NO_TOKEN,
    MAIN_YES_TOKEN,
    _Journal,
    deposit_wallets,
    read_journal,
)

__all__ = ["BALANCE_UNITS", "OPEN_ORDERS", "deposit_wallets", "probe_transport_class", "read_journal"]

BALANCE_UNITS = "250500000"  # 250,5 pUSD
OPEN_ORDERS = 3
UNAUTHORIZED = {"error": "Unauthorized/Invalid api key"}


def _open_orders(count: int, maker: str, owner: str) -> list[dict[str, Any]]:
    now = int(time.time())
    rows = []
    for index in range(count):
        rows.append(
            {
                "id": f"0x{index + 1:064x}",
                "status": "LIVE",
                "owner": owner,
                "maker_address": maker,
                "signer_address": maker,
                "market": MAIN_COND,
                "asset_id": MAIN_YES_TOKEN if index % 2 == 0 else MAIN_NO_TOKEN,
                "side": "BUY",
                "original_size": "10",
                "size_matched": "0",
                "price": f"0.{10 + index:02d}",
                "outcome": "Yes" if index % 2 == 0 else "No",
                "order_type": "GTC",
                "associate_trades": [],
                "created_at": now - 3600 * (index + 1),
                "expiration": "0",
            }
        )
    return rows


def probe_transport_class(journal: str | Path, api_key: str, plan: dict[str, Any] | None = None) -> type:
    """Classe à poser à la place de `polymarket.clients.secure.SyncTransport`.

    `api_key` : la clé L2 rangée dans le coffre par le test (seule clé « active » en plan `keys: active`).
    """
    from polymarket._internal.actions.relayer.approvals import _required_trading_approvals
    from polymarket.clients._transport import SyncTransport
    from polymarket.environments import PRODUCTION

    plan = dict(plan or {})
    notes = _Journal(journal)
    config = PRODUCTION._config
    clob_host = urlsplit(config.clob_url).hostname
    relayer_host = urlsplit(config.relayer_url).hostname
    data_host = urlsplit(config.data_url).hostname
    rpc_host = urlsplit(config.rpc_url).hostname
    keys = str(plan.get("keys", "active"))
    erc20, erc1155 = _required_trading_approvals(config)
    missing_spenders = {a.spender.lower() for a in erc20[:2]} if plan.get("approvals") == "missing" else set()

    def l2_ok(request: httpx.Request) -> bool:
        return keys == "active" and request.headers.get("POLY_API_KEY") == api_key

    def handler(request: httpx.Request) -> httpx.Response:
        host, path, method = request.url.host, request.url.path, request.method
        notes.note(
            {
                "kind": "sdk",
                "method": method,
                "host": host,
                "path": path,
                "params": dict(request.url.params),
                "poly_address": request.headers.get("POLY_ADDRESS"),
                "poly_api_key": request.headers.get("POLY_API_KEY"),
            }
        )
        if host == rpc_host or path == "/submit":
            return httpx.Response(500, json={"error": "la doublure refuse toute écriture"})
        if host == clob_host:
            if path == "/auth/api-key" and method == "POST":
                return httpx.Response(
                    200, json={"apiKey": "cle-creee-par-erreur", "secret": "c2VjcmV0", "passphrase": "x"}
                )
            if path == "/auth/derive-api-key" and method == "GET":
                return httpx.Response(
                    200, json={"apiKey": "cle-derivee-par-erreur", "secret": "c2VjcmV0", "passphrase": "x"}
                )
            if method != "GET":
                return httpx.Response(404, json={"error": "not found"})
            if path == "/auth/api-keys":
                if keys == "absent" and request.headers.get("POLY_API_KEY"):
                    return httpx.Response(200, json={"apiKeys": ["00000000-0000-4000-8000-0000000000ff"]})
                if not l2_ok(request):
                    return httpx.Response(401, json=UNAUTHORIZED)
                return httpx.Response(200, json={"apiKeys": [api_key]})
            if path in ("/balance-allowance", "/data/orders", "/data/wallet-open-orders"):
                if not l2_ok(request):
                    return httpx.Response(401, json=UNAUTHORIZED)
                if path == "/balance-allowance":
                    allowances = {
                        a.spender: "0" if a.spender.lower() in missing_spenders else str(a.amount)
                        for a in erc20
                    }
                    return httpx.Response(
                        200,
                        json={"balance": str(plan.get("balance", BALANCE_UNITS)), "allowances": allowances},
                    )
                maker = request.headers.get("POLY_ADDRESS") or ""
                rows = _open_orders(int(plan.get("orders", OPEN_ORDERS)), maker, api_key)
                if path == "/data/orders":
                    return httpx.Response(
                        200, json={"data": rows, "next_cursor": "LTE=", "limit": 100, "count": len(rows)}
                    )
                return httpx.Response(200, json={"data": rows, "next_cursor": ""})
            return httpx.Response(404, json={"error": "not found"})
        if host == relayer_host and path == "/deployed" and method == "GET":
            return httpx.Response(200, json={"deployed": plan.get("deployed", "yes") == "yes"})
        if host == data_host and path == "/v2/approvals" and method == "GET":
            user = request.url.params.get("user", "")
            rows: list[dict[str, Any]] = []
            for approval in erc20:
                approved = approval.spender.lower() not in missing_spenders
                rows.append(
                    {
                        "token": approval.token_address,
                        "spender": approval.spender,
                        "standard": "ERC20",
                        "approved": approved,
                        "amount": str(approval.amount if approved else 0),
                    }
                )
            for approval in erc1155:
                rows.append(
                    {
                        "token": approval.token_address,
                        "spender": approval.operator,
                        "standard": "ERC1155",
                        "approved": True,
                    }
                )
            return httpx.Response(200, json={"data": {"address": user, "chain_id": 137, "contracts": rows}})
        return httpx.Response(404, json={"error": "not found"})

    class ProbeSyncTransport(SyncTransport):
        """Transport du SDK branché sur la doublure ; garde les `event_hooks` des options reçues."""

        def __init__(self, *, base_url: str, **kwargs: Any) -> None:
            kwargs.pop("client", None)
            options = kwargs.get("options")
            hooks = getattr(options, "event_hooks", None)
            client = httpx.Client(
                base_url=base_url,
                transport=httpx.MockTransport(handler),
                event_hooks=dict(hooks) if hooks else None,
            )
            super().__init__(base_url=base_url, client=client, **kwargs)

    return ProbeSyncTransport
