"""Doublure Jupiter Prediction pour le renfort D-027 : sous-classe de la doublure hostile (D-024).

Ni la doublure gelée (`jupiter_predict_double.py`) ni la doublure hostile ne changent. Ajouts au plan :

- `orders` (POST /orders, DELETE /positions), transactions piégées ou à la limite des bornes, le
  wallet restant seul signataire et payeur des frais (sauf "create") :
  - "lamports:<n>" : virement System de <n> lamports du wallet vers un tiers ;
  - "create:<n>" : `CreateAccount` financé par le wallet (<n> lamports) ; le nouveau compte signe aussi ;
  - "cu:<limite>:<prix>" : Compute Budget `SetComputeUnitLimit` et `SetComputeUnitPrice` (µlamports/CU) ;
  - "token:<cas>:<unités>" : virement Token signé par le wallet. Cas : "escrow" (Transfer depuis l'ATA
    USDC du wallet vers `orderAtaPubkey`), "escrow_checked" (même chose en TransferChecked),
    "other_source" (depuis un compte quelconque), "other_mint" (TransferChecked depuis l'ATA Bonk du
    wallet, mint Bonk), "third_party" (depuis l'ATA USDC du wallet vers le compte d'un tiers) ;
  - "cost:<micro-USD>" : `orderCostUsd` remplacé ;
  - "no_contracts" : `contractsMicro` absent de l'ordre ;
  - "program" : une instruction d'un programme non standard (`PREDICTION_PROGRAM`) reçoit le wallet ;
- `executes` (POST /execute) :
  - "failed_landed" : réponse `Failed`, mais la transaction atterrit, réussie ; le keeper remplit ;
  - "failed_lost" : réponse `Failed` ; la transaction n'atterrit jamais ;
  - "failed_onchain_err" : réponse `Failed` ; la transaction atterrit en échec (rien d'exécuté) ;
  - "400_landed", "400_lost" : HTTP 400, transaction atterrie (réussie) ou jamais atterrie ;
- `chain` : "ok" (défaut), "error" (erreur JSON-RPC sur `getSignatureStatuses`), "neterr",
  "late" (une signature atterrie n'apparaît qu'à la troisième lecture de `getSignatureStatuses`) ;
- `keeper` : "partial" (statut `partiallyfilled`, la moitié des contrats dans `/history`, puis
  `failed`) ou "partial_nohist" (même suite, sans remplissage dans `/history`) ;
- `history` : "empty" : `/history` ne rend aucun `order_filled` ;
- `kill_home` : dossier de données ; le kill switch y est posé pendant `POST /orders` ;
- `trace_file` : la trace `inflight` lue au moment de chaque `/execute` est notée au journal.

RPC Solana ajouté : `getSignatureStatuses` (statut des signatures atterries) et `getBlockHeight`
(hauteur qui part de `lastValidBlockHeight - 3` et monte de 2 à chaque lecture).

Aucune clé réelle, aucun appel réseau.
"""

from __future__ import annotations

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

import jupiter_predict_double as jpd  # noqa: E402
from jupiter_predict_hostile import HostilePredictDouble, _head  # noqa: E402

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
LAST_VALID = 1_000
THIRD_PARTY = Keypair().pubkey()
PREDICTION_PROGRAM = Keypair().pubkey()  # programme non documenté (stand-in), fixe pour un processus
NEW_EXECUTES = ("failed_landed", "failed_lost", "failed_onchain_err", "400_landed", "400_lost")
ONCHAIN_ERROR = {"InstructionError": [0, {"Custom": 6001}]}


def ata(owner: Pubkey, mint: str) -> Pubkey:
    return get_associated_token_address(owner, Pubkey.from_string(mint))


