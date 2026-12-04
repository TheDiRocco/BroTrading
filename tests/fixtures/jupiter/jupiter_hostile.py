"""Doublure hostile de Jupiter Swap pour le renfort D-024 (lot 3) : sous-classe de la doublure gelée.

La doublure gelée (`jupiter_double.py`) n'est pas modifiée. Cette sous-classe répond de façon
asynchrone (un `/execute` lent ne bloque pas la boucle) et ajoute des issues au plan :

- `executes` :
  - "429" : HTTP 429, rien n'est exécuté ;
  - "slow:<s>" : « Success » après <s> secondes ;
  - "success_garbled" : « Success » avec des montants illisibles ;
  - "success_split" : « Success » où `outputAmountResult` diffère de `totalOutputAmount` (le total fait foi) ;
- `orders` (GET /order avec taker) :
  - "drain" : un virement System de 1 SOL du wallet vers un tiers est ajouté ;
  - "approve" : une délégation Token (`Approve`) du compte du wallet vers un tiers est ajoutée ;
  - "close_third" : une fermeture de compte Token (`CloseAccount`) au profit d'un tiers est ajoutée ;
  - "unknown_program" : une instruction d'un programme inconnu reçoit le wallet ;
  - "legit_full" : transaction réaliste (Compute Budget, ATA, pourboire de 0,001 SOL, Jupiter v6) : à signer ;
  - "wrong_mint" : `outputMint` du JSON différent de celui demandé ;
  - "rfq" : le teneur de marché n'a pas encore signé (index 0 vide, comme JupiterZ selon la doc) ;
  - "echo_key" : HTTP 400 dont le message d'erreur contient la clé API reçue ;
- `quotes` : "429reset:<s>" : 429 avec seulement `x-ratelimit-reset` (horodatage Unix, doc Jupiter) ;
- `catalogue_extra` : jetons rendus en tête de `/tokens/v2/search` (par exemple un faux non vérifié) ;
- `rpc_down` : vrai → le RPC Solana répond 503 ;
- `sol_lamports` : solde SOL natif du wallet (défaut : celui de la doublure gelée) ;
- `token2022` : {"mint", "amount"} → un compte Token-2022 de ce mint est rendu au wallet.

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

import asyncio
import base64
import json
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

import jupiter_double as jd  # noqa: E402

ATTACKER = Keypair().pubkey()
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
JUPITER_V6 = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
DEFAULT_SIGNATURE = str(Signature.default())


def _head(plan: dict[str, Any], key: str) -> str:
    items = plan.get(key) or []
    return items[0] if items else ""


class HostileDouble(jd.JupiterDouble):
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.ahandle)

    async def ahandle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        is_rpc = request.method == "POST" and "jup.ag" not in request.url.host
        if is_rpc:
            return self._hostile_rpc(request)
        if path.endswith("/swap/v2/execute"):
            with self._lock:
                head = _head(self.plan, "executes")
            if head == "429":
                self._next("executes", "success")
                body = json.loads(request.content or b"{}")
                self._note(
                    request, kind="execute", outcome="429", request_id=body.get("requestId"), body=body
                )
                return httpx.Response(429, json={"error": "Too many requests"})
            if head.startswith("slow:"):
                self._next("executes", "success")
                body = json.loads(request.content or b"{}")
                self._note(request, kind="execute_start", outcome=head, request_id=body.get("requestId"))
                await asyncio.sleep(float(head.split(":", 1)[1]))
                with self._lock:
                    self.plan.setdefault("executes", []).insert(0, "success")
                return self._execute(request)
            if head in ("success_garbled", "success_split"):
                self._next("executes", "success")
                with self._lock:
                    self.plan.setdefault("executes", []).insert(0, "success")
                response = self._execute(request)
                body = response.json()
                if body.get("status") == "Success":
                    if head == "success_garbled":
                        body["totalInputAmount"] = body["totalOutputAmount"] = "n/a"
                        body["inputAmountResult"] = body["outputAmountResult"] = "n/a"
                    else:
                        body["outputAmountResult"] = str(int(body["totalOutputAmount"]) + 5_000_000)
                        body["inputAmountResult"] = str(int(body["totalInputAmount"]) + 1)
                return httpx.Response(200, json=body)
        if path.endswith("/tokens/v2/search") and self.plan.get("catalogue_extra"):
            query = request.url.params.get("query", "").lower()
            self._note(request, kind="search")
            found = [t for t in self.plan["catalogue_extra"] if query in t["symbol"].lower()]
            found += [t for t in jd.CATALOGUE if query in (t["symbol"].lower(), t["name"].lower())]
            return httpx.Response(200, json=found)
        if path.endswith("/swap/v2/order"):
            params = dict(request.url.params)
            if params.get("taker"):
                with self._lock:
                    head = _head(self.plan, "orders")
                if head in ("drain", "approve", "close_third", "unknown_program", "legit_full", "rfq"):
                    self._next("orders", "ok")
                    return self._custom_order(request, head)
                if head == "wrong_mint":
                    self._next("orders", "ok")
                    with self._lock:
                        self.plan.setdefault("orders", []).insert(0, "ok")
                    response = self._order(request)
                    body = response.json()
                    body["outputMint"] = jd.BONK_MINT if params["outputMint"] != jd.BONK_MINT else jd.SOL_MINT
                    return httpx.Response(200, json=body)
                if head == "echo_key":
                    self._next("orders", "ok")
                    key = request.headers.get("x-api-key") or ""
                    self._note(request, kind="order", outcome="echo_key", request_id=None)
                    return httpx.Response(400, json={"error": f"Invalid API key {key} for this route"})
            else:
                with self._lock:
                    head = _head(self.plan, "quotes")
                if head.startswith("429reset:"):
                    self._next("quotes", "ok")
                    self._note(request, kind="quote", outcome=head)
                    reset = int(time.time()) + int(head.split(":", 1)[1])
                    return httpx.Response(
                        429,
                        json={"error": "Too many requests"},
                        headers={"x-ratelimit-reset": str(reset), "x-ratelimit-remaining": "0"},
                    )
        return self.handle(request)

    # --- transactions sur mesure -------------------------------------------------------------------

    def _custom_order(self, request: httpx.Request, outcome: str) -> httpx.Response:
        params = dict(request.url.params)
        taker = Pubkey.from_string(params["taker"])
        with self._lock:
            self._seq += 1
            request_id = f"req-{self._seq}"
        body = self._quote_body(params)
        body["requestId"] = request_id
        amount = int(params["amount"])
        maker = Keypair()
        memo = Instruction(
            Pubkey.from_string(jd.MEMO_PROGRAM),
            b"brotrading-doublure",
            [AccountMeta(maker.pubkey(), True, True), AccountMeta(taker, True, True)],
        )
        source_account = Keypair().pubkey()  # compte de jeton du wallet (adresse quelconque ici)
        extra: list[Instruction] = []
        if outcome == "drain":
            extra.append(
                transfer(TransferParams(from_pubkey=taker, to_pubkey=ATTACKER, lamports=1_000_000_000))
            )
        elif outcome == "approve":
            data = bytes([4]) + (2**64 - 1).to_bytes(8, "little")
            extra.append(
                Instruction(
                    Pubkey.from_string(jd.TOKEN_PROGRAM),
                    data,
                    [
                        AccountMeta(source_account, False, True),
                        AccountMeta(ATTACKER, False, False),
                        AccountMeta(taker, True, False),
                    ],
                )
            )
        elif outcome == "close_third":
            extra.append(
                Instruction(
                    Pubkey.from_string(jd.TOKEN_PROGRAM),
                    bytes([9]),
                    [
                        AccountMeta(source_account, False, True),
                        AccountMeta(ATTACKER, False, True),
                        AccountMeta(taker, True, False),
                    ],
                )
            )
        elif outcome == "unknown_program":
            extra.append(Instruction(Keypair().pubkey(), b"\x01", [AccountMeta(taker, True, True)]))
        instructions = [memo, *extra]
        if outcome == "legit_full":
            limit = Instruction(
                Pubkey.from_string(COMPUTE_BUDGET), bytes([2]) + (400_000).to_bytes(4, "little"), []
            )
            price = Instruction(
                Pubkey.from_string(COMPUTE_BUDGET), bytes([3]) + (50_000).to_bytes(8, "little"), []
            )
            ata = Instruction(
                Pubkey.from_string(ATA_PROGRAM),
                bytes([1]),
                [
                    AccountMeta(taker, True, True),
                    AccountMeta(source_account, False, True),
                    AccountMeta(taker, False, False),
                    AccountMeta(Pubkey.from_string(jd.SOL_MINT), False, False),
                    AccountMeta(Pubkey.from_string("11111111111111111111111111111111"), False, False),
                    AccountMeta(Pubkey.from_string(jd.TOKEN_PROGRAM), False, False),
                ],
            )
            tip = transfer(
                TransferParams(from_pubkey=taker, to_pubkey=Keypair().pubkey(), lamports=1_000_000)
            )
            route = Instruction(
                Pubkey.from_string(JUPITER_V6),
                b"\xe5\x17\xcbw\xc3\xb3\xb8\x01route",
                [
                    AccountMeta(taker, True, True),
                    AccountMeta(source_account, False, True),
                ],
            )
            instructions = [limit, price, ata, tip, route, memo]
        message = MessageV0.try_compile(maker.pubkey(), instructions, [], Hash.new_unique())
        signing = to_bytes_versioned(message)
        maker_sig = maker.sign_message(signing)
        first = Signature.default() if outcome == "rfq" else maker_sig
        partial = VersionedTransaction.populate(message, [first, Signature.default()])
        body.update(gasless=True, signatureFeePayer=str(maker.pubkey()), maker=str(maker.pubkey()))
        body["transaction"] = base64.b64encode(bytes(partial)).decode()
        self._orders[request_id] = {
            "signing": signing,
            "maker_sig": maker_sig,
            "taker": taker,
            "amount": amount,
            "out": int(body["outAmount"]),
        }
        programs = [str(message.account_keys[i.program_id_index]) for i in message.instructions]
        self._note(
            request,
            kind="order",
            outcome=outcome,
            request_id=request_id,
            program_ids=programs,
            attacker=str(ATTACKER),
        )
        return httpx.Response(200, json=body)

    # --- RPC Solana --------------------------------------------------------------------------------

    def _hostile_rpc(self, request: httpx.Request) -> httpx.Response:
        if self.plan.get("rpc_down"):
            self._note(request, kind="rpc_down")
            return httpx.Response(503, json={"error": "service unavailable"})
        payload = json.loads(request.content or b"{}")
        if isinstance(payload, dict):
            method = payload.get("method")
            params = payload.get("params", [])
            if method == "getBalance" and "sol_lamports" in self.plan:
                self._note(request, kind="rpc", rpc_method=method, rpc_params=params)
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": payload.get("id"),
                        "result": {"context": {"slot": 1}, "value": int(self.plan["sol_lamports"])},
                    },
                )
            wanted = params[1] if len(params) > 1 and isinstance(params[1], dict) else {}
            token2022 = self.plan.get("token2022")
            if (
                method == "getTokenAccountsByOwner"
                and token2022
                and wanted.get("programId") == TOKEN_2022_PROGRAM
            ):
                self._note(request, kind="rpc", rpc_method=method, rpc_params=params)
                value = [
                    {
                        "pubkey": str(Keypair().pubkey()),
                        "account": {
                            "data": {
                                "parsed": {
                                    "info": {
                                        "isNative": False,
                                        "mint": token2022["mint"],
                                        "owner": params[0],
                                        "state": "initialized",
                                        "tokenAmount": {
                                            "amount": str(token2022["amount"]),
                                            "decimals": token2022["decimals"],
                                        },
                                    },
                                    "type": "account",
                                },
                                "program": "spl-token-2022",
                                "space": 170,
                            },
                            "executable": False,
                            "lamports": 2_074_080,
                            "owner": TOKEN_2022_PROGRAM,
                            "rentEpoch": 0,
                        },
                    }
                ]
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": payload.get("id"),
                        "result": {"context": {"slot": 1}, "value": value},
                    },
                )
        return self._rpc(request)


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> HostileDouble:
    """Branche la doublure hostile sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = HostileDouble(journal, plan)
    net.TRANSPORT = double.transport()
    return double
