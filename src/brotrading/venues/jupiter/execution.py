"""Exécution Jupiter Swap en live : `/order` (taker = wallet) → inspection → signature → `/execute`.

Un ordre à la fois, visible (D-024, O-091) : l'ordre est accepté dès sa prise en charge (il compte
comme ouvert pour les stratégies) ; un second ordre arrivé pendant le premier est rejeté net, jamais
mis en file. Dans l'ordre du PLANNING §8 :
1. MARKET seulement : achat en monnaie de cotation, vente en base (ExactIn) ;
2. sous kill switch, les achats sont refusés et les ventes passent : sur un compte au comptant, une
   vente ne peut que réduire une position tenue (liquidation, O-097) ;
3. `GET /swap/v2/order` avec taker = wallet et `slippageBps` = `risk.max_slippage_bps` (O-056) ;
4. contrôles avant de signer (O-052, O-094) : transaction présente, `inAmount` = montant demandé,
   mints présents et attendus, message v0, wallet parmi les signataires, et inspection des
   instructions (`brotrading.venues.solana_tx`, D-027 : frais de priorité payés par le wallet comptés
   et comparés à `prioritizationFeeLamports`, aucun virement de jeton direct du wallet) ; sinon rejet,
   rien n'est signé ; les programmes de chaque transaction sont journalisés (INFO) ;
5. kill switch relu juste avant l'envoi d'un achat (il a pu être posé pendant `/order`) ;
6. trace durable `<données>/inflight/jupiter.json` (O-096), puis `POST /swap/v2/execute` :
   - `Success` : fill aux montants réels (`totalInputAmount`, `totalOutputAmount`, O-053) ;
   - échec certain au premier envoi (code d'avant diffusion, échec on-chain d'un programme avec
     signature, requête refusée, 429 persistant) : rejet, rien n'a été échangé (O-095) ;
   - ambigu (réseau, 5xx, statut ou code inconnu) : une resoumission des mêmes octets ; après un
     premier envoi ambigu, seul un succès conclut (O-092) : sinon statut inconnu, kill switch,
     CRITICAL, et plus aucun ordre de cette plateforme (I4, O-050).
Après le premier envoi, toute exception passe par le statut inconnu, jamais par un rejet (O-093).
Aucun second `/order` n'est demandé pour un même ordre.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
from collections.abc import Callable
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
from solders.signature import Signature
from solders.transaction import VersionedTransaction

from brotrading.logs import mask
from brotrading.redact import mask_secrets
from brotrading.risk import BUSY_MARK, KillSwitch
from brotrading.stopping import STOPPING
from brotrading.venues import solana_tx
from brotrading.venues.inflight import InflightTrace
from brotrading.venues.jupiter.data import SharedHttp, _decimal_str
from brotrading.venues.jupiter.http import ExecuteReply, JupiterError, JupiterHttp
from brotrading.venues.jupiter.instruments import Pair, currency
from brotrading.venues.jupiter.rpc import SOL_MINT, RpcError, SolanaRpc

log = logging.getLogger("brotrading.jupiter")

# Codes de `/execute` (spec swap v2) : au premier envoi, l'ordre n'a pas été diffusé, ou a été refusé
# avant de pouvoir s'exécuter. -4, -5 et -1007 : requête ou wallet refusés avant diffusion (O-095).
DEFINITIVE_CODES = {-2, -3, -4, -5, -1002, -1003, -1004, -1005, -1007, -2002, -2003, -2004}
MISSING_CACHED_ORDER = -1
BALANCE_REFRESH_SECS = 60.0
TRADE_ID_CHARS = 36
VENUE_KEY = "jupiter"
DEFAULT_SIGNATURE = Signature.default()


def _announced_fee(quote: dict) -> int | None:
    """`prioritizationFeeLamports` de `/order` en lamports, ou None s'il est absent ou illisible."""
    value = quote.get("prioritizationFeeLamports")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _transaction_id(signed: str) -> str:
    """Identifiant Solana de la transaction (sa première signature), s'il est déjà connu.

    Sur une route RFQ, le teneur de marché signe l'index 0 après `/execute` : l'identifiant n'est
    pas encore connu, et la signature par défaut (`1111…`) n'en est pas un (O-099).
    """
    if not signed:
        return ""
    try:
        first = VersionedTransaction.from_bytes(base64.b64decode(signed)).signatures[0]
    except Exception:  # noqa: BLE001 - identifiant facultatif
        return ""
    return "" if first == DEFAULT_SIGNATURE else str(first)


