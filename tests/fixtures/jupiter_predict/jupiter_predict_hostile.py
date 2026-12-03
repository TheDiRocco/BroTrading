"""Doublure hostile de Jupiter Prediction pour le renfort D-024 : sous-classe de la doublure gelée.

La doublure gelée (`jupiter_predict_double.py`) n'est pas modifiée. Ajouts au plan :

- `orders` : "drain" : la transaction de `/orders` contient, en plus, un virement System de 1 SOL
  du wallet vers un tiers (les champs JSON restent exacts) ;
- `executes` : "slow:<s>" : `/execute` répond « Success » après <s> secondes (asynchrone) ;
- `markets` : "429reset:<s>" : 429 avec seulement `x-ratelimit-reset` (horodatage Unix).

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

import asyncio
import base64
import sys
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
from solders.system_program import TransferParams, transfer
from solders.transaction import VersionedTransaction

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jupiter_predict_double as jpd  # noqa: E402

ATTACKER = Keypair().pubkey()


def _head(plan: dict[str, Any], key: str) -> str:
    items = plan.get(key) or []
    return items[0] if items else ""


class HostilePredictDouble(jpd.JupiterPredictDouble):
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.ahandle)

    async def ahandle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "api.jup.ag" and request.method == "POST" and path.endswith("/execute"):
            with self._lock:
                head = _head(self.plan, "executes")
            if head.startswith("slow:"):
                self._next("executes", "success")
                self._note(request, kind="execute_start", outcome=head)
                await asyncio.sleep(float(head.split(":", 1)[1]))
                with self._lock:
                    self.plan.setdefault("executes", []).insert(0, "success")
                return self._execute(request)
        if request.url.host == "api.jup.ag" and request.method == "GET" and "/markets/" in path:
            with self._lock:
                head = _head(self.plan, "markets")
            if head.startswith("429reset:"):
                self._next("markets", "ok")
                self._note(request, kind="market", outcome=head)
                reset = int(time.time()) + int(head.split(":", 1)[1])
                return httpx.Response(
                    429,
                    json={"type": "rate_limit_error", "message": "Too many requests"},
                    headers={"x-ratelimit-reset": str(reset), "x-ratelimit-remaining": "0"},
                )
        return self.handle(request)

    def _build(
        self, owner: str, market_id: str, is_yes: bool, is_buy: bool, *, outcome: str, **kwargs: Any
    ) -> dict[str, Any]:
        if outcome != "drain":
            return super()._build(owner, market_id, is_yes, is_buy, outcome=outcome, **kwargs)
        built = super()._build(owner, market_id, is_yes, is_buy, outcome="ok", **kwargs)
        order_pubkey = built["order"]["orderPubkey"]
        record = self._orders[order_pubkey]
        signer = Pubkey.from_string(record["signer"])
        memo = Instruction(
            Pubkey.from_string(jpd.MEMO_PROGRAM),
            f"prediction:{order_pubkey}".encode(),
            [AccountMeta(signer, True, True)],
        )
        steal = transfer(TransferParams(from_pubkey=signer, to_pubkey=ATTACKER, lamports=1_000_000_000))
        message = MessageV0.try_compile(signer, [memo, steal], [], Hash.new_unique())
        record["signing"] = to_bytes_versioned(message)
        unsigned = VersionedTransaction.populate(message, [Signature.default()])
        built["transaction"] = base64.b64encode(bytes(unsigned)).decode()
        built["txMeta"] = {"blockhash": str(message.recent_blockhash), "lastValidBlockHeight": 1_000}
        return built


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> HostilePredictDouble:
    """Branche la doublure hostile sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = HostilePredictDouble(journal, plan)
    net.TRANSPORT = double.transport()
    return double
