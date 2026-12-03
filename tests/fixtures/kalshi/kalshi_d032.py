"""Doublure Kalshi de D-032 : sous-classe de la doublure gelée `kalshi_double.py`, qui ne change pas.

Ajouts au plan (chaque liste est consommée dans l'ordre, puis vaut le défaut de la doublure gelée) :
- `posts` (création), issues en plus de celles de la doublure gelée :
  - `late:<s>` : délai dépassé (ReadTimeout), l'ordre n'est créé chez Kalshi que `s` secondes plus tard ;
  - `late500:<s>` : HTTP 500, l'ordre n'est créé que `s` secondes plus tard ;
  - `connect_error`, `connect_timeout` : la connexion échoue, rien n'est parti ;
  - `409_found` : l'ordre est créé (requête rejouée en amont), la réponse vue est un 409
    `duplicate_client_order_id` ; `404_found` : créé, réponse 404 `not_found` ;
  - `404_lost` : 404 `not_found`, rien n'est créé ;
  - `wrong_ack` : l'ordre est créé, mais l'accusé (201) parle de l'ordre précédent (autre `order_id`,
    autre `client_order_id`) ;
- `lists_oldest_first` : vrai = `GET /portfolio/orders` liste du plus ancien au plus récent ;
- `page_size` : nombre d'ordres par page de `GET /portfolio/orders` (curseur `p<n>`), quelle que soit
  la `limit` demandée ; `min_ts` (secondes Unix) écarte les ordres créés avant ;
- `dry_asks` : tickers sans acheteur (un `ask` n'y croise jamais : pas de contrepartie) ;
- `fill_later` : secondes ; un ordre au repos depuis ce délai est rempli de son reste, à son prix ;
- `fee_cost` : frais (`fee_cost`, chaîne) de chaque fill, à la place du barème ;
- `fills_hidden_reads` : nombre de lectures de `GET /portfolio/fills` d'un ordre qui ne le listent pas
  encore (fills listés en retard) ;
- `cancels` : `slow:<s>` en plus (l'annulation répond après `s` secondes) ;
- `fill_before_cancel` : vrai = un ordre au repos est rempli juste avant que son annulation arrive
  (Kalshi répond alors « order is not resting ») ;
- `positions_reads` (GET /portfolio/positions) : `ok` (défaut), `500`, `400` ;
- `bad_shard` : tickers dont le marché porte un `exchange_index` illisible ;
- `resting_bot` : ordres au repos déjà présents, avec leur `client_order_id`
  (`[{ticker, side, price, count, client_order_id}]`).

La doublure note aussi chaque valeur `KALSHI-ACCESS-SIGNATURE` reçue dans `<journal>.sigs` (une par
ligne), et l'état final de Kalshi (positions nettes, ordres) dans `<journal>.final.json` à la sortie du
processus. Aucune vraie clé, aucun appel réseau.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from kalshi_double import (
    ASK_SIZE,
    ASK_YES,
    BID_SIZE,
    BID_YES,
    MARKETS,
    KalshiDouble,
    _d2,
    _error,
    market_body,
)

D032_POSTS = (
    "late",
    "late500",
    "connect_error",
    "connect_timeout",
    "409_found",
    "404_found",
    "404_lost",
    "wrong_ack",
)


class KalshiDoubleD032(KalshiDouble):
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        self._created_at: dict[str, float] = {}
        self._fill_reads: dict[str, int] = {}
        super().__init__(journal, plan)
        for spec in self.plan.get("resting_bot") or []:
            self._new_order(
                {
                    "ticker": spec["ticker"],
                    "side": spec["side"],
                    "price": spec["price"],
                    "count": spec["count"],
                    "time_in_force": "good_till_canceled",
                    "client_order_id": spec["client_order_id"],
                    "self_trade_prevention_type": "taker_at_cross",
                },
                match=False,
            )
        self.sigs = Path(f"{self.journal}.sigs")
        self.final = Path(f"{self.journal}.final.json")

    # --- outillage ---------------------------------------------------------------------------------

    def _peek(self, key: str, default: str) -> str:
        with self._lock:
            items = self.plan.get(key) or []
            return items[0] if items else default

    def handle(self, request: httpx.Request) -> Any:
        signature = request.headers.get("KALSHI-ACCESS-SIGNATURE")
        if signature:
            with self._lock, self.sigs.open("a", encoding="utf-8") as fh:
                fh.write(signature + "\n")
        self._advance_later()
        return super().handle(request)

    def dump(self) -> None:
        with self._lock:
            state = {
                "positions": {t: _d2(v) for t, v in sorted(self._positions.items())},
                "orders": [
                    {
                        "order_id": o["order_id"],
                        "client_order_id": o["client_order_id"],
                        "ticker": o["ticker"],
                        "book_side": o["book_side"],
                        "status": o["status"],
                        "fill_count_fp": o["fill_count_fp"],
                    }
                    for o in self._orders.values()
                ],
            }
        self.final.write_text(json.dumps(state), encoding="utf-8")

    # --- marché ------------------------------------------------------------------------------------

    def _market(self, request: httpx.Request, ticker: str, auth: dict[str, Any]) -> httpx.Response:
        response = super()._market(request, ticker, auth)
        if ticker in (self.plan.get("bad_shard") or []) and response.status_code == 200:
            body = response.json()
            body["market"]["exchange_index"] = "shard-illisible"
            return httpx.Response(200, json=body)
        return response

    # --- ordres ------------------------------------------------------------------------------------

    def _new_order(self, body: dict[str, Any], match: bool = True) -> dict[str, Any]:
        with self._lock:
            order = super()._new_order(body, match=False)
            self._created_at[order["order_id"]] = time.time()
            if match:
                self._match(order)
            return order

    def _match(self, order: dict[str, Any]) -> None:
        """Comme la doublure gelée, avec des tickers sans acheteur (`dry_asks`)."""
        side = order["book_side"]
        price = Decimal(order["yes_price_dollars"])
        count = Decimal(order["initial_count_fp"])
        if side == "bid":
            crosses, fill_px, available = price >= ASK_YES, ASK_YES, ASK_SIZE
        else:
            crosses, fill_px, available = price <= BID_YES, BID_YES, BID_SIZE
            if order["ticker"] in (self.plan.get("dry_asks") or []):
                crosses = False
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
        super()._add_fill(order, qty, yes_price)
        fee = self.plan.get("fee_cost")
        if fee is not None:
            self._fills[-1]["fee_cost"] = str(fee)

    def _fill_rest(self, order: dict[str, Any]) -> None:
        rest = Decimal(order["remaining_count_fp"])
        if order["status"] != "resting" or rest <= 0:
            return
        self._add_fill(order, rest, Decimal(order["yes_price_dollars"]))
        order["remaining_count_fp"] = "0.00"
        order["status"] = "executed"

    def _advance_later(self) -> None:
        after = self.plan.get("fill_later")
        if after is None:
            return
        now = time.time()
        with self._lock:
            for order in list(self._orders.values()):
                created = self._created_at.get(order["order_id"], now)
                if order["client_order_id"] and now - created >= float(after):
                    self._fill_rest(order)

    def _create(self, request: httpx.Request, auth: dict[str, Any]) -> Any:
        outcome = self._peek("posts", "ok")
        if outcome.split(":", 1)[0] not in D032_POSTS:
            return super()._create(request, auth)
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
        kind, _, arg = outcome.partition(":")
        if kind in ("late", "late500"):
            timer = threading.Timer(float(arg), self._new_order, args=(body,))
            timer.daemon = True
            timer.start()
            if kind == "late":
                raise httpx.ReadTimeout("délai dépassé (doublure)", request=request)
            return _error(500, "internal_error", "internal error")
        if kind == "connect_error":
            raise httpx.ConnectError("connexion refusée (doublure)", request=request)
        if kind == "connect_timeout":
            raise httpx.ConnectTimeout("connexion trop lente (doublure)", request=request)
        if kind == "409_found":
            self._new_order(body)
            return _error(409, "duplicate_client_order_id", "client_order_id already used")
        if kind == "404_found":
            self._new_order(body)
            return _error(404, "not_found", "not found")
        if kind == "404_lost":
            return _error(404, "not_found", "not found")
        # wrong_ack : l'ordre est créé, l'accusé parle de l'ordre précédent.
        with self._lock:
            previous = list(self._orders.values())[-1] if self._orders else None
            order = self._new_order(body)
            ack = self._ack(previous if previous is not None else order)
        return httpx.Response(201, json=ack)

    def _orders_list(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("lists", "ok")
        self._note(request, kind="orders_list", outcome=outcome, **auth)
        if outcome == "neterr":
            raise httpx.ConnectError("réseau coupé (doublure)", request=request)
        if outcome == "500":
            return _error(500, "internal_error", "internal error")
        params = request.url.params
        ticker, status = params.get("ticker"), params.get("status")
        min_ts = params.get("min_ts")
        with self._lock:
            rows = list(self._orders.values())
            if not self.plan.get("lists_oldest_first"):
                rows.reverse()
            rows = [
                o
                for o in rows
                if (ticker is None or o["ticker"] == ticker)
                and (status is None or o["status"] == status)
                and (min_ts is None or self._created_at.get(o["order_id"], 0) >= int(min_ts))
            ]
            orders = [self._public_order(o) for o in rows]
        size = self.plan.get("page_size")
        if not size:
            return httpx.Response(200, json={"orders": orders, "cursor": ""})
        cursor = params.get("cursor") or ""
        start = int(cursor[1:]) if cursor.startswith("p") else 0
        page = orders[start : start + int(size)]
        following = f"p{start + int(size)}" if start + int(size) < len(orders) else ""
        return httpx.Response(200, json={"orders": page, "cursor": following})

    def _fills_route(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        hidden = int(self.plan.get("fills_hidden_reads") or 0)
        order_id = request.url.params.get("order_id")
        if hidden and order_id:
            with self._lock:
                seen = self._fill_reads.get(order_id, 0)
                self._fill_reads[order_id] = seen + 1
            if seen < hidden:
                self._next("fill_reads", "ok")
                self._note(request, kind="fills", outcome="cache", **auth)
                return httpx.Response(200, json={"fills": [], "cursor": ""})
        return super()._fills_route(request, auth)

    def _positions_route(self, request: httpx.Request, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("positions_reads", "ok")
        if outcome == "500":
            self._note(request, kind="positions", outcome="500", **auth)
            return _error(500, "internal_error", "internal error")
        if outcome == "400":
            self._note(request, kind="positions", outcome="400", **auth)
            return _error(400, "bad_request", "bad request")
        return super()._positions_route(request, auth)

    def _cancel(self, request: httpx.Request, order_id: str, auth: dict[str, Any]) -> Any:
        outcome = self._peek("cancels", "ok")
        if self.plan.get("fill_before_cancel"):
            with self._lock:
                order = self._orders.get(order_id)
                if order is not None:
                    self._fill_rest(order)
        if outcome.startswith("slow:"):
            self._next("cancels", "ok")
            delay = float(outcome.split(":", 1)[1])

            async def _slow() -> httpx.Response:
                await asyncio.sleep(delay)
                with self._lock:
                    self.plan.setdefault("cancels", []).insert(0, "ok")
                return super(KalshiDoubleD032, self)._cancel(request, order_id, auth)

            return _slow()
        return super()._cancel(request, order_id, auth)


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> KalshiDoubleD032:
    """Branche la doublure D-032 sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = KalshiDoubleD032(journal, plan)
    net.TRANSPORT = double.transport()
    atexit.register(double.dump)
    return double


__all__ = ["MARKETS", "KalshiDoubleD032", "install", "market_body"]
