"""Doublure HTTP de Jupiter (Swap V2, Tokens V2) et d'un RPC Solana, pour les oracles IT-07 et IT-08.

Formes tirées de la spec officielle `jup-ag/docs` (copie lue le 2026-12-02) :
- `openapi-spec/swap/v2/swap.yaml` : `GET /swap/v2/order` (réponse `inAmount`, `outAmount`,
  `requestId`, `transaction`, `router`, `errorCode`, `errorMessage`…), `POST /swap/v2/execute`
  (corps `signedTransaction`, `requestId` ; réponse `status`, `signature`, `code`,
  `totalInputAmount`, `totalOutputAmount`…) et ses codes d'erreur ;
- `openapi-spec/tokens/v2/tokens.yaml` : `GET /tokens/v2/search` (`id`, `symbol`, `decimals`…) ;
- RPC Solana JSON-RPC 2.0 : `getBalance`, `getTokenAccountsByOwner` (encodage `jsonParsed`).

Aucune clé réelle : le teneur de marché JupiterZ (premier signataire, payeur des frais) est une clé
jetable créée ici ; le taker (le wallet du bot) signe à l'index 1. Chaque requête est notée en JSON
(une ligne) dans le journal, pour que l'oracle relise ce que le bot a envoyé.

Plan (dict) ; chaque liste est consommée dans l'ordre, puis vaut le défaut :
- `quotes` (GET /order sans taker) : "ok" (défaut), "429", "429:<secondes>", "neterr" ;
- `orders` (GET /order avec taker) : "ok" (défaut), "unbuildable", "wrong_amount", "foreign" ;
- `executes` (POST /execute) : "success" (défaut), "timeout", "500", "failed:<code>", "400:<code>" ;
- `real_delta_bps` : écart entre le montant coté et le montant réellement reçu (défaut 30).

Prix : 150 USDC pour 1 SOL à l'achat, 149,70 à la vente.
"""

from __future__ import annotations

import base64
import json
import threading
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
from solders.transaction import VersionedTransaction

SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
SOL_LAMPORTS = 2_500_000_000  # 2,5 SOL dans le wallet
USDC_UNITS = 42_500_000  # 42,5 USDC dans le wallet

CATALOGUE = [
    {"id": SOL_MINT, "name": "Wrapped SOL", "symbol": "SOL", "decimals": 9, "isVerified": True,
     "tokenProgram": TOKEN_PROGRAM, "tags": ["verified"], "usdPrice": 150.0},
    {"id": USDC_MINT, "name": "USD Coin", "symbol": "USDC", "decimals": 6, "isVerified": True,
     "tokenProgram": TOKEN_PROGRAM, "tags": ["verified"], "usdPrice": 1.0},
    {"id": BONK_MINT, "name": "Bonk", "symbol": "Bonk", "decimals": 5, "isVerified": True,
     "tokenProgram": TOKEN_PROGRAM, "tags": ["verified", "community"], "usdPrice": 0.00002},
]


def quote_out(input_mint: str, amount: int) -> int:
    """Montant de sortie coté, en plus petites unités."""
    if input_mint == USDC_MINT:  # USDC (6 décimales) → SOL (9 décimales) à 150
        return amount * 20 // 3
    if input_mint == SOL_MINT:  # SOL → USDC à 149,70
        return amount * 1497 // 10_000
    return amount


