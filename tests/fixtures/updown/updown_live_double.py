"""Doublure du mode réel : les tours et les prix de `updown_double`, les ordres de `jupiter_predict_double`.

Les ordres sont de vraies transactions Solana construites localement avec une clé jetable ; rien ne sort.
`orders_delay` : secondes virtuelles avant la réponse de `POST /orders`.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jupiter_predict"))
import jupiter_predict_double as trading  # noqa: E402
from updown_double import install  # noqa: E402

ORDER_ROUTES = ("/orders", "/execute", "/history", "/positions", "/trading-status")


class _Prices(dict):
    def __init__(self, double: Any) -> None:
        super().__init__(trading.PRICING)
        self._double = double

    def __contains__(self, market_id: object) -> bool:
        return True

    def __missing__(self, market_id: str) -> dict[str, int]:
        bid, ask = self._double.book()
        if market_id.endswith("-1"):
            bid, ask = 1 - ask, 1 - bid
        return {"buyYesPriceUsd": round(ask * 1e6), "sellYesPriceUsd": round(bid * 1e6)}


def install_live(journal: str, plan: dict[str, Any], trades: dict[str, Any], speed: float = 90.0) -> Any:
    import brotrading.net as net

    rounds = install(journal, plan, speed)
    trading.PRICING = _Prices(rounds)
    trading.REAL_BUY_PRICE = round(rounds.book()[1] * 1e6)
    orders = trading.JupiterPredictDouble(journal + ".ordres", trades)

    def handle(request: httpx.Request) -> httpx.Response:
        route = request.url.path.removeprefix("/prediction/v1")
        if request.url.host == "rpc.doublure.test" or route.startswith(ORDER_ROUTES):
            if route == "/orders" and request.method == "POST":
                time.sleep(plan.get("orders_delay", 0) / speed)
            return orders.handle(request)
        return rounds.handle(request)

    net.TRANSPORT = httpx.MockTransport(handle)
    return rounds
