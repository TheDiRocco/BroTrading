"""Doublures Polymarket pour IT-11 et IT-19 (D-029). Aucun appel réseau réel, aucune vraie clé.

Trois doublures, toutes notées en JSON (une ligne par requête) dans un journal :

1. `install_venue(journal, plan)` : faux serveur local pour le client de données Rust de Nautilus
   (papier et live, D-029), branché par `brotrading.venues.polymarket.ENDPOINTS`
   (`http`, `gamma`, `data_api`, `ws`). Formes tirées de `preuves/lot6/API_POLYMARKET.md` et de
   l'essai `preuves/lot6/spike_pm.py` :
   - Gamma `GET /markets/keyset?condition_ids=…&limit=100` → `{markets: [...], next_cursor: null}` ;
   - CLOB `GET /book?token_id=` → carnet ; `GET /version` → `{version: 2}` ;
   - WebSocket `/ws/market` : abonnement `{"assets_ids": [...], "type": "market", ...}` puis
     `{"assets_ids": [...], "operation": "subscribe", ...}` ; réponse : un événement `book` par jeton
     connu (liste JSON), bids et asks en `{price, size}` texte.
   Plan : `missing` (identifiants de condition que Gamma ne rend pas), `books`
   ({jeton: [bid, taille, ask, taille]}).

2. `search_transport(journal, plan)` : `httpx.MockTransport` de Gamma `GET /public-search`
   (`gamma-api.polymarket.com`), pour `markets polymarket`, à poser dans `brotrading.net.TRANSPORT`.
   Plan : `search` = "ok" (défaut), "empty", "500".

3. `sdk_transport_class(journal, plan)` : remplaçant de `polymarket.clients.secure.SyncTransport` (SDK
   `polymarket-client` 0.20.0, client synchrone `SecureClient`) : chaque transport du SDK passe par un
   `httpx.MockTransport`. Plan :
   - `deployed` : "beacon" (défaut : le Deposit Wallet courant est déployé, l'ancien UUPS non),
     "none" (aucun déployé) ;
   - `auth` : "200" (défaut : clé créée), "400" (clé existante → `GET /auth/derive-api-key`), "403"
     (région bloquée), "500" ;
   - `approvals` : "full" (défaut), "missing" (deux approbations ERC-20 manquantes), "500".
   Tout appel au relais `/submit` ou au RPC Polygon est noté (et répondu 500) : `setup` ne doit en faire
   aucun (D-029).
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

# Identifiants de condition construits à l'exécution (ils ont la forme d'une clé EVM, mais sont publics).
MAIN_COND = "0x" + "c0de" * 16
FINE_COND = "0x" + "f1e2" * 16
CLOSED_COND = "0x" + "dead" * 16
PAUSED_COND = "0x" + "a5a5" * 16
V3_COND = "0x" + "b3b3" * 16
NOVERSION_COND = "0x" + "e0e0" * 16

# MAIN est en protocole v2 : l'instrument suit `positionIds`, jamais `clobTokenIds` (DOC:19-22).
MAIN_YES_TOKEN = "859200000273234893217704100561460298679196827126852708541873133663178194944"
MAIN_NO_TOKEN = "859200000273234893217704100561460298679196827126852708541873133663178194945"
MAIN_YES_CLOB = "104239898410101998238478452719126393432271183186722718209337946318012173875"
MAIN_NO_CLOB = "71183960338611024566123590213402417104829123401944010281812403810711013351"
FINE_YES_TOKEN = "11111111111111111111111111111111111111111111111111111111111111111111111111"
FINE_NO_TOKEN = "22222222222222222222222222222222222222222222222222222222222222222222222222"


def iid(cond: str, token: str) -> str:
    return f"{cond}-{token}.POLYMARKET"


MAIN_YES = iid(MAIN_COND, MAIN_YES_TOKEN)
MAIN_NO = iid(MAIN_COND, MAIN_NO_TOKEN)
FINE_YES = iid(FINE_COND, FINE_YES_TOKEN)
FINE_NO = iid(FINE_COND, FINE_NO_TOKEN)

# Carnets par défaut (bid, taille, ask, taille).
BOOKS = {
    MAIN_YES_TOKEN: ("0.40", "100", "0.45", "50"),
    MAIN_NO_TOKEN: ("0.54", "80", "0.58", "60"),
    FINE_YES_TOKEN: ("0.123", "200", "0.127", "150"),
    FINE_NO_TOKEN: ("0.871", "90", "0.876", "70"),
}


def _market(
    cond: str,
    question: str,
    version: str | None,
    clob: list[str],
    positions: list[str] | None,
    tick: float,
    slug: str,
    *,
    active: bool = True,
    closed: bool = False,
    accepting: bool = True,
    prices: tuple[str, str] = ("0.45", "0.55"),
) -> dict[str, Any]:
    market: dict[str, Any] = {
        "id": str(abs(hash(cond)) % 10_000_000),
        "question": question,
        "conditionId": cond,
        "slug": slug,
        "outcomes": json.dumps(["Yes", "No"]),
        "outcomePrices": json.dumps(list(prices)),
        "clobTokenIds": json.dumps(clob),
        "active": active,
        "closed": closed,
        "acceptingOrders": accepting,
        "orderPriceMinTickSize": tick,
        "orderMinSize": 5,
        "negRisk": False,
        "startDate": "2026-01-01T00:00:00Z",
        "endDate": "2027-06-30T00:00:00Z",
    }
    if version is not None:
        market["version"] = version
    if positions is not None:
        market["positionIds"] = positions
    return market


MAIN_MARKET = _market(
    MAIN_COND,
    "Will the BroTrading test market resolve Yes?",
    "v2",
    [MAIN_YES_CLOB, MAIN_NO_CLOB],
    [MAIN_YES_TOKEN, MAIN_NO_TOKEN],
    0.01,
    "brotrading-test-market",
)
FINE_MARKET = _market(
    FINE_COND,
    "Will the fine-tick test market resolve Yes?",
    "v1",
    [FINE_YES_TOKEN, FINE_NO_TOKEN],
    None,
    0.001,
    "fine-tick-test-market",
    prices=("0.127", "0.873"),
)
CLOSED_MARKET = _market(
    CLOSED_COND, "Closed test market?", "v1", ["31", "32"], None, 0.01, "closed-test", closed=True
)
PAUSED_MARKET = _market(
    PAUSED_COND, "Paused test market?", "v1", ["41", "42"], None, 0.01, "paused-test", accepting=False
)
V3_MARKET = _market(
    V3_COND, "Future protocol test market?", "v3", ["51", "52"], ["53", "54"], 0.01, "v3-test"
)
NOVERSION_MARKET = _market(
    NOVERSION_COND, "Unversioned test market?", None, ["61", "62"], None, 0.01, "nov-test"
)

VENUE_MARKETS = [MAIN_MARKET, FINE_MARKET]
SEARCH_MARKETS = [MAIN_MARKET, FINE_MARKET, CLOSED_MARKET, PAUSED_MARKET, V3_MARKET, NOVERSION_MARKET]


def read_journal(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class _Journal:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def note(self, entry: dict[str, Any]) -> None:
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")


# --- 1. faux serveur pour le client Rust de Nautilus ---------------------------------------------------


def _book(token: str, books: dict[str, Any]) -> dict[str, Any]:
    bid, bid_size, ask, ask_size = books.get(token) or BOOKS[token]
    cond = MAIN_COND if token in (MAIN_YES_TOKEN, MAIN_NO_TOKEN) else FINE_COND
    return {
        "event_type": "book",
        "market": cond,
        "asset_id": token,
        "bids": [{"price": bid, "size": bid_size}],
        "asks": [{"price": ask, "size": ask_size}],
        "timestamp": str(int(time.time() * 1000)),
        "hash": "0xab",
    }


def install_venue(journal: str | Path, plan: dict[str, Any] | None = None) -> dict[str, str]:
    """Démarre le faux serveur (HTTP et WebSocket) et y branche BroTrading. Rend les adresses."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from websockets.asyncio.server import serve

    plan = dict(plan or {})
    missing = set(plan.get("missing", []))
    books = {k: tuple(v) for k, v in plan.get("books", {}).items()}
    notes = _Journal(journal)
    known = {token for token in BOOKS}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_GET(self) -> None:  # noqa: N802 - nom imposé
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            notes.note({"kind": "http", "method": "GET", "path": url.path, "query": query})
            if url.path.startswith("/markets"):
                wanted: set[str] = set()
                for value in query.get("condition_ids", []):
                    wanted.update(v for v in value.split(",") if v)
                rows = [
                    m
                    for m in VENUE_MARKETS
                    if m["conditionId"] not in missing and (not wanted or m["conditionId"] in wanted)
                ]
                body: Any = {"markets": rows, "next_cursor": None} if "keyset" in url.path else rows
            elif url.path == "/book":
                token = query.get("token_id", [""])[0]
                if token not in known:
                    self._reply(404, {"error": "No orderbook exists for the requested token id"})
                    return
                body = {k: v for k, v in _book(token, books).items() if k != "event_type"}
            elif url.path == "/version":
                body = {"version": 2}
            else:
                self._reply(404, {"error": "not found"})
                return
            self._reply(200, body)

        def _reply(self, status: int, body: Any) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    http_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http_server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{http_server.server_address[1]}"

    ready: dict[str, int] = {}

    async def on_connection(connection: Any) -> None:
        notes.note({"kind": "ws_open", "path": connection.request.path})
        async for message in connection:
            if message == "PING":
                await connection.send("PONG")
                continue
            try:
                payload = json.loads(message)
            except ValueError:
                continue
            notes.note({"kind": "ws", "message": payload})
            if payload.get("operation") == "unsubscribe":
                continue
            events = [_book(t, books) for t in payload.get("assets_ids", []) if t in known]
            if events:
                await connection.send(json.dumps(events))

    def ws_thread() -> None:
        async def main() -> None:
            async with serve(on_connection, "127.0.0.1", 0) as server:
                ready["port"] = list(server.sockets)[0].getsockname()[1]
                await asyncio.Future()

        asyncio.run(main())

    threading.Thread(target=ws_thread, daemon=True).start()
    deadline = time.monotonic() + 10
    while "port" not in ready:
        if time.monotonic() > deadline:
            raise RuntimeError("faux serveur WebSocket Polymarket : démarrage impossible")
        time.sleep(0.02)
    endpoints = {
        "http": base,
        "gamma": base,
        "data_api": base,
        "ws": f"ws://127.0.0.1:{ready['port']}/ws/market",
    }

    for name in ("NO_PROXY", "no_proxy"):
        current = os.environ.get(name, "")
        os.environ[name] = ",".join(part for part in (current, "127.0.0.1", "localhost") if part)

    import brotrading.venues.polymarket as polymarket

    polymarket.ENDPOINTS.clear()
    polymarket.ENDPOINTS.update(endpoints)
    return endpoints