def read_journal(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class JupiterDouble:
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        self.journal = Path(journal)
        self.plan = {k: (list(v) if isinstance(v, list) else v) for k, v in (plan or {}).items()}
        self._lock = threading.Lock()
        self._orders: dict[str, dict[str, Any]] = {}
        self._seq = 0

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
            "api_key": request.headers.get("x-api-key"),
            **extra,
        }
        with self._lock:
            with self.journal.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/swap/v2/order"):
            return self._order(request)
        if path.endswith("/swap/v2/execute"):
            return self._execute(request)
        if path.endswith("/tokens/v2/search"):
            return self._search(request)
        if request.method == "POST" and "jup.ag" not in request.url.host:
            return self._rpc(request)
        self._note(request, kind="inconnu")
        return httpx.Response(404, json={"error": "Not found"})

    # --- GET /swap/v2/order ------------------------------------------------------------------------

    @staticmethod
    def _quote_body(params: dict[str, str]) -> dict[str, Any]:
        amount = int(params["amount"])
        out = quote_out(params["inputMint"], amount)
        slippage = int(params.get("slippageBps", 50))
        return {
            "mode": "ultra",
            "inputMint": params["inputMint"],
            "outputMint": params["outputMint"],
            "inAmount": str(amount),
            "outAmount": str(out),
            "otherAmountThreshold": str(out - out * slippage // 10_000),
            "swapMode": "ExactIn",
            "slippageBps": slippage,
            "priceImpact": -0.01,
            "routePlan": [],
            "feeBps": 5,
            "router": "jupiterz",
            "transaction": None,
            "taker": params.get("taker"),
            "totalTime": 12,
        }

    def _order(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        taker = params.get("taker")
        if not taker:
            outcome = self._next("quotes", "ok")
            self._note(request, kind="quote", outcome=outcome)
            if outcome == "neterr":
                raise httpx.ConnectError("réseau coupé (doublure)", request=request)
            if outcome.startswith("429"):
                headers = {"Retry-After": outcome.split(":", 1)[1]} if ":" in outcome else {}
                return httpx.Response(429, json={"error": "Too many requests"}, headers=headers)
            body = self._quote_body(params)
            body["requestId"] = "quote-sans-taker"
            return httpx.Response(200, json=body)

        outcome = self._next("orders", "ok")
        with self._lock:
            self._seq += 1
            request_id = f"req-{self._seq}"
        body = self._quote_body(params)
        body["requestId"] = request_id
        amount = int(params["amount"])
        taker_key = Pubkey.from_string(taker)
        maker = Keypair()
        signers = [maker.pubkey()] if outcome == "foreign" else [maker.pubkey(), taker_key]
        metas = [AccountMeta(s, True, True) for s in signers]
        instruction = Instruction(Pubkey.from_string(MEMO_PROGRAM), b"brotrading-doublure", metas)
        message = MessageV0.try_compile(maker.pubkey(), [instruction], [], Hash.new_unique())
        signing = to_bytes_versioned(message)
        maker_sig = maker.sign_message(signing)
        blanks = [Signature.default()] * (len(signers) - 1)
        partial = VersionedTransaction.populate(message, [maker_sig, *blanks])
        body.update(gasless=True, signatureFeePayer=str(maker.pubkey()), maker=str(maker.pubkey()))
        if outcome == "unbuildable":
            reason = "Insufficient funds"
            body.update(transaction="", errorCode=1, errorMessage=reason, error=reason)
        else:
            body["transaction"] = base64.b64encode(bytes(partial)).decode()
        if outcome == "wrong_amount":
            body["inAmount"] = str(amount + 1)
        self._orders[request_id] = {
            "signing": signing,
            "maker_sig": maker_sig,
            "taker": taker_key,
            "amount": amount,
            "out": int(body["outAmount"]),
        }
        self._note(request, kind="order", outcome=outcome, request_id=request_id)
        return httpx.Response(200, json=body)

    # --- POST /swap/v2/execute ---------------------------------------------------------------------

    def _execute(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        outcome = self._next("executes", "success")
        request_id = body.get("requestId")
        order = self._orders.get(request_id)
        checks: dict[str, bool] = {"msg_ok": False, "maker_ok": False, "sig_ok": False}
        signature = str(Signature.default())
        try:
            signed = VersionedTransaction.from_bytes(base64.b64decode(body.get("signedTransaction", "")))
        except Exception:  # noqa: BLE001 - octets illisibles : les contrôles restent faux
            signed = None
        if signed is not None:
            signature = str(signed.signatures[0])
            if order is not None and len(signed.signatures) == 2:
                checks["msg_ok"] = to_bytes_versioned(signed.message) == order["signing"]
                checks["maker_ok"] = signed.signatures[0] == order["maker_sig"]
                checks["sig_ok"] = signed.signatures[1].verify(order["taker"], order["signing"])
        self._note(request, kind="execute", outcome=outcome, request_id=request_id, body=body, **checks)
        if outcome == "timeout":
            raise httpx.ReadTimeout("délai dépassé (doublure)", request=request)
        if outcome == "500":
            return httpx.Response(500, json={"signature": signature, "error": "Internal server error"})
        if outcome.startswith("400:"):
            code = int(outcome.split(":", 1)[1])
            return httpx.Response(400, json={"error": "Invalid signed transaction", "code": code})
        if outcome.startswith("failed:"):
            code = int(outcome.split(":", 1)[1])
            return httpx.Response(
                200, json={"status": "Failed", "signature": signature, "error": "Swap failed", "code": code}
            )
        if order is None or not all(checks.values()):
            return httpx.Response(
                200, json={"status": "Failed", "signature": signature, "error": "Invalid signed transaction",
                           "code": -2},
            )
        delta = int(self.plan.get("real_delta_bps", 30))
        real_out = order["out"] - order["out"] * delta // 10_000
        return httpx.Response(200, json={
            "status": "Success",
            "signature": signature,
            "slot": "321",
            "code": 0,
            "totalInputAmount": str(order["amount"]),
            "totalOutputAmount": str(real_out),
            "inputAmountResult": str(order["amount"]),
            "outputAmountResult": str(real_out),
            "swapEvents": [],
        })

    # --- GET /tokens/v2/search ---------------------------------------------------------------------

    def _search(self, request: httpx.Request) -> httpx.Response:
        query = request.url.params.get("query", "").lower()
        self._note(request, kind="search")
        found = [t for t in CATALOGUE if query in (t["symbol"].lower(), t["name"].lower(), t["id"].lower())
                 or query in t["name"].lower()]
        return httpx.Response(200, json=found)

    # --- RPC Solana --------------------------------------------------------------------------------

    def _rpc(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content or b"{}")
        calls = payload if isinstance(payload, list) else [payload]
        answers = []
        for call in calls:
            method = call.get("method")
            params = call.get("params", [])
            self._note(request, kind="rpc", rpc_method=method, rpc_params=params)
            if method == "getBalance":
                result: Any = {"context": {"slot": 1}, "value": SOL_LAMPORTS}
            elif method == "getTokenAccountsByOwner":
                owner = params[0] if params else ""
                wanted = params[1] if len(params) > 1 and isinstance(params[1], dict) else {}
                match = wanted.get("programId") == TOKEN_PROGRAM or wanted.get("mint") == USDC_MINT
                value = [] if not match else [{
                    "pubkey": str(Keypair().pubkey()),
                    "account": {
                        "data": {
                            "parsed": {
                                "info": {
                                    "isNative": False,
                                    "mint": USDC_MINT,
                                    "owner": owner,
                                    "state": "initialized",
                                    "tokenAmount": {
                                        "amount": str(USDC_UNITS),
                                        "decimals": 6,
                                        "uiAmount": USDC_UNITS / 1e6,
                                        "uiAmountString": str(USDC_UNITS / 1e6),
                                    },
                                },
                                "type": "account",
                            },
                            "program": "spl-token",
                            "space": 165,
                        },
                        "executable": False,
                        "lamports": 2_039_280,
                        "owner": TOKEN_PROGRAM,
                        "rentEpoch": 0,
                    },
                }]
                result = {"context": {"slot": 1}, "value": value}
            else:
                answers.append({"jsonrpc": "2.0", "id": call.get("id"),
                                "error": {"code": -32601, "message": "Method not found"}})
                continue
            answers.append({"jsonrpc": "2.0", "id": call.get("id"), "result": result})
        return httpx.Response(200, json=answers if isinstance(payload, list) else answers[0])


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> JupiterDouble:
    """Branche la doublure sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = JupiterDouble(journal, plan)
    net.TRANSPORT = double.transport()
    return double
