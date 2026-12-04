"""Doublure HTTP de Jupiter Prediction (`/prediction/v1`) et d'un RPC Solana, pour IT-09 et IT-10.

Formes tirées de la spec officielle `jup-ag/docs` (`openapi-spec/prediction/prediction.yaml`, copie lue
le 2026-12-03) et des pages `prediction/*.mdx` :
- `GET /markets/{marketId}` (Market : `marketId`, `status`, `openTime`, `closeTime`, `pricing` en
  micro-USD) ; `GET /orderbook/{marketId}` (niveaux croissants `[prix, taille]` : `true`/`false` et
  `yes`/`no` en cents, `yes_dollars`/`no_dollars` en chaînes décimales) ;
- `GET /events/search`, `GET /events/{eventId}/markets` (`{data, pagination}`) ;
- `GET /trading-status` (`{trading_active}`) ;
- `POST /orders` (CreateOrderRequest → CreateOrderResponse : `transaction`, `txMeta`,
  `requiredSigners`, `execution {endpoint, context}`, `order {...}`), `DELETE /positions/{pk}` ;
- `POST /execute` (`signedTransaction`, `context` tel quel → `{status: Success|Failed, signature,
  error}`) ; `GET /orders/status/{orderPubkey}` ; `GET /history` ; `GET /positions` ;
- ErrorResponse (`type`, `message`, `request_id`).
- RPC Solana JSON-RPC 2.0 : `getBalance`, `getTokenAccountsByOwner` (encodage `jsonParsed`).

Aucune clé réelle. Le wallet du bot est le seul signataire (payeur des frais) des transactions
construites ici. Chaque requête est notée en JSON (une ligne) dans le journal.

Plan (dict) ; chaque liste est consommée dans l'ordre, puis vaut le défaut :
- `markets` (GET /markets/{id}) : "ok" (défaut), "429", "429:<s>", "neterr", "500" ;
- `books` (GET /orderbook/{id}) : "ok" (défaut), "404", "null" ;
- `trading` (GET /trading-status) : "on" (défaut), "off" ;
- `orders` (POST /orders et DELETE /positions) : "ok" (défaut), "slippage:<bps>", "price:<micro-USD>",
  "foreign", "wrong_market", "no_order_pubkey", "400" ;
- `executes` (POST /execute) : "success" (défaut), "failed", "400", "timeout" (l'ordre a atterri),
  "timeout_lost" (il n'a pas atterri), "500" (atterri), "500_lost" ;
- `statuses` (GET /orders/status) : "ok" (défaut), "500", "neterr" ;
- `fill_after` : lectures de statut « created » avant « filled » (défaut 1) ;
- `keeper` : "fill" (défaut) ou "fail" (le keeper n'exécute pas : statut `failed`) ;
- `positions` : positions déjà détenues, `{"<marketId>:yes|no": contractsMicro}`.

Prix (micro-USD) : marché POLY-601826, OUI 0,62 / 0,65, NON 0,35 / 0,38. Frais : 1 % du montant.
Remplissage réel : achat à 0,652, vente à 0,619 (l'estimation se fait aux prix cotés).
"""

from __future__ import annotations

import base64
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import MessageV0, to_bytes_versioned
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.transaction import VersionedTransaction

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
SOL_LAMPORTS = 50_000_000  # 0,05 SOL pour les frais
USDC_UNITS = 42_500_000  # 42,5 USDC dans le wallet

MARKET_ID = "POLY-601826"
MISSING_ID = "POLY-000404"
EVENT_ID = "POLY-EVT-77"
NOW = int(time.time())
OPEN_TIME = NOW - 86_400
CLOSE_TIME = NOW + 30 * 86_400