# --- 2. recherche Gamma (markets polymarket) -----------------------------------------------------------

GAMMA_HOST = "gamma-api.polymarket.com"


def search_transport(journal: str | Path, plan: dict[str, Any] | None = None) -> httpx.MockTransport:
    plan = dict(plan or {})
    notes = _Journal(journal)

    def handler(request: httpx.Request) -> httpx.Response:
        notes.note(
            {
                "kind": "search",
                "host": request.url.host,
                "path": request.url.path,
                "params": dict(request.url.params),
                "auth_headers": sorted(h for h in request.headers if h.lower().startswith(("poly", "auth"))),
            }
        )
        if request.url.host != GAMMA_HOST or request.url.path != "/public-search":
            return httpx.Response(404, json={"error": "not found"})
        mode = plan.get("search", "ok")
        if mode == "500":
            return httpx.Response(500, json={"error": "internal error"})
        if mode == "empty":
            return httpx.Response(
                200, json={"events": [], "pagination": {"hasMore": False, "totalResults": 0}}
            )
        event = {
            "id": "777",
            "title": "BroTrading test event",
            "slug": "brotrading-test-event",
            "markets": SEARCH_MARKETS,
        }
        return httpx.Response(
            200, json={"events": [event], "pagination": {"hasMore": False, "totalResults": 1}}
        )

    return httpx.MockTransport(handler)


