"""Doublure HTTP de Kalshi (`/trade-api/v2`), pour IT-12 et IT-20.

Formes tirées de la fiche `API_KALSHI.md` (adaptateur Kalshi de NautilusTrader, lu le 2026-12-03,
jamais recopié), D-026 :
- données publiques, sans signature : `GET /markets` (`status`, `limit`, `cursor` ; `{markets, cursor}`),
  `GET /markets/{ticker}` (`{market}`, 404 si inconnu), `GET /markets/{ticker}/orderbook`
  (`{orderbook_fp: {yes_dollars, no_dollars}}` : bids OUI et bids NON, niveaux `[prix, quantité]` en
  chaînes, ordre non garanti), `GET /exchange/status` ;
- portefeuille, signé : `GET /portfolio/balance` (`balance` en cents, `balance_dollars` en dollars),
  `GET /portfolio/positions` (`market_positions[].position_fp`, net signé : > 0 OUI, < 0 NON),
  `GET /portfolio/orders` (`{orders, cursor}`), `GET /portfolio/orders/{id}` (`{order}`),
  `GET /portfolio/fills` (`{fills, cursor}`), `POST /portfolio/events/orders` (ordre V2 : `side` bid/ask
  du carnet OUI, `price` OUI en chaîne à 4 décimales, `count` en chaîne à 2 décimales au plus),
  `DELETE /portfolio/events/orders/{id}?subaccount&exchange_index&market_ticker` ;
- erreurs : objet plat `{code, message, details}`, enveloppe `{error: {code, message, details}}`,
  ou chaîne `{error: "too many requests"}` (429).

Signature (endpoints `/portfolio/*`) : `KALSHI-ACCESS-KEY`, `KALSHI-ACCESS-TIMESTAMP` (Unix ms),
`KALSHI-ACCESS-SIGNATURE` (Base64) sur `timestamp + MÉTHODE + chemin complet sans query` ; RSA-PSS
SHA-256, MGF1-SHA-256, sel de 32 octets, ou Ed25519. La doublure la vérifie avec la clé publique du plan
(`public_pem`) : signature absente ou fausse = 401.

Hôtes : production `external-api.kalshi.com`, démo `external-api.demo.kalshi.co` ; autre hôte = 404.

Marché principal `TICKER`, shard (`exchange_index`) 1, grille au centime (`price_ranges` 0 → 1, pas 0,01).
Carnet : bids OUI 0,41 (120) et 0,40 (50) ; bids NON 0,55 (10) et 0,56 (35,5). D'où OUI 0,41 / 0,44
(120 / 35,5) et NON 0,56 / 0,59 (35,5 / 120). L'instantané de `/markets` (OUI 0,40 / 0,45) est
volontairement en retard sur le carnet.

Exécution : un `bid` à p croise si p ≥ 0,44 (rempli à 0,44, 35,5 au plus) ; un `ask` à p croise si
p ≤ 0,41 (rempli à 0,41, 120 au plus). IOC : le reste est annulé ; GTC : il reste au repos ; FOK : tout
ou rien. `reduce_only` : rempli au plus jusqu'à la position nette. Frais : ⌈0,07 × C × P × (1 − P)⌉ au
centime (barème taker), P le prix OUI du fill.

Plan (dict) ; chaque liste est consommée dans l'ordre, puis vaut le défaut :
- `markets` (GET /markets/{t}) : "ok" (défaut), "429", "500", "neterr" ;
- `books` (carnet) : "ok" (défaut), "yes_null", "no_empty", "no_absent", "429", "500", "neterr" ;
- `posts` (création) : "ok" (défaut), "timeout_found", "timeout_lost", "500_found", "500_lost",
  "garbage_found", "400:<code>", "401", "403", "409", "429", "slow:<s>" ;
- `lists` (GET /portfolio/orders) : "ok" (défaut), "500", "neterr" ;
- `reads` (GET /portfolio/orders/{id}) : "ok" (défaut), "500" ;
- `fill_reads` (GET /portfolio/fills) : "ok" (défaut), "500" ;
- `cancels` (DELETE) : "ok" (défaut), "wrong_identity", "500" ;
- `fill_caps` : plafond de remplissage par ordre créé, dans l'ordre ("3" : 3 contrats au plus) ;
- `dup_fills` : vrai = chaque fill est listé deux fois ;
- `closed` : tickers dont le marché est fermé (`status: closed`) ;
- `positions` : nets déjà tenus, `{ticker: "5.00"}` (négatif = NON) ;
- `resting` : ordres au repos déjà présents (passés hors du bot), `[{ticker, side, price, count}]` ;
- `public_pem` : clé publique PEM (RSA ou Ed25519) qui vérifie les signatures ;
- `endless` : vrai = `GET /markets` renvoie toujours un curseur.

Chaque requête est notée en JSON (une ligne) dans le journal, sans la signature. Aucune vraie clé.
"""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import json
import re
import threading
import time
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

