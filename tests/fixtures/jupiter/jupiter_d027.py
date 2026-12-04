"""Doublure Jupiter Swap pour le renfort D-027 : sous-classe de la doublure hostile (D-024, lot 3).

Ni la doublure gelée (`jupiter_double.py`) ni la doublure hostile ne changent. Ajouts au plan :

- `orders` (GET /order avec taker), transactions à la limite des bornes ou piégées :
  - "lamports:<n>" : virement System de <n> lamports du wallet vers un tiers (le teneur de marché paie) ;
  - "create:<n>" : `CreateAccount` financé par le wallet (<n> lamports), le nouveau compte signe aussi ;
  - "token:<cas>:<unités>" : virement Token signé par le wallet (le teneur de marché paie). Cas :
    "other_source" (depuis un compte quelconque), "other_mint" (TransferChecked depuis l'ATA Bonk du
    wallet, mint Bonk), "third_party" (depuis l'ATA du jeton vendu vers le compte d'un tiers) ;
  - "payer_cu:<limite>:<prix>[:<annoncés>]" : le wallet paie les frais et signe seul ; Compute Budget
    `SetComputeUnitLimit` et `SetComputeUnitPrice` (µlamports/CU) ; `prioritizationFeeLamports` =
    <annoncés> dans la réponse si donné ;
- `/execute` d'une transaction à signataire unique (payée par le wallet) : vérifiée puis « Success » ;
- `rpc_slow` : <s> secondes d'attente sur chaque appel RPC après le premier `/execute` ;
- `kill_home` : dossier de données ; le kill switch y est posé pendant chaque GET /order avec taker.

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
from pathlib import Path
from typing import Any

import httpx
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import MessageV0, to_bytes_versioned
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import CreateAccountParams, TransferParams, create_account, transfer
from solders.token.associated import get_associated_token_address
from solders.transaction import VersionedTransaction

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jupiter_double as jd  # noqa: E402
from jupiter_hostile import COMPUTE_BUDGET, JUPITER_V6, HostileDouble, _head  # noqa: E402

SYSTEM_PROGRAM = "11111111111111111111111111111111"
THIRD_PARTY = Keypair().pubkey()
D027_ORDERS = ("lamports", "create", "token", "payer_cu")


def ata(owner: Pubkey, mint: str) -> Pubkey:
    return get_associated_token_address(owner, Pubkey.from_string(mint))


class SwapDoubleD027(HostileDouble):
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        super().__init__(journal, plan)
        self._executed = 0

    async def ahandle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        is_rpc = request.method == "POST" and "jup.ag" not in request.url.host
        if is_rpc and self.plan.get("rpc_slow") and self._executed:
            await asyncio.sleep(float(self.plan["rpc_slow"]))
        if path.endswith("/swap/v2/order") and request.url.params.get("taker"):
            home = self.plan.get("kill_home")
            if home:
                from brotrading.risk import KillSwitch

                KillSwitch(Path(home)).engage("doublure : kill pendant GET /order")
            with self._lock:
                head = _head(self.plan, "orders")
            if head.partition(":")[0] in D027_ORDERS:
                self._next("orders", "ok")
                return self._d027_order(request, head)
        return await super().ahandle(request)

    # --- GET /order : transactions sur mesure -------------------------------------------------------

    def _d027_order(self, request: httpx.Request, outcome: str) -> httpx.Response:
        params = dict(request.url.params)
        taker = Pubkey.from_string(params["taker"])
        with self._lock:
            self._seq += 1
            request_id = f"req-{self._seq}"
        body = self._quote_body(params)
        body["requestId"] = request_id
        amount = int(params["amount"])
        kind, _, arg = outcome.partition(":")
        route = Instruction(
            Pubkey.from_string(JUPITER_V6),
            b"\xe5\x17\xcbw\xc3\xb3\xb8\x01route",
            [AccountMeta(taker, True, True)],
        )
        extra: list[Instruction] = []
        cosigner: Keypair | None = None
        if kind == "lamports":
            extra.append(
                transfer(TransferParams(from_pubkey=taker, to_pubkey=THIRD_PARTY, lamports=int(arg)))
            )
        elif kind == "create":
            cosigner = Keypair()
            extra.append(
                create_account(
                    CreateAccountParams(
                        from_pubkey=taker,
                        to_pubkey=cosigner.pubkey(),
                        lamports=int(arg),
                        space=0,
                        owner=Pubkey.from_string(SYSTEM_PROGRAM),
                    )
                )
            )
        elif kind == "token":
            case, _, units = arg.partition(":")
            extra.append(self._token_ix(case, taker, params["inputMint"], int(units)))
        else:  # payer_cu
            parts = [int(part) for part in arg.split(":")]
            program = Pubkey.from_string(COMPUTE_BUDGET)
            extra.append(Instruction(program, bytes([2]) + parts[0].to_bytes(4, "little"), []))
            extra.append(Instruction(program, bytes([3]) + parts[1].to_bytes(8, "little"), []))
            if len(parts) > 2:
                body["prioritizationFeeLamports"] = parts[2]
        solo = kind == "payer_cu"
        record: dict[str, Any] = {
            "taker": taker,
            "amount": amount,
            "out": int(body["outAmount"]),
            "solo": solo,
        }
        if solo:
            message = MessageV0.try_compile(taker, [*extra, route], [], Hash.new_unique())
            signing = to_bytes_versioned(message)
            signatures = [Signature.default()]
            record["maker_sig"] = None
        else:
            maker = Keypair()
            memo = Instruction(
                Pubkey.from_string(jd.MEMO_PROGRAM),
                b"brotrading-doublure",
                [AccountMeta(maker.pubkey(), True, True), AccountMeta(taker, True, True)],
            )
            message = MessageV0.try_compile(maker.pubkey(), [memo, *extra, route], [], Hash.new_unique())
            signing = to_bytes_versioned(message)
            signatures = [Signature.default()] * message.header.num_required_signatures
            signatures[0] = maker.sign_message(signing)
            if cosigner is not None:
                signatures[list(message.account_keys).index(cosigner.pubkey())] = cosigner.sign_message(
                    signing
                )
            record["maker_sig"] = signatures[0]
            body.update(gasless=True, signatureFeePayer=str(maker.pubkey()), maker=str(maker.pubkey()))
        record["signing"] = signing
        body["transaction"] = base64.b64encode(
            bytes(VersionedTransaction.populate(message, signatures))
        ).decode()
        self._orders[request_id] = record
        self._note(request, kind="order", outcome=outcome, request_id=request_id)
        return httpx.Response(200, json=body)

    @staticmethod
    def _token_ix(case: str, taker: Pubkey, input_mint: str, units: int) -> Instruction:
        token = Pubkey.from_string(jd.TOKEN_PROGRAM)
        data = bytes([3]) + units.to_bytes(8, "little")
        if case == "other_source":
            metas = [Keypair().pubkey(), Keypair().pubkey()]
        elif case == "third_party":
            metas = [ata(taker, input_mint), ata(THIRD_PARTY, input_mint)]
        elif case == "other_mint":
            source = ata(taker, jd.BONK_MINT)
            return Instruction(
                token,
                bytes([12]) + units.to_bytes(8, "little") + bytes([5]),
                [
                    AccountMeta(source, False, True),
                    AccountMeta(Pubkey.from_string(jd.BONK_MINT), False, False),
                    AccountMeta(ata(THIRD_PARTY, jd.BONK_MINT), False, True),
                    AccountMeta(taker, True, False),
                ],
            )
        else:
            raise ValueError(f"cas de virement inconnu : {case}")
        return Instruction(
            token,
            data,
            [
                AccountMeta(metas[0], False, True),
                AccountMeta(metas[1], False, True),
                AccountMeta(taker, True, False),
            ],
        )

    # --- POST /execute : transaction payée et signée par le wallet seul -------------------------------

    def _execute(self, request: httpx.Request) -> httpx.Response:
        self._executed += 1
        body = json.loads(request.content or b"{}")
        order = self._orders.get(body.get("requestId"))
        if order is None or not order.get("solo"):
            return super()._execute(request)
        outcome = self._next("executes", "success")
        checks = {"msg_ok": False, "sig_ok": False}
        signature = str(Signature.default())
        try:
            signed = VersionedTransaction.from_bytes(base64.b64decode(body.get("signedTransaction", "")))
        except Exception:  # noqa: BLE001 - octets illisibles : les contrôles restent faux
            signed = None
        if signed is not None and len(signed.signatures) == 1:
            signature = str(signed.signatures[0])
            checks["msg_ok"] = to_bytes_versioned(signed.message) == order["signing"]
            checks["sig_ok"] = signed.signatures[0].verify(order["taker"], order["signing"])
        self._note(
            request, kind="execute", outcome=outcome, request_id=body.get("requestId"), body=body, **checks
        )
        if outcome.startswith("failed:") or not all(checks.values()):
            code = int(outcome.split(":", 1)[1]) if outcome.startswith("failed:") else -2
            return httpx.Response(
                200, json={"status": "Failed", "signature": signature, "error": "Swap failed", "code": code}
            )
        real_out = order["out"] - order["out"] * int(self.plan.get("real_delta_bps", 30)) // 10_000
        return httpx.Response(
            200,
            json={
                "status": "Success",
                "signature": signature,
                "slot": "321",
                "code": 0,
                "totalInputAmount": str(order["amount"]),
                "totalOutputAmount": str(real_out),
                "inputAmountResult": str(order["amount"]),
                "outputAmountResult": str(real_out),
                "swapEvents": [],
            },
        )


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> SwapDoubleD027:
    """Branche la doublure D-027 sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = SwapDoubleD027(journal, plan)
    net.TRANSPORT = double.transport()
    return double