@dataclass
class Outcome:
    kind: str  # "success", "definitive", "ambiguous"
    reason: str
    body: dict[str, Any]


def _code(body: dict[str, Any]) -> int | None:
    try:
        return int(body["code"]) if body.get("code") is not None else None
    except (TypeError, ValueError):
        return None


def classify(reply: ExecuteReply, first: bool) -> Outcome:
    """Classe l'issue d'un `/execute`. `first` : premier envoi (et non resoumission)."""
    body = reply.body
    code = _code(body)
    error = str(body.get("error") or reply.error or "")
    status = body.get("status")
    if reply.status is None:
        return Outcome("ambiguous", reply.error or "réponse absente", body)
    if reply.status == 200 and status == "Success" and code in (0, None):
        return Outcome("success", "", body)
    if not first:
        # Après un premier envoi ambigu, le swap a pu atterrir : seul un succès conclut (O-092).
        detail = f"HTTP {reply.status}, statut {status!r}, code {code} {error}".strip()
        return Outcome("ambiguous", f"resoumission sans succès ({detail})", body)
    if code == MISSING_CACHED_ORDER:
        return Outcome("definitive", f"ordre expiré avant l'envoi (code -1) {error}".strip(), body)
    if reply.status == 429:
        return Outcome("definitive", "trop de requêtes (HTTP 429) : rien n'a été envoyé", body)
    if reply.status >= 500:
        return Outcome("ambiguous", f"HTTP {reply.status} {error}".strip(), body)
    if reply.status >= 400:
        return Outcome("definitive", f"HTTP {reply.status} (code {code}) {error}".strip(), body)
    if status == "Failed" and code in DEFINITIVE_CODES:
        return Outcome("definitive", f"code {code} : {error}".strip(), body)
    if status == "Failed" and code is not None and code > 0 and body.get("signature"):
        # Transaction atterrie et échouée dans un programme (6001 : glissement dépassé) : rien d'échangé.
        return Outcome("definitive", f"échec on-chain (code {code}) : {error}".strip(), body)
    return Outcome("ambiguous", f"statut {status!r}, code {code} : {error}".strip(), body)


class Refused(Exception):
    """L'ordre ne part pas : rien n'a été signé, ou rien n'a été échangé."""


