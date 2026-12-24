"""Doublure des flux de SOL chez Jupiter (`GET /tokens/v2/search?query=<mint>`), ajoutée à celle des tours.

Forme relevée en direct le 2026-12-24 (lecture seule, sans clé) : une liste d'un jeton, avec `stats5m`,
`stats1h`, `stats6h` et `stats24h` ; `updatedAt` change toutes les 10 à 20 secondes.

`plan["flux"]` : « ok » (défaut), « 503 », « 429 », « charabia », « autre » (un autre jeton), « coupure »
(erreur réseau), « corrompue » (compression illisible), ou un nombre : secondes virtuelles d'attente avant la
réponse.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import updown_double

MINT = "So11111111111111111111111111111111111111112"
# Des valeurs reconnaissables : leur trace dans une question posée à Claude serait une fuite.
ACHATS, VENTES, ACHETEURS = 4960801.27, 4022933.28, 50297
PERIODES = ("5m", "1h", "6h", "24h")


def jeton(**change: Any) -> dict[str, Any]:
    stats = {
        "priceChange": 0.0942, "liquidityChange": 31.72, "volumeChange": 12.51, "buyVolume": ACHATS,
        "sellVolume": VENTES, "buyOrganicVolume": 19424.92, "sellOrganicVolume": 32717.89, "numBuys": 40146,
        "numSells": 48764, "numTraders": 23692, "numOrganicBuyers": 188, "numNetBuyers": ACHETEURS,
    }  # fmt: skip
    return {
        "id": MINT, "name": "Wrapped SOL", "symbol": "SOL", "usdPrice": 60.52, "liquidity": 911105951.06,
        "holderCount": 3820662, "updatedAt": "2026-12-24T12:13:20.169938507Z",
        **{f"stats{periode}": dict(stats) for periode in PERIODES}, **change,
    }  # fmt: skip


class FluxDouble(updown_double.UpDownDouble):
    def handle(self, request: httpx.Request) -> Any:
        if not request.url.path.startswith("/tokens/"):
            return super().handle(request)
        with self._lock, self.journal.open("a", encoding="utf-8") as handle:
            entry = {
                "t": round(self.now() - self.first, 1), "host": request.url.host, "method": request.method,
                "path": request.url.path, "query": dict(request.url.params),
                "key": request.headers.get("x-api-key"),
            }  # fmt: skip
            handle.write(json.dumps(entry) + "\n")
        return self._flux(self.plan.get("flux", "ok"))

    async def _flux(self, planned: str | float) -> httpx.Response:
        if not isinstance(planned, str):
            await asyncio.sleep(planned / self.speed)
        if planned == "coupure":
            raise httpx.ConnectError("réseau coupé")
        if planned == "corrompue":
            raise httpx.DecodingError("compression illisible")
        if planned in ("503", "429"):
            headers = {"Retry-After": "60"} if planned == "429" else {}
            return httpx.Response(int(planned), json={"message": "en panne"}, headers=headers)
        if planned == "charabia":
            return httpx.Response(200, text="<html>")
        return httpx.Response(200, json=[jeton(id="autre") if planned == "autre" else jeton()])


def install(journal: str, plan: dict[str, Any] | None = None, speed: float = 30.0) -> Any:
    """Comme `updown_double.install`, avec les flux. Lecture demandée 100 s avant la décision, soit plus de
    3 s réelles : une machine de CI lente ne doit pas la manquer."""
    import brotrading.strategies.builtin.updown as strategy

    updown_double.UpDownDouble = FluxDouble
    strategy.FLOW_LEAD_SECS = 100.0
    return updown_double.install(journal, plan, speed)