PROD_HOST = "external-api.kalshi.com"
DEMO_HOST = "external-api.demo.kalshi.co"
PREFIX = "/trade-api/v2"

TICKER = "KXDEMO-26DEC31-T50"
OTHER = "KXBTCD-26DEC31-T100000"
RAIN = "KXRAINNYC-26DEC31-T1"
OLD = "KXOLD-26JAN01-T1"
SHARD = 1

BID_YES = Decimal("0.41")  # meilleur bid OUI
BID_SIZE = Decimal("120")
ASK_YES = Decimal("0.44")  # 1 − meilleur bid NON (0,56)
ASK_SIZE = Decimal("35.5")
BOOK = {
    "yes_dollars": [["0.4100", "120.00"], ["0.4000", "50.00"]],
    "no_dollars": [["0.5500", "10.00"], ["0.5600", "35.50"]],
}

_NOW = int(time.time())
OPEN_TS = _NOW - 86_400
CLOSE_TS = _NOW + 30 * 86_400


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


MARKETS: dict[str, dict[str, Any]] = {
    TICKER: {"title": "Demo index above 50 on Dec 31?", "event": "KXDEMO-26DEC31", "shard": SHARD},
    OTHER: {"title": "Bitcoin above 100,000 on Dec 31?", "event": "KXBTCD-26DEC31", "shard": 0},
    RAIN: {"title": "Will it rain in NYC on Dec 31?", "event": "KXRAINNYC-26DEC31", "shard": 0},
    OLD: {"title": "Old market, already closed", "event": "KXOLD-26JAN01", "shard": 0, "closed": True},
}
PAGES = [[TICKER, OTHER], [RAIN]]

_COUNT = re.compile(r"^[0-9]+(\.[0-9]{1,2})?$")
_PRICE = re.compile(r"^0\.[0-9]{4}$")
LEGACY_FIELDS = (
    "type",
    "action",
    "yes_price",
    "no_price",
    "yes_price_dollars",
    "no_price_dollars",
    "buy_max_cost",
)
TIFS = ("good_till_canceled", "immediate_or_cancel", "fill_or_kill")
RESTRICTED_KEY = "this API key is restricted to a single sub-account and cannot access this endpoint"


def read_journal(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _error(status: int, code: str, message: str, details: str = "") -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message, "details": details}})


def _flat_error(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"code": code, "message": message, "details": ""})


def _d2(value: Decimal) -> str:
    return f"{value:.2f}"


def _d4(value: Decimal) -> str:
    return f"{value:.4f}"


def taker_fee(count: Decimal, yes_price: Decimal) -> Decimal:
    raw = Decimal("0.07") * count * yes_price * (1 - yes_price) * 100
    return raw.to_integral_value(rounding=ROUND_CEILING) / 100


