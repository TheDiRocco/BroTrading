"""Doublure du mode réel : les tours et les prix de `updown_double`, les ordres de `jupiter_predict_double`.

Les ordres sont de vraies transactions Solana construites localement avec une clé jetable ; rien ne sort.
`orders_delay` : secondes virtuelles avant la réponse de `POST /orders`. `fee_bps` : frais annoncés (100).
"""

from __future__ import annotations

import asyncio
import sys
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
    trading.FEE_RATE_BPS = plan.get("fee_bps", 100)
    trading.REAL_BUY_PRICE = round(rounds.book()[1] * 1e6)
    orders = trading.JupiterPredictDouble(journal + ".ordres", trades)

    async def slowly(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(plan["orders_delay"] / speed)  # le nœud continue de tourner pendant l'attente
        return orders.handle(request)

    def handle(request: httpx.Request) -> Any:
        route = request.url.path.removeprefix("/prediction/v1")
        if request.url.host == "rpc.doublure.test" or route.startswith(ORDER_ROUTES):
            if route == "/orders" and request.method == "POST" and plan.get("orders_delay"):
                return slowly(request)
            return orders.handle(request)
        return rounds.handle(request)

    net.TRANSPORT = httpx.MockTransport(handle)
    return rounds
