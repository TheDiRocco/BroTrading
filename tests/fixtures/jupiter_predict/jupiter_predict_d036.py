"""Doublure Jupiter Prediction pour le renfort D-036 (point I, O-134) : sous-classe de la doublure D-027.

Ni la doublure gelée (`jupiter_predict_double.py`), ni la doublure hostile, ni la doublure D-027 ne
changent. La doublure D-027 fait monter la hauteur de `lastValidBlockHeight − 3` par pas de 2, avec un
`lastValidBlockHeight` fixe (1 000) ; un statut y est atterri ou absent. Ici, tout se règle par le plan :

- `last_valid` : `lastValidBlockHeight` rendu dans `txMeta` par `POST /orders` (propre à l'ordre) ;
- `height_start`, `height_step`, `height_max` : `getBlockHeight` rend `height_start`, puis monte de
  `height_step` à chaque lecture, sans dépasser `height_max` (s'il est donné) ;
- `statuses` : état rendu par chaque lecture de `getSignatureStatuses`, dans l'ordre (le dernier se
  répète) :
  - "absent" : `null` (signature inconnue du RPC) ;
  - "processed" : connue, `confirmationStatus` « processed » (ni atterrie, ni absente) ;
  - "confirmed" : atterrie, réussie (`err` nul), `confirmationStatus` « confirmed » ;
  - "chain" : la course entre le statut et la hauteur. La transaction devient visible (« confirmed »)
    quand la chaîne a atteint `visible_from` : la hauteur de la chaîne est la dernière rendue par
    `getBlockHeight`. Un statut lu juste après la hauteur voit donc l'état de cette hauteur ; un statut
    lu avant voit l'état de la hauteur précédente.
- `executes` (doublure D-027) : "failed_landed" (le keeper remplit l'ordre une fois suivi) ou
  "failed_lost" (l'ordre n'existe pas chez le keeper : `/orders/status` répond 404).

Chaque lecture est notée au journal (`kind` "rpc") avec la hauteur rendue (`height`) ou l'état rendu
(`state`) et la hauteur de la chaîne au moment de la lecture (`chain_height`), plus l'horodatage `t`
(`time.monotonic()`) de la doublure gelée.

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jupiter_predict_d027 import PredictDoubleD027  # noqa: E402

STATES = ("absent", "processed", "confirmed", "chain")


class PredictDoubleD036(PredictDoubleD027):
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        super().__init__(journal, plan)
        step = int(self.plan.get("height_step", 1))
        self._step = step
        self._height = int(self.plan.get("height_start", self._height))
        self._chain_height = self._height - step  # hauteur de la chaîne avant la première lecture
        self._reads = 0
        unknown = [s for s in self.plan.get("statuses", []) if s not in STATES]
        if unknown:
            raise ValueError(f"états inconnus dans le plan : {unknown}")

    # --- POST /orders : `lastValidBlockHeight` propre à l'ordre ----------------------------------------

    def _build(
        self, owner: str, market_id: str, is_yes: bool, is_buy: bool, *, outcome: str, **kwargs: Any
    ) -> dict[str, Any]:
        built = super()._build(owner, market_id, is_yes, is_buy, outcome=outcome, **kwargs)
        if "last_valid" in self.plan and isinstance(built.get("txMeta"), dict):
            built["txMeta"]["lastValidBlockHeight"] = int(self.plan["last_valid"])
        return built

    # --- RPC Solana : hauteur et statut sur mesure ------------------------------------------------------

    def _state(self) -> str:
        statuses = self.plan.get("statuses") or ["absent"]
        state = statuses[min(self._reads, len(statuses) - 1)]
        self._reads += 1
        if state == "chain":
            visible = self._chain_height >= int(self.plan["visible_from"])
            return "confirmed" if visible else "absent"
        return state

    def _rpc(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content or b"{}")
        method = payload.get("method") if isinstance(payload, dict) else None
        if method not in ("getSignatureStatuses", "getBlockHeight"):
            return super()._rpc(request)
        params = payload.get("params", [])
        answer: dict[str, Any] = {"jsonrpc": "2.0", "id": payload.get("id")}
        if method == "getBlockHeight":
            with self._lock:
                height = self._height
                self._chain_height = height
                top = self.plan.get("height_max")
                self._height = height + self._step if top is None else min(height + self._step, int(top))
            self._note(request, kind="rpc", rpc_method=method, rpc_params=params, height=height)
            answer["result"] = height
            return httpx.Response(200, json=answer)
        signatures = params[0] if params and isinstance(params[0], list) else []
        with self._lock:
            state = self._state()
            chain_height = self._chain_height
        self._note(
            request, kind="rpc", rpc_method=method, rpc_params=params, state=state, chain_height=chain_height
        )
        value: list[Any] = []
        for _signature in signatures:
            if state == "absent":
                value.append(None)
                continue
            value.append(
                {
                    "slot": 4242,
                    "confirmations": 0 if state == "processed" else None,
                    "err": None,
                    "status": {"Ok": None},
                    "confirmationStatus": state,
                }
            )
        answer["result"] = {"context": {"slot": 4243}, "value": value}
        return httpx.Response(200, json=answer)


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> PredictDoubleD036:
    """Branche la doublure D-036 sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = PredictDoubleD036(journal, plan)
    net.TRANSPORT = double.transport()
    return double
