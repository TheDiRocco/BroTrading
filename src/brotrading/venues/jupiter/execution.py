"""Exécution Jupiter Swap en live : `/order` (taker = wallet) → signature partielle → `/execute`.

Un ordre à la fois (verrou), dans l'ordre du PLANNING §8 :
1. MARKET seulement : achat en monnaie de cotation, vente en base (ExactIn) ;
2. `GET /swap/v2/order` avec taker = wallet et `slippageBps` = `risk.max_slippage_bps` (O-056) ;
3. contrôles avant de signer (O-052) : transaction présente, `inAmount` = montant demandé, mints
   attendus, message v0, wallet parmi les signataires requis ; sinon rejet, rien n'est signé ;
4. signature du wallet à son index, les autres signatures gardées (`VersionedTransaction.populate`) ;
5. `POST /swap/v2/execute` :
   - `Success` : fill aux montants réels (`totalInputAmount`, `totalOutputAmount`, O-053) ;
   - échec définitif (code connu, requête refusée) : rejet ;
   - ambigu (réseau, 5xx, statut ou code inconnu, « failed to land ») : une resoumission des mêmes
     octets (même signature : Solana ne l'exécute qu'une fois) ; encore ambigu : statut inconnu,
     kill switch, CRITICAL, et plus aucun ordre de cette plateforme (I4, O-050).
Aucun second `/order` n'est demandé pour un même ordre.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import ExecutionClient
from nautilus_trader.model import (
    AccountBalance,
    LiquiditySide,
    Money,
    Price,
    Quantity,
    TradeId,
    VenueOrderId,
)
from solders.message import MessageV0, to_bytes_versioned
from solders.transaction import VersionedTransaction

from brotrading.risk import KillSwitch
from brotrading.venues.jupiter.data import SharedHttp, _decimal_str
from brotrading.venues.jupiter.http import ExecuteReply, JupiterError, JupiterHttp
from brotrading.venues.jupiter.instruments import Pair, currency
from brotrading.venues.jupiter.rpc import RpcError, SolanaRpc

log = logging.getLogger("brotrading.jupiter")

# Codes de `/execute` (spec swap v2) : l'ordre n'a pas pu s'exécuter, et ne s'exécutera pas.
DEFINITIVE_CODES = {-2, -3, -1002, -1003, -1004, -1005, -2002, -2003, -2004}
MISSING_CACHED_ORDER = -1
BALANCE_REFRESH_SECS = 60.0
TRADE_ID_CHARS = 36


def _transaction_id(signed: str) -> str:
    """Identifiant Solana de la transaction signée (sa première signature), connu avant l'envoi."""
    if not signed:
        return ""
    try:
        return str(VersionedTransaction.from_bytes(base64.b64decode(signed)).signatures[0])
    except Exception:  # noqa: BLE001 - identifiant facultatif
        return ""


@dataclass
class Outcome:
    kind: str  # "success", "definitive", "ambiguous"
    reason: str
    body: dict[str, Any]


def classify(reply: ExecuteReply, first: bool) -> Outcome:
    """Classe l'issue d'un `/execute`. `first` : premier envoi (et non resoumission)."""
    body = reply.body
    code = body.get("code")
    try:
        code = int(code) if code is not None else None
    except (TypeError, ValueError):
        code = None
    error = str(body.get("error") or reply.error or "")
    if reply.status is None:
        return Outcome("ambiguous", reply.error or "réponse absente", body)
    if code == MISSING_CACHED_ORDER:
        # Au premier envoi, l'ordre a expiré avant d'être exécuté ; après un envoi, on ne sait plus.
        kind = "definitive" if first else "ambiguous"
        return Outcome(kind, f"ordre absent du cache de Jupiter (code -1) {error}".strip(), body)
    if reply.status >= 500 or reply.status == 429:
        return Outcome("ambiguous", f"HTTP {reply.status} {error}".strip(), body)
    if reply.status >= 400:
        return Outcome("definitive", f"HTTP {reply.status} (code {code}) {error}".strip(), body)
    status = body.get("status")
    if status == "Success" and code in (0, None):
        return Outcome("success", "", body)
    if status == "Failed" and code in DEFINITIVE_CODES:
        return Outcome("definitive", f"code {code} : {error}".strip(), body)
    return Outcome("ambiguous", f"statut {status!r}, code {code} : {error}".strip(), body)