PRICING = {
    MARKET_ID: {
        "buyYesPriceUsd": 650_000,
        "sellYesPriceUsd": 620_000,
        "buyNoPriceUsd": 380_000,
        "sellNoPriceUsd": 350_000,
        "volume": 125_000,
    },
    "POLY-601827": {
        "buyYesPriceUsd": 120_000,
        "sellYesPriceUsd": 100_000,
        "buyNoPriceUsd": 900_000,
        "sellNoPriceUsd": 880_000,
        "volume": 4_000,
    },
}
TITLES = {MARKET_ID: "Bitcoin above 150k on Dec 31?", "POLY-601827": "Bitcoin above 250k on Dec 31?"}
BOOK = {
    "yes": [[61, 500], [62, 1200]],
    "no": [[34, 300], [35, 800]],
    "yes_dollars": [["0.6100", 500], ["0.6200", 1200]],
    "no_dollars": [["0.3400", 300], ["0.3500", 800]],
}
FEE_RATE_BPS = 100  # 1 %
REAL_BUY_PRICE = 652_000
REAL_SELL_PRICE = 619_000
DEFAULT_SLIPPAGE_BPS = 50


def read_journal(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _error(status: int, kind: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"type": kind, "message": message, "request_id": "req-doublure"})


def market_body(market_id: str) -> dict[str, Any]:
    return {
        "marketId": market_id,
        "eventId": EVENT_ID,
        "provider": "polymarket",
        "title": TITLES.get(market_id, market_id),
        "status": "open",
        "result": None,
        "openTime": OPEN_TIME,
        "closeTime": CLOSE_TIME,
        "resolveAt": None,
        "outcomes": ["Yes", "No"],
        "isTeamMarket": False,
        "pricing": dict(PRICING[market_id]),
    }


