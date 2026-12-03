"""Exécution Jupiter Prediction en live (D-023) : un ordre à la fois, au marché seulement.

1. `GET /trading-status` : trading suspendu = refus.
2. Achat en USD (au moins 5) : `POST /orders` (`depositAmount` en unités USDC, `depositMint` USDC).
   Vente en contrats : la position de la plateforme est lue (`GET /positions`) ; moins que la
   position = `POST /orders` (`contractsMicro`), toute la position = `DELETE /positions/{pk}`,
   plus = refus (O-080, O-081).
3. Contrôles avant de signer (O-082, O-084) : transaction v0 présente, compte d'ordre présent,
   marché, côté, sens, position et contrats conformes, wallet signataire, `slippageBps` et prix
   plafond de l'ordre (`maxBuyPriceUsd` à l'achat, `minSellPriceUsd` à la vente) à moins de
   `risk.max_slippage_bps` de la dernière cotation. Sinon rien n'est signé.
   La transaction est inspectée (`brotrading.venues.solana_tx`, D-024) : virements System et Token
   signés par le wallet bornés, délégation et fermeture au profit d'un tiers refusées. Le programme
   de Jupiter Prediction n'étant pas documenté, un programme inconnu n'est que journalisé.
4. Trace `<données>/inflight/jupiter_predict.json`, puis signature du wallet à son index et
   `POST /execute` avec le `context` reçu, tel quel.
   - `Failed`, HTTP 4xx, 429 persistant : rejet, rien n'a été exécuté.
   - `Success` ou ambigu (réseau, délai, 5xx) : **aucune resoumission** ; suivi par
     `GET /orders/status/{orderPubkey}` jusqu'à `fill_timeout_secs` (O-077).
5. `filled` : fill aux montants réels de `GET /history` (O-078) ; `failed` : rejet ; introuvable,
   illisible ou en attente au délai : statut inconnu, kill switch, CRITICAL, plus aucun ordre (I4).
Au plus un `POST /orders` (ou `DELETE`) et un `POST /execute` par ordre de stratégie.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import ExecutionClient
from nautilus_trader.model import AccountBalance, LiquiditySide, Money, Price, Quantity, TradeId, VenueOrderId
from solders.message import MessageV0, to_bytes_versioned
from solders.transaction import VersionedTransaction

from brotrading.logs import mask
from brotrading.redact import mask_secrets
from brotrading.risk import KillSwitch
from brotrading.rules import JUPPRED_MIN_BUY_USD
from brotrading.venues import solana_tx
from brotrading.venues.inflight import InflightTrace
from brotrading.venues.jupiter.http import ExecuteReply, JupiterError
from brotrading.venues.jupiter.instruments import currency
from brotrading.venues.jupiter.rpc import RpcError, SolanaRpc
from brotrading.venues.jupiter_predict.data import SharedPredictHttp
from brotrading.venues.jupiter_predict.http import PredictHttp
from brotrading.venues.jupiter_predict.instruments import (
    USDC,
    decimal_str,
    from_micro,
    parse,
    to_micro,
)

log = logging.getLogger("brotrading.jupiter_predict")

BALANCE_REFRESH_SECS = 60.0
STATUS_POLL_SECS = 1.0
ID_CHARS = 36
BPS = Decimal(10_000)
VENUE_KEY = "jupiter_predict"


class Refused(Exception):
    """L'ordre ne part pas : rien n'a été signé ni exécuté."""


def _micro(value: Any) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _bps(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class PredictExecutionClient(ExecutionClient):
    def __init__(
        self,
        *,
        markets: list[str],
        shared: SharedPredictHttp,
        keypair: Any,
        rpc_url: str,
        slippage_bps: int,
        fill_timeout_secs: float,
        data_dir: Path,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._quotes = kwargs.get("cache")  # cache du nœud : dernières cotations
        self._markets = set(markets)
        self._shared = shared
        self._http: PredictHttp | None = None
        self._keypair = keypair
        self._wallet = str(keypair.pubkey())
        self._rpc_url = rpc_url
        self._rpc: SolanaRpc | None = None
        self._slippage_bps = slippage_bps
        self._fill_timeout = fill_timeout_secs
        self._kill = KillSwitch(data_dir)
        self._trace = InflightTrace(data_dir, VENUE_KEY)
        self._lock = asyncio.Lock()
        self._halted: str | None = None
        self._stopping = False
        self._current: Any = None
        self._unknowns: set[str] = set()
        self._account_ready = False
        self._refresh_task: Any = None
        self._order_task: Any = None
        self._busy = False
        self._inflight: str | None = None
        self._accepted: set[str] = set()

    def __repr__(self) -> str:  # jamais la clé : seulement l'adresse publique
        return f"PredictExecutionClient(wallet={self._wallet})"

    # --- connexion et état du compte ---------------------------------------------------------------

    async def _refresh_balances(self) -> bool:
        if self._rpc is None:
            return False
        try:
            balances = await self._rpc.balances(self._wallet, [USDC])
            unit = currency(USDC)
            total = Money.from_str(f"{balances['USDC']:f} {unit.code}")  # exact, sans flottant
        except Exception as exc:  # noqa: BLE001 - RPC en panne, montant hors limites : jamais silencieux
            reason = exc if isinstance(exc, RpcError) else f"{type(exc).__name__}: {exc}"
            level = logging.WARNING if self._account_ready else logging.ERROR
            log.log(
                level,
                "solde USDC illisible : %s%s",
                reason,
                "" if self._account_ready else " ; aucun ordre tant que l'état du compte n'est pas connu",
            )
            return False
        self.generate_account_state(
            balances=[AccountBalance(total, Money(0, unit), total)],
            margins=[],
            reported=True,
            ts_event=self.clock.timestamp_ns(),
        )
        if not self._account_ready:
            log.info(
                "solde du wallet %s pour Jupiter Prediction : USDC %s",
                self._wallet,
                f"{balances['USDC'].normalize():f}",
            )
        self._account_ready = True
        return True

    async def _log_positions(self) -> None:
        if self._http is None:
            return
        try:
            rows = await self._http.positions(self._wallet)
        except JupiterError as exc:
            log.warning("positions Jupiter Prediction illisibles : %s", exc)
            return
        if not rows:
            log.info("aucune position Jupiter Prediction pour le wallet %s", self._wallet)
        for row in rows:
            contracts = _micro(row.get("contractsMicro"))
            avg = _micro(row.get("avgPriceUsd"))
            side = "OUI" if row.get("isYes") else "NON"
            shown = f"{from_micro(contracts).normalize():f}" if contracts is not None else "?"
            price = f", prix moyen {from_micro(avg).normalize():f} USD" if avg else ""
            log.info(
                "position Jupiter Prediction : %s %s, %s contrats%s", row.get("marketId"), side, shown, price
            )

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
        await self._log_positions()
        self._refresh_task = self.create_task(self._refresh_loop(), name="juppred-solde")

    def _check_trace(self) -> None:
        """Un ordre remis à Jupiter avant un arrêt, sans issue connue : kill switch (D-024, O-096)."""
        pending = self._trace.read()
        if pending is None:
            return
        order_pubkey = pending.get("order_pubkey") or "?"
        self._halted = f"ordre {order_pubkey} non résolu avant le dernier arrêt"
        self._engage(f"ordre Jupiter Prediction non résolu avant le dernier arrêt ({order_pubkey})")
        log.critical(
            "un ordre Jupiter Prediction remis avant le dernier arrêt n'a pas d'issue connue (%s) : "
            "kill switch "
            "posé, aucun ordre. Vérifiez le wallet %s sur jup.ag, supprimez %s, puis `brotrading unkill`.",
            order_pubkey,
            self._wallet,
            self._trace.path,
        )

    async def _disconnect(self) -> None:
        self._stopping = True
        if self._inflight is not None and self._current is not None:
            self._unknown(self._current, self._inflight, "arrêt du nœud pendant le suivi de l'ordre")
        for task in (self._order_task, self._refresh_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        self._order_task = self._refresh_task = None
        if self._rpc is not None:
            await self._rpc.aclose()
            self._rpc = None
        if self._http is not None:
            self._http = None
            await self._shared.release()

    # --- rapports de réconciliation : chaque ordre est suivi jusqu'à son issue pendant l'envoi -------

    async def _generate_order_status_report(self, command: Any) -> Any:
        return None

    async def _generate_order_status_reports(self, command: Any) -> list:
        return []

    async def _generate_fill_reports(self, command: Any) -> list:
        return []

    async def _generate_position_status_reports(self, command: Any) -> list:
        return []

    async def _cancel_order(self, command: Any) -> None:
        log.debug("Jupiter Prediction : un ordre au marché ne s'annule pas")

    async def _cancel_all_orders(self, command: Any) -> None:
        log.debug("Jupiter Prediction : un ordre au marché ne s'annule pas")

    async def _query_account(self, command: Any) -> None:
        async with self._lock:
            await self._refresh_balances()

    async def _query_order(self, command: Any) -> None:
        log.debug("Jupiter Prediction : le statut de chaque ordre est suivi pendant son envoi")

    # --- exécution ---------------------------------------------------------------------------------

    def _reject(self, order: Any, reason: str) -> None:
        # Masquée ici : la raison part aussi dans le journal de Nautilus, qui ne passe pas par Python.
        reason = mask(mask_secrets(reason))
        log.warning("ordre Jupiter Prediction rejeté : %s", reason)
        self.generate_order_rejected(order, reason, self.clock.timestamp_ns(), False)

    async def _submit_order(self, command: Any) -> None:
        """Un ordre à la fois : un second ordre arrivé pendant le premier est rejeté, jamais mis en file
        (une file ferait partir plusieurs ordres pour une seule intention, constat B1 du lot 3)."""
        order = command.order
        self.generate_order_submitted(order)
        if self._busy:
            self._reject(order, "un ordre Jupiter Prediction est déjà en cours : un seul à la fois")
            return
        self._busy, self._current = True, order
        self._inflight = None
        self._accept(order, str(order.client_order_id))  # visible tout de suite comme ouvert (O-091)
        # Nautilus attend la fin de `_submit_order` avant la commande suivante : l'ordre est suivi dans
        # sa propre tâche, sinon les ordres suivants s'empileraient puis partiraient après l'arrêt.
        self._order_task = self.create_task(self._run_order(order), name="juppred-ordre")

    async def _run_order(self, order: Any) -> None:
        try:
            async with self._lock:
                await self._execute_order(order)
        except Refused as exc:  # levé seulement avant `/execute`, ou sur un refus définitif de `/execute`
            self._reject(order, str(exc))
        except asyncio.CancelledError:
            if self._inflight is not None:
                self._unknown(order, self._inflight, "arrêt du nœud pendant le suivi de l'ordre")
            else:
                with contextlib.suppress(Exception):
                    self._reject(order, "arrêt du nœud avant l'envoi de l'ordre")
            raise
        except Exception as exc:  # noqa: BLE001 - une erreur ne doit jamais faire oublier un envoi
            if self._inflight is not None:
                self._unknown(order, self._inflight, f"erreur interne après l'envoi ({type(exc).__name__})")
            else:
                log.error(
                    "exécution Jupiter Prediction interrompue avant envoi : %s: %s", type(exc).__name__, exc
                )
                self._reject(order, f"erreur interne avant envoi : {type(exc).__name__}")
        finally:
            self._busy, self._current = False, None
            self._inflight = None

    def _accept(self, order: Any, order_pubkey: str) -> None:
        """L'ordre est chez Jupiter : il devient « ouvert » pour les stratégies (une fois par ordre)."""
        key = str(order.client_order_id)
        if key in self._accepted:
            return
        self._accepted.add(key)
        self.generate_order_accepted(order, self._venue_id(order), self.clock.timestamp_ns())

    @staticmethod
    def _venue_id(order: Any) -> VenueOrderId:
        """Identifiant stable de l'ordre, de l'acceptation au fill (le compte d'ordre est journalisé)."""
        return VenueOrderId(str(order.client_order_id)[:ID_CHARS])

    def _reference(self, order: Any, buying: bool) -> Decimal:
        quote = self._quotes.quote(order.instrument_id) if self._quotes is not None else None
        if quote is None:
            raise Refused("aucune cotation reçue : prix de référence inconnu")
        return Decimal(str(quote.ask_price if buying else quote.bid_price))

    async def _execute_order(self, order: Any) -> None:
        if self._halted is not None:
            raise Refused(f"exécution Jupiter Prediction arrêtée : {self._halted}")
        if self._stopping:
            raise Refused("arrêt en cours : aucun nouvel ordre")
        buying = "BUY" in str(order.side).upper()
        if self._kill.engaged and buying:  # une vente réduit toujours la position : la liquidation passe
            raise Refused("kill switch posé : aucun achat")
        if not self._account_ready or self._http is None:
            raise Refused("état du compte inconnu (RPC Solana) : aucun ordre")
        found = parse(str(order.instrument_id))
        if found is None or found[0] not in self._markets:
            raise Refused(
                f"instrument non déclaré dans venues.jupiter_predict.markets : {order.instrument_id}"
            )
        market_id, is_yes = found
        if str(order.order_type).upper().rsplit(".", 1)[-1] != "MARKET":
            raise Refused("Jupiter Prediction n'accepte ici que des ordres au marché")
        quantity = Decimal(str(order.quantity))
        reference = self._reference(order, buying)
        try:
            active = await self._http.trading_active()
        except JupiterError as exc:
            raise Refused(f"état du trading illisible : {exc}") from None
        if not active:
            raise Refused("trading suspendu chez Jupiter Prediction (`trading-status`)")

        if buying:
            if not order.is_quote_quantity:
                raise Refused("un achat s'exprime en USD (take_usd ou buy_quote)")
            if quantity < Decimal(str(JUPPRED_MIN_BUY_USD)):
                raise Refused(f"un achat engage au moins {JUPPRED_MIN_BUY_USD:g} USD")
            deposit = USDC.to_units(quantity)
            expected = {"position": None, "contracts": None}
            reply = await self._http.create_order(
                {
                    "ownerPubkey": self._wallet,
                    "marketId": market_id,
                    "isYes": is_yes,
                    "isBuy": True,
                    "depositAmount": str(deposit),
                    "depositMint": USDC.mint,
                }
            )
        else:
            if order.is_quote_quantity:
                raise Refused("une vente s'exprime en nombre de contrats")
            contracts = to_micro(quantity)
            if contracts <= 0:
                raise Refused("vente de zéro contrat")
            position, held = await self._position(market_id, is_yes)
            if contracts > held:
                raise Refused(
                    f"vente de {from_micro(contracts).normalize():f} contrats, "
                    f"{from_micro(held).normalize():f} détenus chez Jupiter Prediction"
                )
            expected = {"position": position, "contracts": contracts}
            if contracts == held:
                reply = await self._http.close_position(position, self._wallet)
            else:
                reply = await self._http.create_order(
                    {
                        "ownerPubkey": self._wallet,
                        "marketId": market_id,
                        "positionPubkey": position,
                        "isYes": is_yes,
                        "isBuy": False,
                        "contractsMicro": str(contracts),
                    }
                )
        if reply.status != 200:
            raise Refused(f"ordre refusé par Jupiter Prediction : {reply.error or f'HTTP {reply.status}'}")
        built = reply.body
        details = self._check(built, market_id, is_yes, buying, expected, reference)
        signed = self._sign(built, deposit if buying else 0)
        order_pubkey = str(details["orderPubkey"])
        request_id = str(order.client_order_id)
        if self._stopping:
            raise Refused("arrêt en cours : ordre signé mais non envoyé")
        self._trace.write(
            order_pubkey=order_pubkey,
            client_order_id=request_id,
            market_id=market_id,
            side="BUY" if buying else "SELL",
            wallet=self._wallet,
        )
        self._inflight = order_pubkey  # à partir d'ici, un échec n'est plus un simple rejet
        reply = await self._http.execute(signed, built["execution"]["context"], request_id)
        outcome = self._classify(reply)
        if outcome == "definitive":
            self._inflight = None  # Jupiter n'a rien exécuté
            self._trace.clear()
            raise Refused(
                f"exécution refusée : {reply.body.get('error') or reply.error or f'HTTP {reply.status}'}"
            )
        if outcome == "ambiguous":
            log.warning(
                "issue ambiguë de /execute (%s) : pas de nouvel envoi, suivi du statut de l'ordre %s",
                reply.error or f"HTTP {reply.status}",
                order_pubkey,
            )
        else:
            log.info(
                "ordre Jupiter Prediction envoyé (signature %s) : en attente du keeper",
                reply.body.get("signature") or "?",
            )
        final, why = await self._track(order_pubkey)
        if final == "filled":
            await self._fill(order, details, buying)
            self._inflight = None
            self._trace.clear()
        elif final == "failed":
            self._inflight = None
            self._trace.clear()
            self._reject(order, "ordre non exécuté par le keeper (statut `failed`)")
        else:
            self._unknown(order, order_pubkey, why)

    async def _position(self, market_id: str, is_yes: bool) -> tuple[str, int]:
        try:
            rows = await self._http.positions(self._wallet, market_id, is_yes)  # type: ignore[union-attr]
        except JupiterError as exc:
            raise Refused(f"positions illisibles : {exc}") from None
        for row in rows:
            held = _micro(row.get("contractsMicro")) or 0
            if row.get("marketId") == market_id and bool(row.get("isYes")) == is_yes and held > 0:
                return str(row.get("pubkey")), held
        raise Refused(f"aucune position {'OUI' if is_yes else 'NON'} sur {market_id} chez Jupiter Prediction")

    def _check(
        self, built: dict, market_id: str, is_yes: bool, buying: bool, expected: dict, reference: Decimal
    ) -> dict:
        """Les détails de l'ordre si la réponse est conforme ; sinon `Refused` (rien n'est signé)."""
        details = built.get("order")
        if not built.get("transaction") or not isinstance(details, dict):
            raise Refused("réponse de /orders sans transaction ni ordre")
        if not details.get("orderPubkey"):
            raise Refused("ordre sans compte d'ordre (marché Jupiter Forecast ?) : non pris en charge")
        context = (
            (built.get("execution") or {}).get("context")
            if isinstance(built.get("execution"), dict)
            else None
        )
        if context is None:
            raise Refused("réponse de /orders sans contexte d'exécution")
        if (
            details.get("marketId") != market_id
            or details.get("isYes") is not is_yes
            or details.get("isBuy") is not buying
        ):
            raise Refused("ordre construit différent de la demande (marché, côté ou sens)")
        if expected["position"] is not None and details.get("positionPubkey") != expected["position"]:
            raise Refused("ordre construit sur une autre position")
        if (
            expected["contracts"] is not None
            and _micro(details.get("contractsMicro")) != expected["contracts"]
        ):
            raise Refused("nombre de contrats différent de la demande")
        slippage = _bps(details.get("slippageBps"))
        if slippage is not None and slippage > self._slippage_bps:
            raise Refused(f"écart estimé {slippage} bps > {self._slippage_bps} bps permis")
        bound_key = "maxBuyPriceUsd" if buying else "minSellPriceUsd"
        try:
            bound = from_micro(details.get(bound_key))
        except (TypeError, ValueError, InvalidOperation):
            raise Refused(f"prix plafond absent de l'ordre ({bound_key})") from None
        tolerance = reference * Decimal(self._slippage_bps) / BPS
        if (buying and bound > reference + tolerance) or (not buying and bound < reference - tolerance):
            raise Refused(
                f"prix plafond {bound.normalize():f} trop loin de la cotation {reference.normalize():f} "
                f"(plus de {self._slippage_bps} bps)"
            )
        return details

    def _sign(self, built: dict, deposit_units: int) -> str:
        try:
            transaction = VersionedTransaction.from_bytes(base64.b64decode(built["transaction"]))
        except Exception:  # noqa: BLE001 - octets illisibles : on ne signe pas
            raise Refused("transaction illisible") from None
        message = transaction.message
        if not isinstance(message, MessageV0):
            raise Refused("transaction d'une version non prise en charge (v0 attendue)")
        signers = list(message.account_keys)[: message.header.num_required_signatures]
        wallet = self._keypair.pubkey()
        if wallet not in signers:
            raise Refused("le wallet n'est pas signataire de cette transaction : refus de signer")
        report = solana_tx.inspect(
            message,
            wallet,
            allowed_programs=None,
            max_lamports_out=solana_tx.FEE_ALLOWANCE_LAMPORTS,
            max_token_units_out=deposit_units,
        )
        log.debug("programmes de la transaction Jupiter Prediction : %s", ", ".join(report.programs))
        if report.problem:
            raise Refused(report.problem)
        signatures = list(transaction.signatures)
        signatures[signers.index(wallet)] = self._keypair.sign_message(to_bytes_versioned(message))
        return base64.b64encode(bytes(VersionedTransaction.populate(message, signatures))).decode()

    @staticmethod
    def _classify(reply: ExecuteReply) -> str:
        """« landed », « definitive » (rien n'a été exécuté) ou « ambiguous »."""
        if reply.status is None or reply.status >= 500:
            return "ambiguous"
        if reply.status >= 400:  # dont un 429 persistant : la transaction n'a pas été reçue
            return "definitive"
        status = reply.body.get("status")
        if status == "Success":
            return "landed"
        if status == "Failed":
            return "definitive"
        return "ambiguous"

    async def _track(self, order_pubkey: str) -> tuple[str, str]:
        """(« filled », « failed » ou « unknown », dernière raison) avant `fill_timeout_secs`."""
        deadline = time.monotonic() + self._fill_timeout
        last = "aucune lecture"
        while True:
            reply = await self._http.order_status(order_pubkey)  # type: ignore[union-attr]
            if reply.status == 200:
                status = str(reply.body.get("status") or "").lower()
                if status in ("filled", "failed"):
                    return status, ""
                last = f"statut « {status or '?'} »"
            elif reply.status == 404:
                last = "ordre introuvable (HTTP 404)"
            else:
                last = reply.error or f"HTTP {reply.status}"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "unknown", last
            await asyncio.sleep(min(STATUS_POLL_SECS, remaining))

    async def _fill(self, order: Any, details: dict, buying: bool) -> None:
        order_pubkey = str(details["orderPubkey"])
        contracts, price, fee = 0, Decimal(0), Decimal(0)
        try:
            events = await self._http.history(self._wallet, str(details.get("positionPubkey") or ""))  # type: ignore[union-attr]
        except JupiterError as exc:
            log.warning("historique illisible (%s) : montants estimés utilisés pour %s", exc, order_pubkey)
            events = []
        fills = [
            e for e in events if e.get("orderPubkey") == order_pubkey and e.get("eventType") == "order_filled"
        ]
        weighted = Decimal(0)
        for event in fills:
            filled = _micro(event.get("filledContractsMicro")) or 0
            avg = _micro(event.get("avgFillPriceUsd")) or 0
            contracts += filled
            weighted += Decimal(filled) * from_micro(avg)
            fee += from_micro(_micro(event.get("feeUsd")) or 0)
        if contracts > 0:
            price = weighted / Decimal(contracts)
        else:
            log.warning(
                "fill absent de l'historique : montants estimés de /orders utilisés pour %s", order_pubkey
            )
            contracts = _micro(details.get("contractsMicro")) or 0
            cost = _micro(details.get("orderCostUsd")) or 0
            price = Decimal(cost) / Decimal(contracts) if contracts else Decimal(0)
            fee = from_micro(_micro(details.get("estimatedTotalFeeUsd")) or 0)
        if contracts <= 0 or price <= 0:
            self._unknown(order, order_pubkey, "ordre rempli sans quantité ni prix lisibles")
            return
        self._accept(order, order_pubkey)
        ts = self.clock.timestamp_ns()
        venue_order_id = self._venue_id(order)
        last_qty = Quantity.from_str(decimal_str(from_micro(contracts)))
        if order.is_quote_quantity:  # 6 USD deviennent, une fois exécutés, des contrats
            self.generate_order_updated(order, venue_order_id, last_qty, None, None, None, ts)
        unit = currency(USDC)
        self.generate_order_filled(
            order,
            venue_order_id,
            None,
            TradeId(order_pubkey[:ID_CHARS]),
            last_qty,
            Price.from_str(decimal_str(price)),
            unit,
            Money.from_str(f"{fee.quantize(Decimal(1).scaleb(-unit.precision)):f} {unit.code}"),
            LiquiditySide.TAKER,
            ts,
        )
        log.info("ordre Jupiter Prediction exécuté : %s", order_pubkey)

    def _engage(self, reason: str) -> None:
        try:
            self._kill.engage(reason)
        except OSError as exc:
            log.critical(
                "kill switch impossible à poser (%s) : exécution Jupiter Prediction arrêtée en mémoire", exc
            )

    def _unknown(self, order: Any, order_pubkey: str, why: str) -> None:
        self._halted = f"statut inconnu de l'ordre {order_pubkey}"
        key = str(order.client_order_id)
        if key in self._unknowns:
            return
        self._unknowns.add(key)
        # L'ordre reste ouvert (accepté, sans fill) : la stratégie ne le croit ni rempli ni rejeté.
        self._accept(order, order_pubkey)
        self._engage(f"statut inconnu d'un ordre Jupiter Prediction ({order_pubkey}) : {why}")
        log.critical(
            "statut inconnu au bout de %g s (%s) : kill switch posé, aucun nouvel ordre Jupiter Prediction. "
            "Vérifiez l'ordre %s du wallet %s sur jup.ag ou un explorateur, puis `brotrading unkill`.",
            self._fill_timeout,
            why,
            order_pubkey,
            self._wallet,
        )