def market_body(ticker: str, closed: bool = False) -> dict[str, Any]:
    info = MARKETS[ticker]
    closed = closed or bool(info.get("closed"))
    return {
        "ticker": ticker,
        "event_ticker": info["event"],
        "market_type": "binary",
        "title": info["title"],
        "yes_sub_title": info["title"],
        "no_sub_title": info["title"],
        "status": "closed" if closed else "active",
        "created_time": _iso(OPEN_TS - 3600),
        "open_time": _iso(OPEN_TS),
        "close_time": _iso(CLOSE_TS),
        "latest_expiration_time": _iso(CLOSE_TS + 7 * 86_400),
        "settlement_timer_seconds": 60,
        "yes_bid_dollars": "0.4000",
        "yes_ask_dollars": "0.4500",
        "no_bid_dollars": "0.5500",
        "no_ask_dollars": "0.6000",
        "yes_bid_size_fp": "50.00",
        "yes_ask_size_fp": "10.00",
        "last_price_dollars": "0.4200",
        "previous_yes_bid_dollars": "0.3900",
        "previous_yes_ask_dollars": "0.4600",
        "previous_price_dollars": "0.4100",
        "volume_fp": "15230.00",
        "volume_24h_fp": "812.00",
        "open_interest_fp": "4410.00",
        "notional_value_dollars": "1.0000",
        "result": "",
        "can_close_early": True,
        "settlement_bounds_type": "default",
        "expiration_value": "",
        "rules_primary": "Résout OUI si l'indice de démonstration dépasse 50.",
        "rules_secondary": "",
        "price_level_structure": "linear_cent",
        "price_ranges": [{"start": "0.0000", "end": "1.0000", "step": "0.0100"}],
        "exchange_index": info["shard"],
    }


def _on_grid(price: Decimal) -> bool:
    return Decimal("0") < price < Decimal("1") and (price * 100) == (price * 100).to_integral_value()