class JupiterPredictDouble:
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        self.journal = Path(journal)
        self.plan = {k: (list(v) if isinstance(v, list) else v) for k, v in (plan or {}).items()}
        self._lock = threading.Lock()
        self._orders: dict[str, dict[str, Any]] = {}
        self._positions: dict[tuple[str, str, bool], dict[str, Any]] = {}
        self._seeds = dict(self.plan.get("positions") or {})
        self._history: list[dict[str, Any]] = []
        self._seq = 0

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    # --- outillage ---------------------------------------------------------------------------------

    def _next(self, key: str, default: str) -> str:
        with self._lock:
            items = self.plan.get(key) or []
            return items.pop(0) if items else default

    def _note(self, request: httpx.Request, **extra: Any) -> None:
        entry = {
            "t": time.monotonic(),
            "method": request.method,
            "host": request.url.host,
            "path": request.url.path,
            "params": dict(request.url.params),
            "api_key": request.headers.get("x-api-key"),
            **extra,
        }
        with self._lock:
            with self.journal.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host != "api.jup.ag":
            if request.method == "POST":
                return self._rpc(request)
            self._note(request, kind="inconnu")
            return httpx.Response(404, json={"error": "Not found"})
        path = request.url.path
        prefix = "/prediction/v1"
        if not path.startswith(prefix):
            self._note(request, kind="inconnu")
            return _error(404, "invalid_request_error", "Not found")
        route = path[len(prefix) :]
        parts = [p for p in route.split("/") if p]
        method = request.method
        if method == "GET" and len(parts) == 2 and parts[0] == "markets":
            return self._market(request, parts[1])
        if method == "GET" and len(parts) == 2 and parts[0] == "orderbook":
            return self._orderbook(request, parts[1])
        if method == "GET" and parts == ["trading-status"]:
            return self._trading(request)
        if method == "GET" and parts == ["events", "search"]:
            return self._events_search(request)
        if method == "GET" and len(parts) == 3 and parts[0] == "events" and parts[2] == "markets":
            return self._event_markets(request, parts[1])
        if method == "POST" and parts == ["orders"]:
            return self._create_order(request)
        if method == "DELETE" and len(parts) == 2 and parts[0] == "positions":
            return self._close_position(request, parts[1])
        if method == "POST" and parts == ["execute"]:
            return self._execute(request)
        if method == "GET" and len(parts) == 3 and parts[:2] == ["orders", "status"]:
            return self._status(request, parts[2])
        if method == "GET" and parts == ["history"]:
            return self._history_route(request)
        if method == "GET" and parts == ["positions"]:
            return self._positions_route(request)
        self._note(request, kind="inconnu")
        return _error(404, "invalid_request_error", "Not found")

    # --- données de marché -------------------------------------------------------------------------

    def _market(self, request: httpx.Request, market_id: str) -> httpx.Response:
        outcome = self._next("markets", "ok")
        self._note(request, kind="market", market_id=market_id, outcome=outcome)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome.startswith("429"):
            headers = {"Retry-After": outcome.split(":", 1)[1]} if ":" in outcome else {}
            return httpx.Response(
                429,
                json={"type": "rate_limit_error", "message": "Too many requests", "request_id": "r"},
                headers=headers,
            )
        if outcome == "500":
            return _error(500, "api_error", "Internal server error")
        if market_id not in PRICING:
            return _error(404, "invalid_request_error", "Market not found")
        return httpx.Response(200, json=market_body(market_id))

    def _orderbook(self, request: httpx.Request, market_id: str) -> httpx.Response:
        outcome = self._next("books", "ok")
        self._note(request, kind="orderbook", market_id=market_id, outcome=outcome)
        if outcome == "404" or market_id not in PRICING:
            return _error(404, "invalid_request_error", "Orderbook not found")
        if outcome == "null":
            return httpx.Response(200, content=b"null", headers={"content-type": "application/json"})
        body = {key: [list(level) for level in levels] for key, levels in BOOK.items()}
        body["true"], body["false"] = body["yes"], body["no"]
        return httpx.Response(200, json=body)

    def _trading(self, request: httpx.Request) -> httpx.Response:
        outcome = self._next("trading", "on")
        self._note(request, kind="trading_status", outcome=outcome)
        return httpx.Response(200, json={"trading_active": outcome != "off"})

    def _events_search(self, request: httpx.Request) -> httpx.Response:
        query = request.url.params.get("query", "").lower()
        self._note(request, kind="events_search")
        event = {
            "eventId": EVENT_ID,
            "isActive": True,
            "isLive": False,
            "category": "crypto",
            "subcategory": "bitcoin",
            "volumeUsd": "129000000000",
            "closeCondition": "date",
            "beginAt": str(OPEN_TIME),
            "rulesPdf": "",
            "metadata": {"eventId": EVENT_ID, "title": "Bitcoin price on Dec 31", "slug": "bitcoin-dec-31"},
        }
        found = [event] if query and query in "bitcoin price on dec 31" else []
        return httpx.Response(
            200,
            json={
                "data": found,
                "pagination": {"start": 0, "end": len(found), "total": len(found), "hasNext": False},
            },
        )

    def _event_markets(self, request: httpx.Request, event_id: str) -> httpx.Response:
        self._note(request, kind="event_markets", event_id=event_id)
        markets = [market_body(m) for m in PRICING] if event_id == EVENT_ID else []
        return httpx.Response(
            200,
            json={
                "data": markets,
                "pagination": {"start": 0, "end": len(markets), "total": len(markets), "hasNext": False},
            },
        )

    # --- positions ---------------------------------------------------------------------------------

    def _position(self, owner: str, market_id: str, is_yes: bool) -> dict[str, Any]:
        key = (owner, market_id, is_yes)
        with self._lock:
            pos = self._positions.get(key)
            if pos is None:
                seeded = int(self._seeds.pop(f"{market_id}:{'yes' if is_yes else 'no'}", 0))
                pos = {
                    "pubkey": str(Keypair().pubkey()),
                    "contracts": seeded,
                    "cost": seeded * 600_000 // 1_000_000,
                }
                self._positions[key] = pos
            return pos

    def _position_body(self, owner: str, market_id: str, is_yes: bool, pos: dict[str, Any]) -> dict[str, Any]:
        contracts = pos["contracts"]
        avg = pos["cost"] * 1_000_000 // contracts if contracts else 0
        mark = PRICING[market_id]["sellYesPriceUsd" if is_yes else "sellNoPriceUsd"]
        return {
            "pubkey": pos["pubkey"],
            "owner": owner,
            "ownerPubkey": owner,
            "market": "pda",
            "marketId": market_id,
            "marketIdHash": "hash",
            "isYes": is_yes,
            "contracts": str(contracts // 1_000_000),
            "contractsMicro": str(contracts),
            "contractsDecimal": f"{contracts / 1_000_000:.6f}",
            "totalCostUsd": str(pos["cost"]),
            "sizeUsd": str(pos["cost"]),
            "valueUsd": str(contracts * mark // 1_000_000),
            "avgPriceUsd": str(avg),
            "markPriceUsd": str(mark),
            "sellPriceUsd": str(mark),
            "pnlUsd": "0",
            "pnlUsdPercent": 0,
            "pnlUsdAfterFees": "0",
            "pnlUsdAfterFeesPercent": 0,
            "openOrders": 0,
            "feesPaidUsd": "0",
            "realizedPnlUsd": 0,
            "claimed": False,
            "claimedUsd": "0",
            "openedAt": OPEN_TIME,
            "updatedAt": NOW,
            "claimableAt": None,
            "payoutUsd": str(contracts),
            "bump": 255,
            "eventId": EVENT_ID,
            "eventMetadata": {"eventId": EVENT_ID},
            "marketMetadata": {"marketId": market_id},
            "settlementDate": None,
            "claimable": False,
        }

    def _positions_route(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        self._note(request, kind="positions")
        owner = params.get("ownerPubkey", "")
        for spec in list(self._seeds):
            market_id, side = spec.split(":")
            self._position(owner, market_id, side == "yes")
        rows = []
        for (pos_owner, market_id, is_yes), pos in sorted(self._positions.items()):
            if pos_owner != owner or pos["contracts"] <= 0:
                continue
            if params.get("marketId") and params["marketId"] != market_id:
                continue
            if "isYes" in params and (params["isYes"].lower() == "true") != is_yes:
                continue
            rows.append(self._position_body(owner, market_id, is_yes, pos))
        return httpx.Response(
            200,
            json={
                "data": rows,
                "pagination": {"start": 0, "end": len(rows), "total": len(rows), "hasNext": False},
            },
        )

    # --- POST /orders et DELETE /positions/{pk} ----------------------------------------------------

    def _build(
        self,
        owner: str,
        market_id: str,
        is_yes: bool,
        is_buy: bool,
        *,
        deposit: int = 0,
        contracts: int = 0,
        position_pubkey: str,
        outcome: str,
    ) -> dict[str, Any]:
        price_key = ("buy" if is_buy else "sell") + ("Yes" if is_yes else "No") + "PriceUsd"
        price = PRICING[market_id][price_key]
        slippage = DEFAULT_SLIPPAGE_BPS
        if outcome.startswith("slippage:"):
            slippage = int(outcome.split(":", 1)[1])
        if is_buy:
            fee = deposit * FEE_RATE_BPS // 10_000
            cost = deposit - fee
            estimated = cost * 1_000_000 // price
            max_buy = price * (10_000 + slippage) // 10_000
            min_sell = None
        else:
            estimated = contracts
            gross = contracts * price // 1_000_000
            fee = gross * FEE_RATE_BPS // 10_000
            cost = gross
            max_buy = None
            min_sell = price * (10_000 - slippage) // 10_000
        if outcome.startswith("price:"):
            if is_buy:
                max_buy = int(outcome.split(":", 1)[1])
            else:
                min_sell = int(outcome.split(":", 1)[1])

        owner_key = Pubkey.from_string(owner)
        signer = Keypair().pubkey() if outcome == "foreign" else owner_key
        order_pubkey = str(Keypair().pubkey())
        with self._lock:
            self._seq += 1
            external = f"bro-{self._seq}"
        instruction = Instruction(
            Pubkey.from_string(MEMO_PROGRAM),
            f"prediction:{order_pubkey}".encode(),
            [AccountMeta(signer, True, True)],
        )
        message = MessageV0.try_compile(signer, [instruction], [], Hash.new_unique())
        signing = to_bytes_versioned(message)
        unsigned = VersionedTransaction.populate(message, [Signature.default()])
        context = {"type": "create_order", "orderPubkey": order_pubkey, "nonce": f"ctx-{external}"}
        reported_market = "POLY-999999" if outcome == "wrong_market" else market_id
        record = {
            "order_pubkey": order_pubkey,
            "owner": owner,
            "signer": str(signer),
            "signing": signing,
            "context": context,
            "market_id": market_id,
            "is_yes": is_yes,
            "is_buy": is_buy,
            "deposit": deposit,
            "contracts": contracts,
            "estimated": estimated,
            "position_pubkey": position_pubkey,
            "external": external,
            "landed": False,
            "status_reads": 0,
        }
        self._orders[order_pubkey] = record
        new_total = self._position(owner, market_id, is_yes)["contracts"] + (
            estimated if is_buy else -estimated
        )
        order = {
            "orderPubkey": None if outcome == "no_order_pubkey" else order_pubkey,
            "orderAtaPubkey": str(Keypair().pubkey()),
            "userPubkey": owner,
            "marketId": reported_market,
            "marketIdHash": "hash",
            "positionPubkey": position_pubkey,
            "isBuy": is_buy,
            "isYes": is_yes,
            "contracts": str(estimated // 1_000_000),
            "contractsMicro": str(estimated),
            "contractsDecimal": f"{estimated / 1_000_000:.6f}",
            "newContracts": str(max(new_total, 0) // 1_000_000),
            "newContractsMicro": str(max(new_total, 0)),
            "newContractsDecimal": f"{max(new_total, 0) / 1_000_000:.6f}",
            "maxBuyPriceUsd": None if max_buy is None else str(max_buy),
            "minSellPriceUsd": None if min_sell is None else str(min_sell),
            "externalOrderId": external,
            "orderCostUsd": str(cost),
            "newAvgPriceUsd": str(price),
            "newSizeUsd": str(cost),
            "newPayoutUsd": str(max(new_total, 0)),
            "estimatedProtocolFeeUsd": str(fee // 2),
            "estimatedVenueFeeUsd": str(fee - fee // 2),
            "estimatedTotalFeeUsd": str(fee),
            "payoutUsd": str(estimated),
            "slippageBps": slippage,
            "maxSlippageBps": max(slippage, DEFAULT_SLIPPAGE_BPS),
        }
        return {
            "transaction": base64.b64encode(bytes(unsigned)).decode(),
            "txMeta": {"blockhash": str(message.recent_blockhash), "lastValidBlockHeight": 1_000},
            "externalOrderId": external,
            "requiredSigners": [str(signer)],
            "execution": {"endpoint": "/execute", "context": context},
            "executionModel": None,
            "settlement": None,
            "jupiterSwapRequestId": None,
            "order": order,
        }

    def _create_order(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        outcome = self._next("orders", "ok")
        owner = str(body.get("ownerPubkey", ""))
        is_buy = bool(body.get("isBuy"))
        if outcome == "400":
            self._note(request, kind="create_order", outcome=outcome, body=body)
            return _error(400, "invalid_request_error", "Invalid order parameters")
        if is_buy:
            market_id = str(body.get("marketId", ""))
            is_yes = bool(body.get("isYes"))
            if market_id not in PRICING:
                self._note(request, kind="create_order", outcome="unknown_market", body=body)
                return _error(400, "invalid_request_error", "Market not found")
            pos = self._position(owner, market_id, is_yes)
            built = self._build(
                owner,
                market_id,
                is_yes,
                True,
                deposit=int(body.get("depositAmount", 0)),
                position_pubkey=pos["pubkey"],
                outcome=outcome,
            )
        else:
            found = self._find_position(str(body.get("positionPubkey", "")))
            if found is None:
                self._note(request, kind="create_order", outcome="no_position", body=body)
                return _error(400, "invalid_request_error", "Position not found")
            (pos_owner, market_id, is_yes), pos = found
            contracts = int(body.get("contractsMicro", 0))
            if contracts <= 0 or contracts > pos["contracts"]:
                self._note(request, kind="create_order", outcome="too_many", body=body)
                return _error(400, "invalid_request_error", "Not enough contracts")
            built = self._build(
                pos_owner,
                market_id,
                is_yes,
                False,
                contracts=contracts,
                position_pubkey=pos["pubkey"],
                outcome=outcome,
            )
        self._note(
            request,
            kind="create_order",
            outcome=outcome,
            body=body,
            order_pubkey=built["order"]["orderPubkey"] or self._last_order(),
        )
        return httpx.Response(200, json=built)

    def _last_order(self) -> str:
        return list(self._orders)[-1] if self._orders else ""

    def _find_position(self, pubkey: str):
        for key, pos in self._positions.items():
            if pos["pubkey"] == pubkey:
                return key, pos
        return None

    def _close_position(self, request: httpx.Request, pubkey: str) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        outcome = self._next("orders", "ok")
        found = self._find_position(pubkey)
        if outcome == "400" or found is None or found[1]["contracts"] <= 0:
            self._note(request, kind="close_position", outcome=outcome, body=body, position_pubkey=pubkey)
            return _error(400, "invalid_request_error", "Position not found")
        (owner, market_id, is_yes), pos = found
        if body.get("ownerPubkey") != owner:
            self._note(
                request, kind="close_position", outcome="wrong_owner", body=body, position_pubkey=pubkey
            )
            return _error(400, "invalid_request_error", "Owner mismatch")
        built = self._build(
            owner,
            market_id,
            is_yes,
            False,
            contracts=pos["contracts"],
            position_pubkey=pubkey,
            outcome=outcome,
        )
        self._note(
            request,
            kind="close_position",
            outcome=outcome,
            body=body,
            position_pubkey=pubkey,
            order_pubkey=built["order"]["orderPubkey"] or self._last_order(),
        )
        return httpx.Response(200, json=built)

    # --- POST /execute -----------------------------------------------------------------------------

    def _execute(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        outcome = self._next("executes", "success")
        context = body.get("context") or {}
        record = self._orders.get(str(context.get("orderPubkey", "")))
        checks = {"msg_ok": False, "sig_ok": False, "ctx_ok": False}
        signature = str(Signature.default())
        try:
            signed = VersionedTransaction.from_bytes(base64.b64decode(body.get("signedTransaction", "")))
        except Exception:  # noqa: BLE001 - octets illisibles : les contrôles restent faux
            signed = None
        if signed is not None and record is not None and len(signed.signatures) == 1:
            signature = str(signed.signatures[0])
            checks["msg_ok"] = to_bytes_versioned(signed.message) == record["signing"]
            checks["sig_ok"] = signed.signatures[0].verify(
                Pubkey.from_string(record["signer"]), record["signing"]
            )
            checks["ctx_ok"] = context == record["context"]
        self._note(
            request,
            kind="execute",
            outcome=outcome,
            order_pubkey=record["order_pubkey"] if record else None,
            body=body,
            **checks,
        )
        valid = record is not None and all(checks.values())
        if outcome in ("success", "timeout", "500") and valid:
            record["landed"] = True
            self._history.append(self._event(record, "order_created", signature))
        if outcome in ("timeout", "timeout_lost"):
            raise httpx.ReadTimeout("délai dépassé (doublure)", request=request)
        if outcome in ("500", "500_lost"):
            return _error(500, "api_error", "Internal server error")
        if outcome == "400":
            return _error(400, "invalid_request_error", "Invalid signed transaction")
        if outcome == "failed" or not valid:
            return httpx.Response(
                200,
                json={
                    "status": "Failed",
                    "signature": None,
                    "error": "Transaction simulation failed",
                    "requestId": body.get("requestId"),
                },
            )
        return httpx.Response(
            200,
            json={
                "status": "Success",
                "signature": signature,
                "error": None,
                "requestId": body.get("requestId"),
            },
        )

    # --- suivi : statut, historique ----------------------------------------------------------------

    def _event(self, record: dict[str, Any], kind: str, signature: str, **amounts: Any) -> dict[str, Any]:
        with self._lock:
            event_id = len(self._history) + 1
        base = {
            "id": event_id,
            "eventType": kind,
            "signature": signature,
            "slot": "321",
            "timestamp": int(time.time()),
            "orderPubkey": record["order_pubkey"],
            "positionPubkey": record["position_pubkey"],
            "marketId": record["market_id"],
            "ownerPubkey": record["owner"],
            "keeperPubkey": "keeper",
            "externalOrderId": record["external"],
            "orderId": f"venue-{record['external']}",
            "isBuy": record["is_buy"],
            "isYes": record["is_yes"],
            "contracts": str(record["estimated"] // 1_000_000),
            "contractsMicro": str(record["estimated"]),
            "filledContracts": "0",
            "filledContractsMicro": "0",
            "contractsSettled": "0",
            "maxFillPriceUsd": "0",
            "avgFillPriceUsd": "0",
            "maxBuyPriceUsd": None,
            "minSellPriceUsd": None,
            "depositAmountUsd": str(record["deposit"]),
            "totalCostUsd": "0",
            "feeUsd": "0",
            "grossProceedsUsd": "0",
            "netProceedsUsd": "0",
            "transferAmountToken": None,
            "realizedPnl": None,
            "realizedPnlBeforeFees": None,
            "payoutAmountUsd": "0",
            "eventId": EVENT_ID,
            "marketMetadata": {"marketId": record["market_id"]},
            "eventMetadata": {"eventId": EVENT_ID},
        }
        base.update(amounts)
        return base

    def _settle(self, record: dict[str, Any]) -> str:
        """Fait remplir l'ordre par le keeper (une fois) et rend son statut."""
        if record.get("final"):
            return record["final"]
        if self.plan.get("keeper") == "fail":
            record["final"] = "failed"
            self._history.append(self._event(record, "order_failed", "sig-keeper"))
            return "failed"
        pos = self._position(record["owner"], record["market_id"], record["is_yes"])
        if record["is_buy"]:
            fee = record["deposit"] * FEE_RATE_BPS // 10_000
            cost = record["deposit"] - fee
            filled = cost * 1_000_000 // REAL_BUY_PRICE
            amounts = {
                "filledContracts": str(filled // 1_000_000),
                "filledContractsMicro": str(filled),
                "avgFillPriceUsd": str(REAL_BUY_PRICE),
                "maxFillPriceUsd": str(REAL_BUY_PRICE),
                "totalCostUsd": str(cost),
                "feeUsd": str(fee),
            }
            with self._lock:
                pos["contracts"] += filled
                pos["cost"] += cost
        else:
            filled = record["contracts"]
            gross = filled * REAL_SELL_PRICE // 1_000_000
            fee = gross * FEE_RATE_BPS // 10_000
            amounts = {
                "filledContracts": str(filled // 1_000_000),
                "filledContractsMicro": str(filled),
                "avgFillPriceUsd": str(REAL_SELL_PRICE),
                "maxFillPriceUsd": str(REAL_SELL_PRICE),
                "grossProceedsUsd": str(gross),
                "netProceedsUsd": str(gross - fee),
                "totalCostUsd": str(gross),
                "feeUsd": str(fee),
            }
            with self._lock:
                share = pos["cost"] * filled // pos["contracts"] if pos["contracts"] else 0
                pos["contracts"] -= filled
                pos["cost"] -= share
        record["final"] = "filled"
        record["filled"] = filled
        self._history.append(self._event(record, "order_filled", "sig-keeper", **amounts))
        return "filled"

    def _status(self, request: httpx.Request, order_pubkey: str) -> httpx.Response:
        outcome = self._next("statuses", "ok")
        record = self._orders.get(order_pubkey)
        self._note(request, kind="status", order_pubkey=order_pubkey, outcome=outcome)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome == "500":
            return _error(500, "api_error", "Internal server error")
        if record is None or not record["landed"]:
            return _error(404, "invalid_request_error", "Order history not found")
        record["status_reads"] += 1
        status = "created"
        if record["status_reads"] > int(self.plan.get("fill_after", 1)):
            status = self._settle(record)
        events = [e for e in self._history if e["orderPubkey"] == order_pubkey]
        return httpx.Response(
            200,
            json={
                "orderPubkey": order_pubkey,
                "status": status,
                "latestEventType": events[-1]["eventType"] if events else "order_created",
                "latestSignature": events[-1]["signature"] if events else None,
                "externalOrderId": record["external"],
                "orderId": f"venue-{record['external']}",
                "history": [
                    {"eventType": e["eventType"], "signature": e["signature"], "timestamp": e["timestamp"]}
                    for e in events
                ],
            },
        )

    def _history_route(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        self._note(request, kind="history")
        rows = [e for e in self._history if e["ownerPubkey"] == params.get("ownerPubkey", e["ownerPubkey"])]
        if params.get("positionPubkey"):
            rows = [e for e in rows if e["positionPubkey"] == params["positionPubkey"]]
        rows = sorted(rows, key=lambda e: e["id"], reverse=True)
        return httpx.Response(
            200,
            json={
                "data": rows,
                "pagination": {"start": 0, "end": len(rows), "total": len(rows), "hasNext": False},
            },
        )

    # --- RPC Solana --------------------------------------------------------------------------------

    def _rpc(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content or b"{}")
        calls = payload if isinstance(payload, list) else [payload]
        answers = []
        for call in calls:
            method = call.get("method")
            params = call.get("params", [])
            self._note(request, kind="rpc", rpc_method=method, rpc_params=params)
            if method == "getBalance":
                result: Any = {"context": {"slot": 1}, "value": SOL_LAMPORTS}
            elif method == "getTokenAccountsByOwner":
                owner = params[0] if params else ""
                wanted = params[1] if len(params) > 1 and isinstance(params[1], dict) else {}
                match = wanted.get("programId") == TOKEN_PROGRAM or wanted.get("mint") == USDC_MINT
                value = (
                    []
                    if not match
                    else [
                        {
                            "pubkey": str(Keypair().pubkey()),
                            "account": {
                                "data": {
                                    "parsed": {
                                        "info": {
                                            "isNative": False,
                                            "mint": USDC_MINT,
                                            "owner": owner,
                                            "state": "initialized",
                                            "tokenAmount": {
                                                "amount": str(USDC_UNITS),
                                                "decimals": 6,
                                                "uiAmount": USDC_UNITS / 1e6,
                                                "uiAmountString": str(USDC_UNITS / 1e6),
                                            },
                                        },
                                        "type": "account",
                                    },
                                    "program": "spl-token",
                                    "space": 165,
                                },
                                "executable": False,
                                "lamports": 2_039_280,
                                "owner": TOKEN_PROGRAM,
                                "rentEpoch": 0,
                            },
                        }
                    ]
                )
                result = {"context": {"slot": 1}, "value": value}
            else:
                answers.append(
                    {
                        "jsonrpc": "2.0",
                        "id": call.get("id"),
                        "error": {"code": -32601, "message": "Method not found"},
                    }
                )
                continue
            answers.append({"jsonrpc": "2.0", "id": call.get("id"), "result": result})
        return httpx.Response(200, json=answers if isinstance(payload, list) else answers[0])


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> JupiterPredictDouble:
    """Branche la doublure sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = JupiterPredictDouble(journal, plan)
    net.TRANSPORT = double.transport()
    return double