def check_and_sign(
    quote: dict,
    keypair: Any,
    programs: frozenset[str],
    input_mint: str,
    output_mint: str,
    amount: int,
    on_programs: Callable[[str, list[str]], None] | None = None,
) -> tuple[str, str]:
    """Contrôles d'une réponse de `/order`, inspection de la transaction, puis signature locale (rien n'est
    envoyé). Rend (transaction signée en base64, requestId) ; `Refused` = rien n'est signé.

    Partagée par l'exécution live et par `doctor --deep` (signature à blanc, D-033).
    """
    request_id = str(quote.get("requestId") or "")
    raw = quote.get("transaction")
    if not raw:
        code = quote.get("errorCode")
        message = quote.get("errorMessage") or quote.get("error") or "transaction absente"
        raise Refused(f"Jupiter ne peut pas construire le swap (code {code}) : {message}")
    if not request_id:
        raise Refused("réponse de /order sans requestId")
    if str(quote.get("inAmount")) != str(amount):
        raise Refused(f"montant d'entrée inattendu ({quote.get('inAmount')} au lieu de {amount})")
    if (quote.get("inputMint"), quote.get("outputMint")) != (input_mint, output_mint):
        raise Refused("jetons de la transaction absents ou différents de ceux demandés")
    try:
        transaction = VersionedTransaction.from_bytes(base64.b64decode(raw))
    except Exception:  # noqa: BLE001 - octets illisibles : on ne signe pas
        raise Refused("transaction illisible") from None
    message = transaction.message
    if not isinstance(message, MessageV0):
        raise Refused("transaction d'une version non prise en charge (v0 attendue)")
    signers = list(message.account_keys)[: message.header.num_required_signatures]
    wallet = keypair.pubkey()
    if wallet not in signers:
        raise Refused("le wallet n'est pas signataire de cette transaction : refus de signer")
    lamports = amount if input_mint == SOL_MINT else 0
    report = solana_tx.inspect(
        message,
        wallet,
        allowed_programs=programs,
        max_lamports_out=lamports + solana_tx.FEE_ALLOWANCE_LAMPORTS,
        max_token_units_out=amount,
        input_mint=input_mint,
        token_destinations=frozenset(),  # un swap ne vire rien directement depuis le wallet
        announced_priority_fee=_announced_fee(quote),
    )
    if on_programs is not None:
        on_programs(request_id, report.programs)
    if report.problem:
        raise Refused(report.problem)
    signatures = list(transaction.signatures)
    signatures[signers.index(wallet)] = keypair.sign_message(to_bytes_versioned(message))
    signed = VersionedTransaction.populate(message, signatures)
    return base64.b64encode(bytes(signed)).decode(), request_id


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
        extra_programs: frozenset[str] = frozenset(),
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
        self._programs = solana_tx.JUPITER_SWAP_PROGRAMS | frozenset(extra_programs)
        self._kill = KillSwitch(data_dir)
        self._trace = InflightTrace(data_dir, VENUE_KEY)
        self._lock = asyncio.Lock()
        self._halted: str | None = None
        self._stopping = False
        self._account_ready = False
        self._refresh_task: Any = None
        self._swap_task: Any = None
        self._busy = False
        self._current: Any = None
        self._sent: str | None = None  # requestId du swap remis à Jupiter, tant que son issue est inconnue
        self._filled = False  # swap en cours déjà rempli : plus jamais annoncé comme rejeté
        self._last_signature = ""
        self._accepted: set[str] = set()
        self._unknowns: set[str] = set()
        self._seen_programs: set[str] = set()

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
            tokens = {token.symbol: token for token in self._tokens()}
            entries = []
            for symbol, amount in balances.items():
                unit = currency(tokens[symbol])
                total = Money.from_str(f"{amount:f} {unit.code}")  # exact, sans passer par un flottant
                entries.append(AccountBalance(total, Money(0, unit), total))
        except Exception as exc:  # noqa: BLE001 - RPC en panne, montant hors limites : jamais silencieux
            reason = exc if isinstance(exc, RpcError) else f"{type(exc).__name__}: {exc}"
            level = logging.WARNING if self._account_ready else logging.ERROR
            log.log(
                level,
                "soldes Jupiter illisibles : %s%s",
                reason,
                "" if self._account_ready else " ; aucun ordre tant que l'état du compte n'est pas connu",
            )
            return False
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
        self._check_trace()
        await self._refresh_balances()
        self._refresh_task = self.create_task(self._refresh_loop(), name="jupiter-soldes")

    def _check_trace(self) -> None:
        """Un swap remis à Jupiter avant un arrêt, sans issue connue : kill switch (O-096)."""
        pending = self._trace.read()
        if pending is None:
            return
        request_id = pending.get("request_id") or "?"
        signature = pending.get("signature") or "inconnue"
        self._halted = f"swap {request_id} non résolu avant le dernier arrêt"
        self._engage(f"swap Jupiter non résolu avant le dernier arrêt ({request_id}, signature {signature})")
        log.critical(
            "un swap Jupiter remis avant le dernier arrêt n'a pas d'issue connue (requestId %s, "
            "signature %s) : kill switch posé, aucun ordre Jupiter. Vérifiez le wallet %s dans Phantom "
            "ou sur un explorateur, "
            "supprimez %s, puis `brotrading unkill`.",
            request_id,
            signature,
            self._wallet,
            self._trace.path,
        )

    async def _disconnect(self) -> None:
        self._stopping = True
        if self._sent is not None and self._current is not None:
            self._unknown(
                self._current, self._sent, Outcome("ambiguous", "arrêt du nœud pendant l'envoi", {})
            )
        for task in (self._swap_task, self._refresh_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self._swap_task = self._refresh_task = None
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
        log.debug("Jupiter : statut d'ordre non interrogeable ; une trace d'envoi est gardée sous inflight/")

    # --- exécution ---------------------------------------------------------------------------------

    @staticmethod
    def _venue_id(order: Any) -> VenueOrderId:
        return VenueOrderId(str(order.client_order_id)[:TRADE_ID_CHARS])

    def _reject(self, order: Any, reason: str) -> None:
        # Masquée ici : la raison part aussi dans le journal de Nautilus, qui ne passe pas par Python.
        reason = mask(mask_secrets(reason))
        log.warning("ordre Jupiter rejeté : %s", reason)
        self.generate_order_rejected(order, reason, self.clock.timestamp_ns(), False)

    def _accept(self, order: Any) -> None:
        """L'ordre devient « ouvert » pour les stratégies et `pending()` (une fois par ordre)."""
        key = str(order.client_order_id)
        if key in self._accepted:
            return
        self._accepted.add(key)
        self.generate_order_accepted(order, self._venue_id(order), self.clock.timestamp_ns())

    async def _submit_order(self, command: Any) -> None:
        order = command.order
        self.generate_order_submitted(order)
        if self._busy:
            self._reject(order, f"un ordre Jupiter est {BUSY_MARK} : un seul à la fois")
            return
        self._busy, self._current, self._sent, self._filled = True, order, None, False
        self._accept(order)
        # Nautilus attend la fin de `_submit_order` avant de traiter la commande suivante : si le swap
        # était attendu ici, les ordres suivants s'empileraient en silence puis partiraient un à un,
        # même après l'arrêt. Le swap tourne donc dans sa propre tâche, et tout ordre arrivé
        # pendant ce temps est rejeté tout de suite (O-091).
        self._swap_task = self.create_task(self._run_swap(order), name="jupiter-swap")

    async def _run_swap(self, order: Any) -> None:
        try:
            async with self._lock:
                await self._execute_order(order)
        except Refused as exc:
            self._reject(order, str(exc))
        except asyncio.CancelledError:
            if self._sent is not None:
                self._unknown(order, self._sent, Outcome("ambiguous", "arrêt du nœud pendant l'envoi", {}))
            elif not self._filled:
                with contextlib.suppress(Exception):
                    self._reject(order, "arrêt du nœud avant l'envoi du swap")
            raise
        except Exception as exc:  # noqa: BLE001 - une erreur ne doit jamais faire oublier un envoi
            if self._sent is not None:
                outcome = Outcome("ambiguous", f"erreur interne après l'envoi ({type(exc).__name__})", {})
                self._unknown(order, self._sent, outcome)
            elif self._filled:
                log.error("erreur interne après un swap rempli : %s: %s", type(exc).__name__, mask(str(exc)))
            else:
                log.error(
                    "exécution Jupiter interrompue avant envoi : %s: %s", type(exc).__name__, mask(str(exc))
                )
                self._reject(order, f"erreur interne avant envoi : {type(exc).__name__}")
        finally:
            self._busy, self._current, self._sent = False, None, None

    async def _execute_order(self, order: Any) -> None:
        if self._halted is not None:
            raise Refused(f"exécution Jupiter arrêtée : {self._halted}")
        if self._stopping or STOPPING.is_set():
            raise Refused("arrêt en cours : aucun nouvel ordre")
        selling = "SELL" in str(order.side).upper()
        if self._kill.engaged and not selling:
            raise Refused("kill switch posé : aucun achat (les ventes passent, pour liquider)")
        http = self._http
        if not self._account_ready or http is None:
            raise Refused("état du compte inconnu (RPC Solana) : aucun ordre")
        pair = self._pairs.get(str(order.instrument_id))
        if pair is None:
            raise Refused(f"instrument non coté par cette configuration : {order.instrument_id}")
        order_type = str(order.order_type).upper().rsplit(".", 1)[-1]
        if order_type != "MARKET":
            raise Refused("Jupiter Swap n'accepte que des ordres au marché")
        quantity = Decimal(str(order.quantity))
        if selling:
            if order.is_quote_quantity:
                raise Refused("vente : quantité en base attendue")
            source, target, amount = pair.base, pair.quote, pair.base.to_units(quantity)
        else:
            if not order.is_quote_quantity:
                raise Refused("achat : montant en monnaie de cotation attendu (buy_quote)")
            source, target, amount = pair.quote, pair.base, pair.quote.to_units(quantity)
        if amount <= 0:
            raise Refused("montant nul après conversion en plus petites unités")

        try:
            quote = await http.order(
                input_mint=source.mint,
                output_mint=target.mint,
                amount=amount,
                taker=self._wallet,
                slippage_bps=self._slippage_bps,
            )
        except JupiterError as exc:
            raise Refused(f"/order refusé : {exc}") from None
        signed, request_id = self._check_and_sign(quote, source.mint, target.mint, amount)
        self._last_signature = _transaction_id(signed)

        def guard() -> None:
            """Relue juste avant chaque essai d'envoi, après l'attente du limiteur (U-D12)."""
            if self._stopping or STOPPING.is_set():
                raise Refused("arrêt en cours : swap signé mais non envoyé")
            if not selling and self._kill.engaged:
                raise Refused("kill switch posé pendant la préparation de l'achat : rien n'est envoyé")

        guard()

        # À partir d'ici, Jupiter peut exécuter le swap : jamais de rejet net sans issue certaine.
        self._trace.write(
            request_id=request_id,
            signature=self._last_signature or None,
            client_order_id=str(order.client_order_id),
            instrument=pair.instrument_id,
            side="SELL" if selling else "BUY",
            amount=str(amount),
            wallet=self._wallet,
        )
        self._sent = request_id
        try:
            reply = await http.execute(signed, request_id, guard)
        except Refused:  # rien n'est parti, ou l'essai précédent a reçu un 429 : rien n'a été exécuté
            self._resolved()
            raise
        outcome = classify(reply, first=True)
        if outcome.kind == "ambiguous":
            log.warning("issue ambiguë de /execute (%s) : resoumission des mêmes octets", outcome.reason)
            try:
                outcome = classify(await http.execute(signed, request_id, guard), first=False)
            except Refused:  # le premier envoi a pu aboutir : statut inconnu, jamais un rejet net
                why = f"{outcome.reason} ; arrêt ou kill switch : pas de nouvel envoi"
                outcome = Outcome("ambiguous", why, outcome.body)
        if outcome.kind == "success":
            self._fill(order, pair, selling, outcome.body, quote, request_id)
            self._filled = True
            self._confirmed(request_id)
            await self._refresh_balances()  # le wallet fait foi (frais, montants réels)
        elif outcome.kind == "definitive":
            self._resolved()
            raise Refused(f"swap refusé par Jupiter : {outcome.reason}")
        else:
            self._unknown(order, request_id, outcome)

    def _resolved(self) -> None:
        self._sent = None
        self._trace.clear()

    def _confirmed(self, request_id: str) -> None:
        """Swap transmis à la stratégie : la trace s'efface. Pendant l'arrêt, elle ne l'entend plus : la trace
        reste, et le prochain lancement demandera de vérifier le wallet."""
        if not STOPPING.is_set():
            self._resolved()
            return
        self._sent = None
        log.critical(
            "swap Jupiter %s confirmé pendant l'arrêt : non noté par la stratégie. Au prochain lancement, "
            "vérifiez le wallet %s dans Phantom",
            request_id,
            self._wallet,
        )

    def _check_and_sign(self, quote: dict, input_mint: str, output_mint: str, amount: int) -> tuple[str, str]:
        """(transaction signée en base64, requestId) ; `Refused` = rien n'est signé."""
        return check_and_sign(
            quote,
            self._keypair,
            self._programs,
            input_mint,
            output_mint,
            amount,
            on_programs=self._log_programs,
        )

    def _log_programs(self, request_id: str, programs: list[str]) -> None:
        """Programmes en INFO ; un programme hors de la liste standard est signalé une fois (WARNING)."""
        log.info("programmes de la transaction %s : %s", request_id, ", ".join(programs))
        new = sorted({p for p in programs if p not in solana_tx.STANDARD_PROGRAMS} - self._seen_programs)
        if new:
            self._seen_programs.update(new)
            log.warning(
                "programme hors liste standard dans un swap Jupiter : %s (signalé une fois)", ", ".join(new)
            )

    def _fill(self, order: Any, pair: Pair, selling: bool, body: dict, quote: dict, request_id: str) -> None:
        total_in = body.get("totalInputAmount")
        total_out = body.get("totalOutputAmount")
        if total_in is None or total_out is None:
            log.warning("montants réels absents de /execute : montants cotés utilisés (%s)", request_id)
            total_in = quote.get("inAmount") if total_in is None else total_in
            total_out = quote.get("outAmount") if total_out is None else total_out
        # Lecture complète avant tout événement : une valeur illisible lève ici (statut inconnu, O-093).
        if selling:
            base_qty, quote_amount = pair.base.from_units(total_in), pair.quote.from_units(total_out)
        else:
            base_qty, quote_amount = pair.base.from_units(total_out), pair.quote.from_units(total_in)
        if base_qty <= 0 or quote_amount <= 0:
            raise ValueError("succès annoncé mais montant nul")
        signature = str(body.get("signature") or request_id)
        last_qty = Quantity.from_str(_decimal_str(base_qty, pair.size_precision))
        last_px = Price.from_str(_decimal_str(quote_amount / base_qty, pair.price_precision))
        unit = currency(pair.quote)
        ts = self.clock.timestamp_ns()
        venue_order_id = self._venue_id(order)
        if order.is_quote_quantity:
            # Un achat en monnaie de cotation devient, une fois exécuté, la quantité de base reçue :
            # sans cette mise à jour, l'ordre resterait « partiellement rempli » (2 USDC ≠ 0,0133 SOL).
            self.generate_order_updated(order, venue_order_id, last_qty, None, None, None, ts)
        self.generate_order_filled(
            order,
            venue_order_id,
            None,
            TradeId(signature[:TRADE_ID_CHARS]),
            last_qty,
            last_px,
            unit,
            Money(0, unit),
            LiquiditySide.TAKER,
            ts,
        )
        log.info("swap Jupiter confirmé : requestId %s, signature %s", request_id, signature)

    def _engage(self, reason: str) -> None:
        try:
            self._kill.engage(reason)
        except OSError as exc:
            log.critical("kill switch impossible à poser (%s) : exécution Jupiter arrêtée en mémoire", exc)

    def _unknown(self, order: Any, request_id: str, outcome: Outcome) -> None:
        key = str(order.client_order_id)
        self._halted = f"statut inconnu du swap {request_id}"
        if key in self._unknowns:
            return
        self._unknowns.add(key)
        signature = outcome.body.get("signature") or self._last_signature or "pas encore connue"
        # Jupiter a reçu la demande ; son issue reste inconnue : l'ordre reste ouvert (accepté, sans
        # fill), ce qui bloque aussi les stratégies qui attendent qu'aucun ordre ne soit ouvert.
        self._accept(order)
        self._engage(f"statut inconnu d'un swap Jupiter ({request_id}, signature {signature})")
        log.critical(
            "statut inconnu d'un swap Jupiter (%s) : kill switch posé, aucun nouvel ordre Jupiter. "
            "Vérifiez le wallet %s dans Phantom ou sur un explorateur (requestId %s, signature %s), "
            "supprimez %s, puis `brotrading unkill`.",
            mask(outcome.reason),
            self._wallet,
            request_id,
            signature,
            self._trace.path,
        )