def token_transfer(source: Pubkey, destination: Pubkey, owner: Pubkey, units: int) -> Instruction:
    return Instruction(
        Pubkey.from_string(jpd.TOKEN_PROGRAM),
        bytes([3]) + units.to_bytes(8, "little"),
        [
            AccountMeta(source, False, True),
            AccountMeta(destination, False, True),
            AccountMeta(owner, True, False),
        ],
    )


def token_transfer_checked(
    source: Pubkey, mint: str, destination: Pubkey, owner: Pubkey, units: int, decimals: int
) -> Instruction:
    return Instruction(
        Pubkey.from_string(jpd.TOKEN_PROGRAM),
        bytes([12]) + units.to_bytes(8, "little") + bytes([decimals]),
        [
            AccountMeta(source, False, True),
            AccountMeta(Pubkey.from_string(mint), False, False),
            AccountMeta(destination, False, True),
            AccountMeta(owner, True, False),
        ],
    )


def compute_budget(limit: int, price: int) -> list[Instruction]:
    program = Pubkey.from_string(COMPUTE_BUDGET)
    return [
        Instruction(program, bytes([2]) + limit.to_bytes(4, "little"), []),
        Instruction(program, bytes([3]) + price.to_bytes(8, "little"), []),
    ]


class PredictDoubleD027(HostilePredictDouble):
    def __init__(self, journal: str | Path, plan: dict[str, Any] | None = None) -> None:
        super().__init__(journal, plan)
        self._chain: dict[str, Any] = {}  # signature atterrie -> erreur on-chain (None : réussie)
        self._height = LAST_VALID - 3
        self._status_reads = 0

    # --- journal : la trace `inflight` vue au moment de /execute --------------------------------------

    def _note(self, request: httpx.Request, **extra: Any) -> None:
        trace_file = self.plan.get("trace_file")
        if trace_file and extra.get("kind") in ("execute", "execute_start"):
            path = Path(trace_file)
            try:
                extra["trace"] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            except (OSError, ValueError):
                extra["trace"] = "illisible"
        super()._note(request, **extra)

    # --- POST /orders : transactions sur mesure -------------------------------------------------------

    def _create_order(self, request: httpx.Request) -> httpx.Response:
        home = self.plan.get("kill_home")
        if home:
            from brotrading.risk import KillSwitch

            KillSwitch(Path(home)).engage("doublure : kill pendant POST /orders")
        return super()._create_order(request)

    def _build(
        self, owner: str, market_id: str, is_yes: bool, is_buy: bool, *, outcome: str, **kwargs: Any
    ) -> dict[str, Any]:
        kind, _, arg = outcome.partition(":")
        if kind not in ("lamports", "create", "cu", "token", "cost", "no_contracts", "program"):
            return super()._build(owner, market_id, is_yes, is_buy, outcome=outcome, **kwargs)
        built = super()._build(owner, market_id, is_yes, is_buy, outcome="ok", **kwargs)
        details = built["order"]
        if kind == "cost":
            details["orderCostUsd"] = arg
            return built
        if kind == "no_contracts":
            details.pop("contractsMicro", None)
            return built
        record = self._orders[details["orderPubkey"]]
        wallet = Pubkey.from_string(record["signer"])
        memo = Instruction(
            Pubkey.from_string(jpd.MEMO_PROGRAM),
            f"prediction:{details['orderPubkey']}".encode(),
            [AccountMeta(wallet, True, True)],
        )
        extra: list[Instruction] = []
        cosigner: Keypair | None = None
        if kind == "lamports":
            extra.append(
                transfer(TransferParams(from_pubkey=wallet, to_pubkey=THIRD_PARTY, lamports=int(arg)))
            )
        elif kind == "create":
            cosigner = Keypair()
            extra.append(
                create_account(
                    CreateAccountParams(
                        from_pubkey=wallet,
                        to_pubkey=cosigner.pubkey(),
                        lamports=int(arg),
                        space=0,
                        owner=Pubkey.from_string(SYSTEM_PROGRAM),
                    )
                )
            )
        elif kind == "cu":
            limit, price = (int(part) for part in arg.split(":"))
            extra.extend(compute_budget(limit, price))
        elif kind == "program":
            extra.append(Instruction(PREDICTION_PROGRAM, b"\x01order", [AccountMeta(wallet, True, True)]))
        else:
            case, _, units_text = arg.partition(":")
            extra.append(
                self._token_ix(case, wallet, Pubkey.from_string(details["orderAtaPubkey"]), int(units_text))
            )
        message = MessageV0.try_compile(wallet, [*extra, memo], [], Hash.new_unique())
        signing = to_bytes_versioned(message)
        record["signing"] = signing
        record["extra_kind"] = kind
        signatures = [Signature.default()] * message.header.num_required_signatures
        if cosigner is not None:
            keys = list(message.account_keys)
            signatures[keys.index(cosigner.pubkey())] = cosigner.sign_message(signing)
        unsigned = VersionedTransaction.populate(message, signatures)
        built["transaction"] = base64.b64encode(bytes(unsigned)).decode()
        built["txMeta"] = {"blockhash": str(message.recent_blockhash), "lastValidBlockHeight": LAST_VALID}
        return built

    @staticmethod
    def _token_ix(case: str, wallet: Pubkey, escrow: Pubkey, units: int) -> Instruction:
        usdc_ata = ata(wallet, jpd.USDC_MINT)
        if case == "escrow":
            return token_transfer(usdc_ata, escrow, wallet, units)
        if case == "escrow_checked":
            return token_transfer_checked(usdc_ata, jpd.USDC_MINT, escrow, wallet, units, 6)
        if case == "other_source":
            return token_transfer(Keypair().pubkey(), escrow, wallet, units)
        if case == "other_mint":
            return token_transfer_checked(ata(wallet, BONK_MINT), BONK_MINT, escrow, wallet, units, 5)
        if case == "third_party":
            return token_transfer(usdc_ata, ata(THIRD_PARTY, jpd.USDC_MINT), wallet, units)
        raise ValueError(f"cas de virement inconnu : {case}")

    # --- POST /execute : réponse Failed ou 4xx, transaction atterrie ou non ---------------------------

    def _execute(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            head = _head(self.plan, "executes")
        if head not in NEW_EXECUTES:
            return super()._execute(request)
        self._next("executes", "success")
        body = json.loads(request.content or b"{}")
        context = body.get("context") or {}
        record = self._orders.get(str(context.get("orderPubkey", "")))
        signature = ""
        checks = {"msg_ok": False, "sig_ok": False, "ctx_ok": False}
        try:
            signed = VersionedTransaction.from_bytes(base64.b64decode(body.get("signedTransaction", "")))
        except Exception:  # noqa: BLE001 - octets illisibles : les contrôles restent faux
            signed = None
        if signed is not None and record is not None:
            signature = str(signed.signatures[0])
            index = list(signed.message.account_keys).index(Pubkey.from_string(record["signer"]))
            checks["msg_ok"] = to_bytes_versioned(signed.message) == record["signing"]
            checks["sig_ok"] = signed.signatures[index].verify(
                Pubkey.from_string(record["signer"]), record["signing"]
            )
            checks["ctx_ok"] = context == record["context"]
        self._note(
            request,
            kind="execute",
            outcome=head,
            order_pubkey=record["order_pubkey"] if record else None,
            body=body,
            signature=signature,
            **checks,
        )
        if record is not None and all(checks.values()):
            if head in ("failed_landed", "400_landed"):
                record["landed"] = True
                self._history.append(self._event(record, "order_created", signature))
                self._chain[signature] = None
            elif head == "failed_onchain_err":
                self._chain[signature] = ONCHAIN_ERROR
        if head.startswith("400"):
            return jpd._error(400, "invalid_request_error", "Execution failed")
        return httpx.Response(
            200,
            json={
                "status": "Failed",
                "signature": signature or None,
                "error": "Transaction not confirmed",
                "requestId": body.get("requestId"),
            },
        )

    # --- keeper : remplissage partiel ----------------------------------------------------------------

    def _settle(self, record: dict[str, Any]) -> str:
        mode = self.plan.get("keeper")
        if mode not in ("partial", "partial_nohist"):
            return super()._settle(record)
        if record.get("final"):
            return record["final"]
        if not record.get("partial_done"):
            record["partial_done"] = True
            if mode == "partial" and record["is_buy"]:
                fee = record["deposit"] * jpd.FEE_RATE_BPS // 10_000 // 2
                filled = (record["deposit"] - 2 * fee) * 1_000_000 // jpd.REAL_BUY_PRICE // 2
                amounts = {
                    "filledContracts": str(filled // 1_000_000),
                    "filledContractsMicro": str(filled),
                    "avgFillPriceUsd": str(jpd.REAL_BUY_PRICE),
                    "maxFillPriceUsd": str(jpd.REAL_BUY_PRICE),
                    "totalCostUsd": str(filled * jpd.REAL_BUY_PRICE // 1_000_000),
                    "feeUsd": str(fee),
                }
                pos = self._position(record["owner"], record["market_id"], record["is_yes"])
                with self._lock:
                    pos["contracts"] += filled
                    pos["cost"] += filled * jpd.REAL_BUY_PRICE // 1_000_000
                record["filled"] = filled
                self._history.append(self._event(record, "order_filled", "sig-keeper", **amounts))
            return "partiallyfilled"
        record["final"] = "failed"
        self._history.append(self._event(record, "order_failed", "sig-keeper"))
        return "failed"

    def _history_route(self, request: httpx.Request) -> httpx.Response:
        if self.plan.get("history") != "empty":
            return super()._history_route(request)
        self._note(request, kind="history")
        return httpx.Response(
            200, json={"data": [], "pagination": {"start": 0, "end": 0, "total": 0, "hasNext": False}}
        )

    # --- RPC Solana : statut des signatures et hauteur de bloc ----------------------------------------

    def _rpc(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content or b"{}")
        method = payload.get("method") if isinstance(payload, dict) else None
        if method not in ("getSignatureStatuses", "getBlockHeight"):
            return super()._rpc(request)
        params = payload.get("params", [])
        self._note(request, kind="rpc", rpc_method=method, rpc_params=params)
        answer: dict[str, Any] = {"jsonrpc": "2.0", "id": payload.get("id")}
        if method == "getBlockHeight":
            with self._lock:
                answer["result"] = self._height
                self._height += 2
            return httpx.Response(200, json=answer)
        chain = self.plan.get("chain", "ok")
        if chain == "neterr":
            raise httpx.ConnectError("RPC coupé (doublure)", request=request)
        if chain == "error":
            answer["error"] = {"code": -32005, "message": "Node is behind"}
            return httpx.Response(200, json=answer)
        signatures = params[0] if params and isinstance(params[0], list) else []
        with self._lock:
            self._status_reads += 1
            hidden = chain == "late" and self._status_reads < 3
        value = []
        for signature in signatures:
            if signature in self._chain and not hidden:
                err = self._chain[signature]
                value.append(
                    {
                        "slot": 4242,
                        "confirmations": None,
                        "err": err,
                        "status": {"Ok": None} if err is None else {"Err": err},
                        "confirmationStatus": "confirmed",
                    }
                )
            else:
                value.append(None)
        answer["result"] = {"context": {"slot": 4243}, "value": value}
        return httpx.Response(200, json=answer)


def install(journal: str | Path, plan: dict[str, Any] | None = None) -> PredictDoubleD027:
    """Branche la doublure D-027 sur tous les clients HTTP de BroTrading (`brotrading.net.TRANSPORT`)."""
    import brotrading.net as net

    double = PredictDoubleD027(journal, plan)
    net.TRANSPORT = double.transport()
    return double