class JupiterExecutionClient(ExecutionClient):
    def __init__(
        self,
        *,
        pairs: list[Pair],
        shared: SharedHttp,
        keypair: Any,
        rpc_url: str,
        slippage_bps: int,
        data_dir: Path,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._pairs = {pair.instrument_id: pair for pair in pairs}
        self._shared = shared
        self._http: JupiterHttp | None = None
        self._keypair = keypair
        self._wallet = str(keypair.pubkey())
        self._rpc_url = rpc_url
        self._rpc: SolanaRpc | None = None
        self._slippage_bps = slippage_bps
        self._kill = KillSwitch(data_dir)
        self._lock = asyncio.Lock()
        self._halted: str | None = None
        self._account_ready = False
        self._refresh_task: Any = None
        self._last_signature = ""

    def __repr__(self) -> str:  # jamais la clé : seulement l'adresse publique
        return f"JupiterExecutionClient(wallet={self._wallet})"

    # --- connexion et état du compte ---------------------------------------------------------------

    def _tokens(self) -> list[Any]:
        seen: dict[str, Any] = {}
        for pair in self._pairs.values():
            seen.setdefault(pair.base.symbol, pair.base)
            seen.setdefault(pair.quote.symbol, pair.quote)
        return list(seen.values())

    async def _refresh_balances(self) -> bool:
        if self._rpc is None:
            return False
        try:
            balances = await self._rpc.balances(self._wallet, self._tokens())
        except RpcError as exc:
            level = logging.WARNING if self._account_ready else logging.ERROR
            log.log(level, "soldes Jupiter illisibles : %s%s", exc,
                    "" if self._account_ready else " ; aucun ordre tant que l'état du compte n'est pas connu")
            return False
        tokens = {token.symbol: token for token in self._tokens()}
        entries = []
        for symbol, amount in balances.items():
            unit = currency(tokens[symbol])
            total = Money(float(amount), unit)
            entries.append(AccountBalance(total, Money(0, unit), total))
        self.generate_account_state(
            balances=entries, margins=[], reported=True, ts_event=self.clock.timestamp_ns()
        )
        if not self._account_ready:
            shown = ", ".join(f"{symbol} {amount.normalize():f}" for symbol, amount in balances.items())
            log.info("soldes du wallet %s : %s", self._wallet, shown)
        self._account_ready = True
        return True

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(BALANCE_REFRESH_SECS if self._account_ready else 5.0)
            async with self._lock:
                await self._refresh_balances()

    async def _connect(self) -> None:
        self._http = self._shared.acquire()
        self._rpc = SolanaRpc(self._rpc_url)
        await self._refresh_balances()
        self._refresh_task = self.create_task(self._refresh_loop(), name="jupiter-soldes")

    async def _disconnect(self) -> None:
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            self._refresh_task = None
        if self._rpc is not None:
            await self._rpc.aclose()
            self._rpc = None
        if self._http is not None:
            self._http = None
            await self._shared.release()

    # --- rapports de réconciliation : un swap est atomique, rien ne reste ouvert chez Jupiter --------

    async def _generate_order_status_report(self, command: Any) -> Any:
        return None

    async def _generate_order_status_reports(self, command: Any) -> list:
        return []

    async def _generate_fill_reports(self, command: Any) -> list:
        return []

    async def _generate_position_status_reports(self, command: Any) -> list:
        return []

    async def _cancel_order(self, command: Any) -> None:
        log.debug("Jupiter : rien à annuler (un swap est exécuté ou rejeté d'un bloc)")

    async def _cancel_all_orders(self, command: Any) -> None:
        log.debug("Jupiter : rien à annuler (un swap est exécuté ou rejeté d'un bloc)")

    async def _query_account(self, command: Any) -> None:
        async with self._lock:
            await self._refresh_balances()

    async def _query_order(self, command: Any) -> None:
        log.debug("Jupiter : statut d'ordre non interrogeable ; voir le journal de l'exécution")

    # --- exécution ---------------------------------------------------------------------------------

    def _reject(self, order: Any, reason: str) -> None:
        self.generate_order_rejected(order, reason, self.clock.timestamp_ns(), False)

    async def _submit_order(self, command: Any) -> None:
        order = command.order
        self.generate_order_submitted(order)
        async with self._lock:
            try:
                await self._execute_order(order)
            except Exception as exc:  # noqa: BLE001 - avant /execute, toute erreur = rejet net
                log.error("exécution Jupiter interrompue avant envoi : %s: %s", type(exc).__name__, exc)
                self._reject(order, f"erreur interne avant envoi : {type(exc).__name__}")

    async def _execute_order(self, order: Any) -> None:
        if self._halted is not None:
            self._reject(order, f"exécution Jupiter arrêtée : {self._halted}")
            return
        if self._kill.engaged:
            self._reject(order, "kill switch posé")
            return
        if not self._account_ready or self._http is None:
            self._reject(order, "état du compte inconnu (RPC Solana) : aucun ordre")
            return
        pair = self._pairs.get(str(order.instrument_id))
        if pair is None:
            self._reject(order, f"instrument non coté par cette configuration : {order.instrument_id}")
            return
        order_type = str(order.order_type).upper().rsplit(".", 1)[-1]
        if order_type != "MARKET":
            self._reject(order, "Jupiter Swap n'accepte que des ordres au marché")
            return
        selling = "SELL" in str(order.side).upper()
        quantity = Decimal(str(order.quantity))
        if selling:
            if order.is_quote_quantity:
                self._reject(order, "vente : quantité en base attendue")
                return
            source, target, amount = pair.base, pair.quote, pair.base.to_units(quantity)
        else:
            if not order.is_quote_quantity:
                self._reject(order, "achat : montant en monnaie de cotation attendu (buy_quote)")
                return
            source, target, amount = pair.quote, pair.base, pair.quote.to_units(quantity)
        if amount <= 0:
            self._reject(order, "montant nul après conversion en plus petites unités")
            return

        try:
            quote = await self._http.order(
                input_mint=source.mint, output_mint=target.mint, amount=amount,
                taker=self._wallet, slippage_bps=self._slippage_bps,
            )
        except JupiterError as exc:
            self._reject(order, f"/order refusé : {exc}")
            return
        signed, request_id, problem = self._check_and_sign(quote, source.mint, target.mint, amount)
        self._last_signature = _transaction_id(signed)
        if problem:
            self._reject(order, problem)
            return

        reply = await self._http.execute(signed, request_id)
        outcome = classify(reply, first=True)
        if outcome.kind == "ambiguous":
            log.warning("issue ambiguë de /execute (%s) : resoumission des mêmes octets", outcome.reason)
            reply = await self._http.execute(signed, request_id)
            outcome = classify(reply, first=False)
        if outcome.kind == "success":
            self._fill(order, pair, selling, outcome.body, quote, request_id)
        elif outcome.kind == "definitive":
            self._reject(order, f"swap refusé par Jupiter : {outcome.reason}")
        else:
            self._unknown(order, request_id, outcome)

    def _check_and_sign(
        self, quote: dict, input_mint: str, output_mint: str, amount: int
    ) -> tuple[str, str, str]:
        """(transaction signée en base64, requestId, problème). Un problème = rien n'est signé."""
        request_id = str(quote.get("requestId") or "")
        raw = quote.get("transaction")
        if not raw:
            code = quote.get("errorCode")
            message = quote.get("errorMessage") or quote.get("error") or "transaction absente"
            return "", request_id, f"Jupiter ne peut pas construire le swap (code {code}) : {message}"
        if not request_id:
            return "", request_id, "réponse de /order sans requestId"
        if str(quote.get("inAmount")) != str(amount):
            return "", request_id, f"montant d'entrée inattendu ({quote.get('inAmount')} au lieu de {amount})"
        mints = (quote.get("inputMint", input_mint), quote.get("outputMint", output_mint))
        if mints != (input_mint, output_mint):
            return "", request_id, "jetons de la transaction différents de ceux demandés"
        try:
            transaction = VersionedTransaction.from_bytes(base64.b64decode(raw))
        except Exception:  # noqa: BLE001 - octets illisibles : on ne signe pas
            return "", request_id, "transaction illisible"
        message = transaction.message
        if not isinstance(message, MessageV0):
            return "", request_id, "transaction d'une version non prise en charge (v0 attendue)"
        signers = list(message.account_keys)[: message.header.num_required_signatures]
        wallet = self._keypair.pubkey()
        if wallet not in signers:
            return "", request_id, "le wallet n'est pas signataire de cette transaction : refus de signer"
        index = signers.index(wallet)
        signatures = list(transaction.signatures)
        signatures[index] = self._keypair.sign_message(to_bytes_versioned(message))
        signed = VersionedTransaction.populate(message, signatures)
        return base64.b64encode(bytes(signed)).decode(), request_id, ""

    def _fill(self, order: Any, pair: Pair, selling: bool, body: dict, quote: dict, request_id: str) -> None:
        total_in = body.get("totalInputAmount") or body.get("inputAmountResult")
        total_out = body.get("totalOutputAmount") or body.get("outputAmountResult")
        if total_in is None or total_out is None:
            log.warning("montants réels absents de /execute : montants cotés utilisés (%s)", request_id)
            total_in = total_in or quote.get("inAmount")
            total_out = total_out or quote.get("outAmount")
        if selling:
            base_qty, quote_amount = pair.base.from_units(total_in), pair.quote.from_units(total_out)
        else:
            base_qty, quote_amount = pair.base.from_units(total_out), pair.quote.from_units(total_in)
        signature = str(body.get("signature") or request_id)
        if base_qty <= 0:
            outcome = Outcome("ambiguous", "succès annoncé mais quantité nulle", body)
            self._unknown(order, request_id, outcome)
            return
        price = quote_amount / base_qty
        ts = self.clock.timestamp_ns()
        venue_order_id = VenueOrderId(request_id[:TRADE_ID_CHARS])
        self.generate_order_accepted(order, venue_order_id, ts)
        last_qty = Quantity.from_str(_decimal_str(base_qty, pair.size_precision))
        if order.is_quote_quantity:
            # Un achat en monnaie de cotation devient, une fois exécuté, la quantité de base reçue :
            # sans cette mise à jour, l'ordre resterait « partiellement rempli » (2 USDC ≠ 0,0133 SOL).
            self.generate_order_updated(order, venue_order_id, last_qty, None, None, None, ts)
        unit = currency(pair.quote)
        self.generate_order_filled(
            order,
            venue_order_id,
            None,
            TradeId(signature[:TRADE_ID_CHARS]),
            last_qty,
            Price.from_str(_decimal_str(price, pair.price_precision)),
            unit,
            Money(0, unit),
            LiquiditySide.TAKER,
            ts,
        )
        log.info("swap Jupiter confirmé : signature %s", signature)

    def _unknown(self, order: Any, request_id: str, outcome: Outcome) -> None:
        signature = outcome.body.get("signature") or self._last_signature or "inconnue"
        self._halted = f"statut inconnu du swap {request_id}"
        # Jupiter a reçu la demande ; son issue reste inconnue : l'ordre reste ouvert (accepté, sans
        # fill), ce qui bloque aussi les stratégies qui attendent qu'aucun ordre ne soit ouvert.
        self.generate_order_accepted(order, VenueOrderId(request_id[:TRADE_ID_CHARS] or "inconnu"),
                                     self.clock.timestamp_ns())
        reason = f"statut inconnu d'un swap Jupiter ({request_id}, signature {signature})"
        try:
            self._kill.engage(reason)
        except OSError as exc:
            log.critical("kill switch impossible à poser (%s) : exécution Jupiter arrêtée en mémoire", exc)
        log.critical(
            "statut inconnu après resoumission (%s) : kill switch posé, aucun nouvel ordre Jupiter. "
            "Vérifiez le wallet %s dans Phantom ou sur un explorateur (signature %s), "
            "puis `brotrading unkill`.",
            outcome.reason, self._wallet, signature,
        )