# --- 3. SDK officiel (polymarket setup) ----------------------------------------------------------------

API_KEY = "a1b2c3d4-0000-4000-8000-00000000c0de"  # secret-scan: allow faux identifiant de test
API_SECRET = "c2VjcmV0LWR1LXRlc3QtcG9seW1hcmtldA=="  # secret-scan: allow faux identifiant de test
API_PASSPHRASE = "phrase-de-passe-de-test"  # secret-scan: allow faux identifiant de test
DERIVED_KEY = "a1b2c3d4-1111-4000-8000-00000000beef"  # secret-scan: allow faux identifiant de test
DERIVED_SECRET = "c2VjcmV0LWRlcml2ZS1kdS10ZXN0"  # secret-scan: allow faux identifiant de test
DERIVED_PASSPHRASE = "phrase-derivee-de-test"  # secret-scan: allow faux identifiant de test


def deposit_wallets(signer: str) -> tuple[str, str]:
    """(Deposit Wallet courant, ancien Deposit Wallet UUPS) du signataire, calculés par le SDK."""
    from polymarket._internal import wallet as sdk_wallet
    from polymarket.environments import PRODUCTION

    config = PRODUCTION._config
    beacon = sdk_wallet.derive_beacon_deposit_wallet_address(signer, config.wallet_derivation)
    legacy = sdk_wallet.derive_uups_deposit_wallet_address(signer, config.wallet_derivation)
    return str(beacon), str(legacy)


