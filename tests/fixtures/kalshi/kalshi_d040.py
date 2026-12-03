"""Doublure Kalshi de D-040 : sous-classe de `kalshi_d032.py` (gelée), dont seul le carnet change.

Le carnet de la doublure gelée (bids OUI 0,41, bids NON 0,56 : OUI 0,41 / 0,44) donne un prix NON miroir
de vente exact (1 − 0,44 = 0,56). Ici le meilleur bid NON est réglable par le plan :
- `yes_bid` (défaut "0.41") : meilleur bid OUI, taille 120 ;
- `no_bid` (défaut "0.58") : meilleur bid NON, taille 35,5 ; le prix vendeur OUI vaut 1 − `no_bid`.

Avec les défauts : OUI 0,41 / 0,42, et NON 0,58 / 0,59 ; calculés en flottant depuis le OUI, les prix NON
sont 1 − 0,42 = 0,5800000000000001 et 1 − 0,41 = 0,5900000000000001 (M-1 de l'audit final).

Exécution : un `bid` à p croise si p ≥ 1 − `no_bid` (rempli à ce prix, 35,5 au plus) ; un `ask` à p croise
si p ≤ `yes_bid` (rempli à ce prix, 120 au plus) ; le reste comme la doublure gelée (IOC, GTC, FOK,
`reduce_only`, frais du barème). Le journal, les signatures (`<journal>.sigs`) et l'état final
(`<journal>.final.json`) sont ceux de `kalshi_d032.py`. Aucune vraie clé, aucun appel réseau.
"""

from __future__ import annotations

import atexit
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from kalshi_d032 import KalshiDoubleD032
from kalshi_double import MARKETS, _d2, _error

YES_SIZE = Decimal("120")
NO_SIZE = Decimal("35.5")


class KalshiDoubleD040(KalshiDoubleD032):
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        plan = dict(plan or {})
        self.yes_bid = Decimal(str(plan.pop("yes_bid", "0.41")))
        self.no_bid = Decimal(str(plan.pop("no_bid", "0.58")))
        super().__init__(journal, plan)

    @property
    def yes_ask(self) -> Decimal:
        return 1 - self.no_bid

    def _orderbook(self, request: httpx.Request, ticker: str, auth: dict[str, Any]) -> httpx.Response:
        outcome = self._next("books", "ok")
        self._note(request, kind="orderbook", ticker=ticker, outcome=outcome, **auth)
        if ticker not in MARKETS:
            return _error(404, "not_found", "market not found")
        book = {
            "yes_dollars": [[f"{self.yes_bid:.4f}", f"{YES_SIZE:.2f}"], ["0.0500", "50.00"]],
            "no_dollars": [["0.0400", "10.00"], [f"{self.no_bid:.4f}", f"{NO_SIZE:.2f}"]],
        }
        return httpx.Response(200, json={"orderbook_fp": book})

    def _match(self, order: dict[str, Any]) -> None:
        side = order["book_side"]
        price = Decimal(order["yes_price_dollars"])
        count = Decimal(order["initial_count_fp"])
        if side == "bid":
            crosses, fill_px, available = price >= self.yes_ask, self.yes_ask, NO_SIZE
        else:
            crosses, fill_px, available = price <= self.yes_bid, self.yes_bid, YES_SIZE
        qty = min(count, available) if crosses else Decimal("0")
        net = self._positions.get(order["ticker"], Decimal("0"))
        if order["_reduce_only"]:
            reducible = max(net, Decimal("0")) if side == "ask" else max(-net, Decimal("0"))
            qty = min(qty, reducible)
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


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> KalshiDoubleD040:
    """Branche la doublure D-040 sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = KalshiDoubleD040(journal, plan)
    net.TRANSPORT = double.transport()
    atexit.register(double.dump)
    return double


__all__ = ["KalshiDoubleD040", "install"]