class KalshiDouble:
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        self.journal = Path(journal)
        self.plan = {k: (list(v) if isinstance(v, list) else v) for k, v in (plan or {}).items()}
        self._lock = threading.RLock()
        self._orders: dict[str, dict[str, Any]] = {}
        self._fills: list[dict[str, Any]] = []
        self._positions: dict[str, Decimal] = {
            t: Decimal(str(v)) for t, v in (self.plan.get("positions") or {}).items()
        }
        self._closed = set(self.plan.get("closed") or [])
        self._seq = 0
        self._fill_seq = 0
        pem = self.plan.get("public_pem")
        self._public = serialization.load_pem_public_key(pem.encode()) if pem else None
        for spec in self.plan.get("resting") or []:
            self._new_order(
                {
                    "ticker": spec["ticker"],
                    "side": spec["side"],
                    "price": spec["price"],
                    "count": spec["count"],
                    "time_in_force": "good_till_canceled",
                    "client_order_id": "",
                    "self_trade_prevention_type": "taker_at_cross",
                },
                match=False,
            )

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
            **extra,
        }
        with self._lock:
            with self.journal.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

    def _auth(self, request: httpx.Request) -> dict[str, Any]:
        key = request.headers.get("KALSHI-ACCESS-KEY")
        stamp = request.headers.get("KALSHI-ACCESS-TIMESTAMP")
        signature = request.headers.get("KALSHI-ACCESS-SIGNATURE")
        info: dict[str, Any] = {
            "signed": any(v is not None for v in (key, stamp, signature)),
            "key_id": key,
            "sig_ok": False,
            "ts_skew_ms": None,
        }
        if not (key and stamp and signature):
            return info
        try:
            stamp_ms = int(stamp)
            raw = base64.b64decode(signature, validate=True)
        except ValueError:
            return info
        info["ts_skew_ms"] = stamp_ms - int(time.time() * 1000)
        message = f"{stamp}{request.method}{request.url.path}".encode()
        if self._public is None:
            info["sig_ok"] = None
            return info
        try:
            if isinstance(self._public, rsa.RSAPublicKey):
                self._public.verify(
                    raw,
                    message,
                    padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
                    hashes.SHA256(),
                )
            elif isinstance(self._public, ed25519.Ed25519PublicKey):
                self._public.verify(raw, message)
            else:
                return info
        except InvalidSignature:
            return info
        info["sig_ok"] = True
        return info

    def handle(self, request: httpx.Request) -> Any:
        host = request.url.host
        if host not in (PROD_HOST, DEMO_HOST) or not request.url.path.startswith(PREFIX + "/"):
            self._note(request, kind="inconnu")
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "Not found"}})
        parts = [p for p in request.url.path[len(PREFIX) :].split("/") if p]
        method = request.method
        auth = self._auth(request)
        if parts and parts[0] == "portfolio":
            if not auth["key_id"] or auth["sig_ok"] is False or not auth["signed"]:
                self._note(request, kind="auth_refusee", **auth)
                return _error(401, "authentication_error", "signature absente ou invalide")
        if method == "GET" and parts == ["exchange", "status"]:
            self._note(request, kind="exchange_status", **auth)
            return httpx.Response(200, json={"exchange_active": True, "trading_active": True})
        if method == "GET" and parts == ["markets"]:
            return self._markets_list(request, auth)
        if method == "GET" and len(parts) == 2 and parts[0] == "markets":
            return self._market(request, parts[1], auth)
        if method == "GET" and len(parts) == 3 and parts[0] == "markets" and parts[2] == "orderbook":
            return self._orderbook(request, parts[1], auth)
        if method == "GET" and parts == ["portfolio", "balance"]:
            self._note(request, kind="balance", **auth)
            return httpx.Response(
                200,
                json={
                    "balance": 25000,
                    "balance_dollars": "250.0000",
                    "portfolio_value": 31000,
                    "updated_ts": int(time.time()),
                },
            )
        if method == "GET" and parts == ["portfolio", "positions"]:
            return self._positions_route(request, auth)
        if method == "GET" and parts == ["portfolio", "orders"]:
            return self._orders_list(request, auth)
        if method == "GET" and len(parts) == 3 and parts[:2] == ["portfolio", "orders"]:
            return self._order_read(request, parts[2], auth)
        if method == "GET" and parts == ["portfolio", "fills"]:
            return self._fills_route(request, auth)
        if method == "POST" and parts == ["portfolio", "events", "orders"]:
            return self._create(request, auth)
        if method == "DELETE" and len(parts) == 4 and parts[:3] == ["portfolio", "events", "orders"]:
            return self._cancel(request, parts[3], auth)
        self._note(request, kind="inconnu", **auth)
        return _error(404, "not_found", "Not found")

    # --- données publiques -------------------------------------------------------------------------

    def _markets_list(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        cursor = request.url.params.get("cursor") or ""
        self._note(request, kind="markets_list", **auth)
        if self.plan.get("endless"):
            page = int(cursor.split("-")[1]) if cursor.startswith("page-") else 1
            return httpx.Response(200, json={"markets": [market_body(OTHER)], "cursor": f"page-{page + 1}"})
        index = int(cursor.split("-")[1]) - 1 if cursor.startswith("page-") else 0
        if index >= len(PAGES):
            return httpx.Response(200, json={"markets": [], "cursor": None})
        tickers = PAGES[index]
        status = request.url.params.get("status")
        bodies = [market_body(t, t in self._closed) for t in tickers]
        if status == "open":
            bodies = [b for b in bodies if b["status"] == "active"]
        cursor_out = f"page-{index + 2}" if index + 1 < len(PAGES) else ""
        return httpx.Response(200, json={"markets": bodies, "cursor": cursor_out})

    def _market(self, request: httpx.Request, ticker: str, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("markets", "ok")
        self._note(request, kind="market", ticker=ticker, outcome=outcome, **auth)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome == "429":
            return httpx.Response(429, json={"error": "too many requests"})
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        if ticker not in MARKETS:
            return _error(404, "not_found", "market not found")
        return httpx.Response(200, json={"market": market_body(ticker, ticker in self._closed)})

    def _orderbook(self, request: httpx.Request, ticker: str, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("books", "ok")
        self._note(request, kind="orderbook", ticker=ticker, outcome=outcome, **auth)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome == "429":
            return httpx.Response(429, json={"error": "too many requests"})
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        if ticker not in MARKETS:
            return _error(404, "not_found", "market not found")
        book: dict[str, Any] = {k: [list(level) for level in v] for k, v in BOOK.items()}
        if outcome == "yes_null":
            book["yes_dollars"] = None
        elif outcome == "no_empty":
            book["no_dollars"] = []
        elif outcome == "no_absent":
            del book["no_dollars"]
        return httpx.Response(200, json={"orderbook_fp": book})

    # --- portefeuille ------------------------------------------------------------------------------

    def _positions_route(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        self._note(request, kind="positions", **auth)
        wanted = request.url.params.get("ticker")
        with self._lock:
            rows = [
                {
                    "ticker": ticker,
                    "exchange_index": MARKETS.get(ticker, {}).get("shard", 0),
                    "position_fp": _d2(net),
                    "total_traded_dollars": "0.0000",
                    "market_exposure_dollars": _d4(abs(net) * Decimal("0.5")),
                    "realized_pnl_dollars": "0.0000",
                    "fees_paid_dollars": "0.0000",
                    "last_updated_ts": _iso(time.time()),
                }
                for ticker, net in sorted(self._positions.items())
                if net != 0 and (wanted is None or wanted == ticker)
            ]
        return httpx.Response(200, json={"market_positions": rows, "event_positions": [], "cursor": ""})

    def _orders_list(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("lists", "ok")
        self._note(request, kind="orders_list", outcome=outcome, **auth)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        ticker = request.url.params.get("ticker")
        status = request.url.params.get("status")
        with self._lock:
            orders = [
                self._public_order(o)
                for o in reversed(list(self._orders.values()))
                if (ticker is None or o["ticker"] == ticker) and (status is None or o["status"] == status)
            ]
        return httpx.Response(200, json={"orders": orders, "cursor": ""})

    def _order_read(self, request: httpx.Request, order_id: str, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("reads", "ok")
        self._note(request, kind="order", order_id=order_id, outcome=outcome, **auth)
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return _error(404, "not_found", "order not found")
            return httpx.Response(200, json={"order": self._public_order(order)})

    def _fills_route(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("fill_reads", "ok")
        self._note(request, kind="fills", outcome=outcome, **auth)
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        order_id = request.url.params.get("order_id")
        ticker = request.url.params.get("ticker")
        with self._lock:
            fills = [
                dict(f)
                for f in reversed(self._fills)
                if (order_id is None or f["order_id"] == order_id)
                and (ticker is None or f["ticker"] == ticker)
            ]
        if self.plan.get("dup_fills"):
            fills = [f for f in fills for _ in range(2)]
        return httpx.Response(200, json={"fills": fills, "cursor": ""})

    # --- ordres -------------------------------------------------------------------------------------

    def _validate(self, body: Any) -> httpx.Response | None:
        if not isinstance(body, dict):
            return _error(400, "invalid_parameters", "corps JSON attendu")
        for field in LEGACY_FIELDS:
            if field in body:
                return _error(400, "invalid_parameters", f"unknown field {field}")
        ticker = body.get("ticker")
        if not isinstance(ticker, str) or ticker not in MARKETS:
            return _error(404, "not_found", "market not found")
        market = market_body(ticker, ticker in self._closed)
        if market["status"] != "active":
            return _error(400, "market_closed", "market is not active")
        if body.get("side") not in ("bid", "ask"):
            return _error(400, "invalid_parameters", "side must be bid or ask")
        count = body.get("count")
        if not isinstance(count, str) or not _COUNT.match(count) or Decimal(count) <= 0:
            return _error(400, "invalid_order_size", f"invalid count {count!r}")
        price = body.get("price")
        if not isinstance(price, str) or not _PRICE.match(price) or not _on_grid(Decimal(price)):
            return _error(400, "invalid_order_price", f"invalid price {price!r}")
        tif = body.get("time_in_force")
        if tif not in TIFS:
            return _error(400, "invalid_parameters", f"invalid time_in_force {tif!r}")
        if body.get("self_trade_prevention_type") not in ("taker_at_cross", "maker"):
            return _error(400, "invalid_parameters", "invalid self_trade_prevention_type")
        subaccount = body.get("subaccount")
        if type(subaccount) is not int or subaccount != 0:
            return _error(400, "invalid_parameters", "invalid subaccount")
        shard = body.get("exchange_index")
        if type(shard) is not int or shard != market["exchange_index"]:
            return _error(400, "invalid_parameters", "exchange_index does not match the market")
        coid = body.get("client_order_id")
        if not isinstance(coid, str) or not coid:
            return _error(400, "invalid_parameters", "client_order_id required")
        if body.get("reduce_only") is True and tif != "immediate_or_cancel":
            return _error(400, "invalid_parameters", "reduce_only requires immediate_or_cancel")
        if body.get("post_only") is True and tif != "good_till_canceled":
            return _error(400, "invalid_parameters", "post_only requires good_till_canceled")
        with self._lock:
            if any(o["client_order_id"] == coid for o in self._orders.values()):
                return _error(409, "duplicate_client_order_id", "client_order_id already used")
        return None

    def _new_order(self, body: dict[str, Any], match: bool = True) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            order_id = f"ord-{self._seq:04d}"
            side = body["side"]
            yes_price = Decimal(body["price"])
            count = Decimal(body["count"])
            now = _iso(time.time())
            order = {
                "order_id": order_id,
                "user_id": "user-doublure",
                "client_order_id": body.get("client_order_id") or "",
                "ticker": body["ticker"],
                "outcome_side": "yes" if side == "bid" else "no",
                "book_side": side,
                "type": "limit",
                "status": "resting",
                "yes_price_dollars": _d4(yes_price),
                "no_price_dollars": _d4(1 - yes_price),
                "fill_count_fp": "0.00",
                "remaining_count_fp": _d2(count),
                "initial_count_fp": _d2(count),
                "taker_fill_cost_dollars": "0.0000",
                "maker_fill_cost_dollars": "0.0000",
                "taker_fees_dollars": "0.0000",
                "maker_fees_dollars": "0.0000",
                "expiration_time": None,
                "created_time": now,
                "last_update_time": now,
                "self_trade_prevention_type": body.get("self_trade_prevention_type"),
                "order_group_id": None,
                "cancel_order_on_pause": bool(body.get("cancel_order_on_pause")),
                "subaccount_number": 0,
                "exchange_index": MARKETS[body["ticker"]]["shard"],
                "_tif": body.get("time_in_force"),
                "_reduce_only": bool(body.get("reduce_only")),
            }
            self._orders[order_id] = order
            if match:
                self._match(order)
            return order

    def _match(self, order: dict[str, Any]) -> None:
        side = order["book_side"]
        price = Decimal(order["yes_price_dollars"])
        count = Decimal(order["initial_count_fp"])
        if side == "bid":
            crosses, fill_px, available = price >= ASK_YES, ASK_YES, ASK_SIZE
        else:
            crosses, fill_px, available = price <= BID_YES, BID_YES, BID_SIZE
        qty = min(count, available) if crosses else Decimal("0")
        net = self._positions.get(order["ticker"], Decimal("0"))
        if order["_reduce_only"]:
            reducible = max(net, Decimal("0")) if side == "ask" else max(-net, Decimal("0"))
            qty = min(qty, reducible)
        caps = self.plan.get("fill_caps") or []
        if caps:
            qty = min(qty, Decimal(str(caps.pop(0))))
        tif = order["_tif"]
        if tif == "fill_or_kill" and qty < count:
            qty = Decimal("0")
        if qty > 0:
            self._add_fill(order, qty, fill_px)
        remaining = count - qty
        if remaining == 0:
            order["status"] = "executed"
        elif tif in ("immediate_or_cancel", "fill_or_kill"):
            order["status"] = "canceled"
            remaining = Decimal("0")
        order["remaining_count_fp"] = _d2(remaining)

    def _add_fill(self, order: dict[str, Any], qty: Decimal, yes_price: Decimal) -> None:
        self._fill_seq += 1
        fee = taker_fee(qty, yes_price)
        side = order["book_side"]
        cost = qty * (yes_price if side == "bid" else 1 - yes_price)
        self._fills.append(
            {
                "fill_id": f"fill-{self._fill_seq:04d}",
                "trade_id": f"trade-{self._fill_seq:04d}",
                "order_id": order["order_id"],
                "ticker": order["ticker"],
                "market_ticker": order["ticker"],
                "exchange_index": order["exchange_index"],
                "outcome_side": order["outcome_side"],
                "book_side": side,
                "count_fp": _d2(qty),
                "yes_price_dollars": _d4(yes_price),
                "no_price_dollars": _d4(1 - yes_price),
                "is_taker": True,
                "fee_cost": _d4(fee),
                "created_time": _iso(time.time()),
                "subaccount_number": 0,
                "ts": int(time.time()),
            }
        )
        order["fill_count_fp"] = _d2(Decimal(order["fill_count_fp"]) + qty)
        order["taker_fill_cost_dollars"] = _d4(Decimal(order["taker_fill_cost_dollars"]) + cost)
        order["taker_fees_dollars"] = _d4(Decimal(order["taker_fees_dollars"]) + fee)
        order["last_update_time"] = _iso(time.time())
        delta = qty if side == "bid" else -qty
        self._positions[order["ticker"]] = self._positions.get(order["ticker"], Decimal("0")) + delta

    @staticmethod
    def _public_order(order: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in order.items() if not k.startswith("_")}

    def _ack(self, order: dict[str, Any]) -> dict[str, Any]:
        fills = [f for f in self._fills if f["order_id"] == order["order_id"]]
        body: dict[str, Any] = {
            "order_id": order["order_id"],
            "fill_count": order["fill_count_fp"],
            "remaining_count": order["remaining_count_fp"],
            "ts_ms": int(time.time() * 1000),
            "client_order_id": order["client_order_id"],
        }
        if fills:
            body["average_fill_price"] = fills[0]["yes_price_dollars"]
            body["average_fee_paid"] = fills[0]["fee_cost"]
        return body

    def _create(self, request: httpx.Request, auth: dict[str, Any]) -> Any:
        try:
            body = json.loads(request.content or b"null")
        except ValueError:
            body = None
        invalid = self._validate(body)
        if invalid is not None:
            self._note(
                request,
                kind="create_order",
                body=body,
                outcome="invalide",
                status=invalid.status_code,
                **auth,
            )
            return invalid
        outcome = self._next("posts", "ok")
        self._note(request, kind="create_order", body=body, outcome=outcome, **auth)
        if outcome.startswith("slow:"):
            delay = float(outcome.split(":", 1)[1])

            async def _slow() -> httpx.Response:
                await asyncio.sleep(delay)
                order = self._new_order(body)
                return httpx.Response(201, json=self._ack(order))

            return _slow()
        if outcome == "ok":
            order = self._new_order(body)
            return httpx.Response(201, json=self._ack(order))
        if outcome == "timeout_found":
            self._new_order(body)
            raise httpx.ReadTimeout("délai dépassé (doublure)", request=request)
        if outcome == "timeout_lost":
            raise httpx.ReadTimeout("délai dépassé (doublure)", request=request)
        if outcome == "500_found":
            self._new_order(body)
            return _error(500, "internal_error", "internal error")
        if outcome == "500_lost":
            return _error(500, "internal_error", "internal error")
        if outcome == "garbage_found":
            self._new_order(body)
            return httpx.Response(200, text="<html>bad gateway</html>", headers={"content-type": "text/html"})
        if outcome.startswith("400:"):
            code = outcome.split(":", 1)[1]
            return _flat_error(400, code, f"order refused: {code}")
        if outcome == "401":
            return _error(401, "authentication_error", "invalid signature")
        if outcome == "403":
            return httpx.Response(
                403,
                json={"error": RESTRICTED_KEY},
            )
        if outcome == "409":
            return _error(409, "conflict", "conflicting order")
        if outcome == "429":
            return httpx.Response(429, json={"error": "too many requests"})
        raise AssertionError(f"issue de plan inconnue : {outcome}")

    def _cancel(self, request: httpx.Request, order_id: str, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("cancels", "ok")
        self._note(request, kind="cancel_order", order_id=order_id, outcome=outcome, **auth)
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        params = request.url.params
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return _error(404, "not_found", "order not found")
            if params.get("subaccount") != "0" or params.get("exchange_index") != str(
                order["exchange_index"]
            ):
                return _error(400, "invalid_parameters", "subaccount and exchange_index required")
            if params.get("market_ticker") not in (None, order["ticker"]):
                return _error(400, "invalid_parameters", "market_ticker does not match")
            if order["status"] != "resting":
                return _error(400, "invalid_order", "order is not resting")
            reduced = Decimal(order["remaining_count_fp"])
            order["status"] = "canceled"
            order["remaining_count_fp"] = "0.00"
            order["last_update_time"] = _iso(time.time())
            if outcome == "wrong_identity":
                body = {
                    "order_id": "ord-autre",
                    "reduced_by": "99.00",
                    "ts_ms": int(time.time() * 1000),
                    "client_order_id": "autre-ordre",
                }
            else:
                body = {
                    "order_id": order_id,
                    "reduced_by": _d2(reduced),
                    "ts_ms": int(time.time() * 1000),
                    "client_order_id": order["client_order_id"],
                }
        return httpx.Response(200, json=body)


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> KalshiDouble:
    """Branche la doublure sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = KalshiDouble(journal, plan)
    net.TRANSPORT = double.transport()
    return double