def sdk_transport_class(journal: str | Path, plan: dict[str, Any] | None = None) -> type:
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

    def handler(request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        notes.note(
            {
                "kind": "sdk",
                "method": request.method,
                "host": host,
                "path": path,
                "params": dict(request.url.params),
                "poly_address": request.headers.get("POLY_ADDRESS"),
            }
        )
        if host == relayer_host and path == "/deployed":
            mode = plan.get("deployed", "beacon")
            address = request.url.params.get("address", "")
            deployed = mode == "beacon" and address.lower() not in LEGACY_SEEN
            return httpx.Response(200, json={"deployed": deployed})
        if host == clob_host and path == "/auth/api-key" and request.method == "POST":
            mode = str(plan.get("auth", "200"))
            if mode == "400":
                return httpx.Response(400, json={"error": "Could not create api key"})
            if mode == "403":
                return httpx.Response(403, json={"error": "Trading restricted in your region"})
            if mode == "500":
                return httpx.Response(500, json={"error": "internal error"})
            return httpx.Response(
                200, json={"apiKey": API_KEY, "secret": API_SECRET, "passphrase": API_PASSPHRASE}
            )
        if host == clob_host and path == "/auth/derive-api-key":
            return httpx.Response(
                200, json={"apiKey": DERIVED_KEY, "secret": DERIVED_SECRET, "passphrase": DERIVED_PASSPHRASE}
            )
        if host == data_host and path == "/v2/approvals":
            mode = plan.get("approvals", "full")
            if mode == "500":
                return httpx.Response(500, json={"error": "internal error"})
            user = request.url.params.get("user", "")
            erc20, erc1155 = _required_trading_approvals(config)
            rows = []
            for index, approval in enumerate(erc20):
                approved = not (mode == "missing" and index < 2)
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
        if host == rpc_host or path == "/submit":
            return httpx.Response(500, json={"error": "la doublure refuse toute écriture"})
        return httpx.Response(404, json={"error": "not found"})

    class FakeSyncTransport(SyncTransport):
        def __init__(self, *, base_url: str, **kwargs: Any) -> None:
            kwargs.pop("client", None)
            client = httpx.Client(base_url=base_url, transport=httpx.MockTransport(handler))
            super().__init__(base_url=base_url, client=client, **kwargs)

    return FakeSyncTransport


# Adresses « anciennes » (UUPS) jamais déployées : remplies par `expect_signer`.
LEGACY_SEEN: set[str] = set()


def expect_signer(signer: str) -> tuple[str, str]:
    """Prépare la doublure du SDK pour ce signataire ; rend (Deposit Wallet courant, ancien UUPS)."""
    beacon, legacy = deposit_wallets(signer)
    LEGACY_SEEN.clear()
    LEGACY_SEEN.add(legacy.lower())
    return beacon, legacy
