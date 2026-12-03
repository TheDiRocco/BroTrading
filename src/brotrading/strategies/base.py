"""Classe de base des stratégies BroTrading, au-dessus de `nautilus_trader.trading.Strategy` (D-017).

Une stratégie maison hérite de `BroStrategy`, définit `name`, ses `Params`, et les crochets
Nautilus dont elle a besoin (`on_start`, `on_quote`, `on_order_filled`…), plus trois crochets
BroTrading : `on_signal(signal)` (TradingView), `on_research(result)` (Firecrawl) et
`on_timer(name)` (minuterie posée par `every`).

Ce que BroTrading fait autour de ces crochets, sans que la stratégie ait à appeler `super()` :
- avant `on_start` : surveillance du kill switch (chaque seconde) et vidage des files d'entrée ;
- avant `on_quote` : dernier prix connu (valeur en USD des ordres, PnL latent) ;
- avant `on_order_filled`, `on_order_denied`, `on_order_rejected`, `on_order_canceled` : journal
  et registre du PnL ;
- toute exception d'un crochet est attrapée et comptée : à `risk.max_strategy_errors`, le kill
  switch est posé et la stratégie est suspendue.

Chaque ordre passe par `submit_order` : règles de la plateforme, puis RiskGuard, puis le marché.
Les aides `buy`, `sell`, `buy_quote` et `limit` rendent ce verdict (`ok`, `code`, `reason`).
"""

from __future__ import annotations

import datetime as dt
import functools
import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from nautilus_trader.model import InstrumentId, OrderSide, Quantity, Venue
from nautilus_trader.trading import Strategy
from pydantic import BaseModel, ConfigDict

from brotrading.config import RiskConfig
from brotrading.risk import USD_LIKE, DailyPnl, KillSwitch, OrderIntent, RiskGuard
from brotrading.rules import OrderShape, rules_for
from brotrading.signals import SignalHub
from brotrading.verdict import ACCEPTED, Verdict, refused

log = logging.getLogger("brotrading.strategy")

KILL_POLL_SECS = 1.0
DRAIN_SECS = 0.25
EPSILON = 1e-9


class BroParams(BaseModel):
    """Paramètres d'une stratégie : validés strictement (un paramètre inconnu est refusé)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


@dataclass
class BroServices:
    """Ce que le nœud fournit à la stratégie. Sans services (stratégie créée à la main), des valeurs
    sûres sont prises : mode papier, limites par défaut, kill switch du dossier de données."""

    mode: str = "paper"
    risk: RiskConfig = field(default_factory=RiskConfig)
    kill: KillSwitch | None = None
    pnl: DailyPnl | None = None
    hub: SignalHub | None = None
    wallet_addresses: dict[str, str] = field(default_factory=dict)
    data_dir: Path | None = None


# Crochets encadrés : (nom, travail de BroTrading fait juste avant le code de la stratégie).
_PRE_HOOKS: dict[str, str | None] = {
    "on_start": "_bro_before_start",
    "on_stop": "_bro_before_stop",
    "on_quote": "_bro_before_quote",
    "on_order_filled": "_bro_before_filled",
    "on_order_denied": "_bro_before_denied",
    "on_order_rejected": "_bro_before_rejected",
    "on_order_canceled": "_bro_before_canceled",
    "on_trade": None,
    "on_bar": None,
    "on_signal": None,
    "on_research": None,
    "on_timer": None,
    "on_order_accepted": None,
    "on_order_expired": None,
    "on_position_opened": None,
    "on_position_changed": None,
    "on_position_closed": None,
}


def _wrap(hook_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    pre = _PRE_HOOKS[hook_name]

    @functools.wraps(fn)
    def hook(self: BroStrategy, *args: Any) -> Any:
        active: set[str] = self._bro_active
        if hook_name in active:  # appel par super() : l'encadrement est déjà fait
            return fn(self, *args)
        active.add(hook_name)
        try:
            if pre is not None:
                try:
                    getattr(self, pre)(*args)
                except Exception:
                    log.exception("erreur interne de BroTrading avant %s", hook_name)
            if (self._bro_suspended or self._bro_stopping) and hook_name != "on_stop":
                return None
            try:
                return fn(self, *args)
            except Exception as exc:  # noqa: BLE001 - une stratégie ne doit pas abattre le nœud
                self._bro_strategy_error(hook_name, exc)
                return None
        finally:
            active.discard(hook_name)

    hook._bro_wrapped = True  # type: ignore[attr-defined]
    return hook


def _wrap_hooks(cls: type) -> None:
    for hook_name in _PRE_HOOKS:
        fn = cls.__dict__.get(hook_name)
        if callable(fn) and not getattr(fn, "_bro_wrapped", False):
            setattr(cls, hook_name, _wrap(hook_name, fn))


def _side(value: Any) -> str:
    return "SELL" if "SELL" in str(value).upper() else "BUY"


def _float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).split()[0])
    except (ValueError, IndexError):
        return None


class BroStrategy(Strategy):
    """Base de toute stratégie. Une stratégie maison hérite de cette classe et définit `name`."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    Params: ClassVar[type[BroParams]] = BroParams

    def __new__(cls, config: Any, *args: Any, **kwargs: Any):  # PyO3 : __new__ ne prend que la config
        return super().__new__(cls, config)

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        _wrap_hooks(cls)

    def __init__(
        self, config: Any, params: BroParams | None = None, services: BroServices | None = None
    ) -> None:
        super().__init__(config)
        self.params = params if params is not None else self.Params()
        services = services if services is not None else BroServices()
        if services.kill is None:
            from brotrading.paths import data_dir

            services.kill = KillSwitch(data_dir())
        if services.pnl is None:
            services.pnl = DailyPnl(services.data_dir)
        self.services = services
        self._bro_kill: KillSwitch = services.kill
        self._bro_pnl: DailyPnl = services.pnl
        self._bro_guard = RiskGuard(services.risk, services.kill, services.pnl.today)
        self._bro_active: set[str] = set()
        self._bro_suspended = False
        self._bro_stopping = False
        self._bro_errors = 0
        self._bro_kill_applied = False
        self._bro_quotes: dict[str, tuple[float, float]] = {}
        self._bro_instruments: set[str] = set()

    # --- Accès simples ----------------------------------------------------------------------------

    @property
    def mode(self) -> str:
        """« paper » ou « live »."""
        return self.services.mode

    @property
    def wallet_addresses(self) -> dict[str, str]:
        """Adresses publiques du wallet (« solana », « evm ») ; jamais les clés."""
        return dict(self.services.wallet_addresses)

    @property
    def kill_engaged(self) -> bool:
        return self._bro_kill.engaged

    def position(self, instrument: str) -> float:
        """Quantité détenue (négative si vendue à découvert), d'après les exécutions de cette course."""
        return self._bro_pnl.position(instrument)

    def pnl_today(self) -> float:
        """PnL du jour en USD (réalisé + latent)."""
        return self._bro_pnl.today()

    def balances(self, venue: str) -> dict[str, float]:
        """Soldes totaux du compte d'une plateforme (« JUPITER », « FAKE »…), par devise.

        En live, ils viennent de la plateforme (pour Jupiter : le wallet, lu par RPC) ; vides tant
        que le compte n'est pas connu.
        """
        try:
            account = self.portfolio.account(Venue(venue))
        except Exception:  # noqa: BLE001 - plateforme inconnue : aucun solde
            return {}
        if account is None:
            return {}
        totals = account.balances_total()
        return {str(currency): _float(money) or 0.0 for currency, money in dict(totals).items()}

    def last_price(self, instrument: str) -> float | None:
        """Milieu de la dernière cotation reçue."""
        quote = self._bro_quotes.get(instrument)
        return (quote[0] + quote[1]) / 2 if quote else None

    # --- Crochets par défaut (la stratégie les redéfinit au besoin) -------------------------------

    def on_start(self) -> None:
        pass

    def on_stop(self) -> None:
        pass

    def on_quote(self, quote: Any) -> None:
        pass

    def on_order_filled(self, event: Any) -> None:
        pass

    def on_order_denied(self, event: Any) -> None:
        pass

    def on_order_rejected(self, event: Any) -> None:
        pass

    def on_order_canceled(self, event: Any) -> None:
        pass

    def on_signal(self, signal: Any) -> None:
        """Signal reçu (webhook TradingView). Appelé par la minuterie de BroTrading, jamais par Nautilus."""

    def on_research(self, result: Any) -> None:
        """Résultat de recherche web (Firecrawl)."""

    def on_timer(self, name: str) -> None:
        """Minuterie posée par `every(secondes, name)`."""

    # --- Aides de la stratégie --------------------------------------------------------------------

    def _bro_resolve(self, instrument: str) -> tuple[InstrumentId | None, Any]:
        try:
            iid = InstrumentId.from_str(instrument)
        except Exception:  # noqa: BLE001 - nom d'instrument mal formé
            return None, None
        return iid, self.cache.instrument(iid)

    def _bro_unknown(self, instrument: str) -> Verdict:
        verdict = refused("UNKNOWN_INSTRUMENT", f"instrument inconnu : {instrument} (plateforme exclue ?)")
        log.warning("ordre refusé (%s) : %s", verdict.code, verdict.reason)
        return verdict

    def watch(self, instrument: str) -> bool:
        """S'abonne aux cotations de l'instrument (`on_quote`). Rend False s'il est inconnu."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            log.warning(
                "instrument inconnu : %s (plateforme exclue ou nom erroné), pas d'abonnement", instrument
            )
            return False
        self.subscribe_quotes(iid)
        self._bro_instruments.add(str(iid))
        return True

    def every(self, seconds: float, name: str) -> None:
        """Appelle `on_timer(name)` toutes les `seconds` secondes."""
        self.clock.set_timer(
            f"user-{name}", dt.timedelta(seconds=seconds), callback=lambda _event: self.on_timer(name)
        )

    def _bro_market(self, instrument: str, side: str, amount: float, quote: bool = False) -> Verdict:
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        if amount is None or amount <= 0:
            verdict = refused("ORDER_SHAPE", f"quantité nulle ou négative : {amount}")
            log.warning("ordre refusé (%s) : %s", verdict.code, verdict.reason)
            return verdict
        if quote:
            precision = getattr(found.quote_currency, "precision", found.price_precision)
            quantity = Quantity.from_str(f"{amount:.{precision}f}")
        else:
            quantity = found.make_qty(amount)
        order_side = OrderSide.SELL if side == "SELL" else OrderSide.BUY
        order = self.order_factory.market(iid, order_side, quantity, quote_quantity=quote)
        return self.submit_order(order)

    def buy(self, instrument: str, qty: float) -> Verdict:
        """Achat au marché d'une quantité de base."""
        return self._bro_market(instrument, "BUY", qty)

    def sell(self, instrument: str, qty: float) -> Verdict:
        """Vente au marché d'une quantité de base."""
        return self._bro_market(instrument, "SELL", qty)

    def buy_quote(self, instrument: str, usd: float) -> Verdict:
        """Achat au marché pour un montant en monnaie de cotation (USD, USDC…)."""
        return self._bro_market(instrument, "BUY", usd, quote=True)

    def limit(self, instrument: str, side: str, qty: float, price: float) -> Verdict:
        """Ordre à cours limité (`side` : « BUY » ou « SELL »)."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        if qty is None or qty <= 0 or price is None or price <= 0:
            verdict = refused("ORDER_SHAPE", f"quantité ou prix invalide : {qty} @ {price}")
            log.warning("ordre refusé (%s) : %s", verdict.code, verdict.reason)
            return verdict
        order_side = OrderSide.SELL if _side(side) == "SELL" else OrderSide.BUY
        order = self.order_factory.limit(iid, order_side, found.make_qty(qty), found.make_price(price))
        return self.submit_order(order)

    def take(self, instrument: str, side: str, qty: float) -> Verdict:
        """Ordre exécutable tout de suite, dans la forme que la plateforme accepte : au marché si
        elle le permet, sinon à cours limité au prix opposé de la dernière cotation."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        side = _side(side)
        rules = rules_for(str(iid.venue))
        reference = self._bro_reference_price(str(iid), side)
        if "MARKET" in rules.order_types:
            if side == "BUY" and not rules.base_buys:
                if reference is None:
                    return self._bro_no_price(instrument)
                return self._bro_market(instrument, "BUY", qty * reference, quote=True)
            return self._bro_market(instrument, side, qty)
        if reference is None:
            return self._bro_no_price(instrument)
        return self.limit(instrument, side, qty, reference)

    def take_usd(self, instrument: str, usd: float) -> Verdict:
        """Achat exécutable tout de suite pour environ `usd` dollars."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        rules = rules_for(str(iid.venue))
        if "MARKET" in rules.order_types and rules.quote_buys:
            return self.buy_quote(instrument, usd)
        reference = self._bro_reference_price(str(iid), "BUY")
        if reference is None:
            return self._bro_no_price(instrument)
        return self.take(instrument, "BUY", usd / reference)

    def _bro_no_price(self, instrument: str) -> Verdict:
        verdict = refused("NO_USD_PRICE", f"aucune cotation reçue pour {instrument} (appelez watch)")
        log.warning("ordre refusé (%s) : %s", verdict.code, verdict.reason)
        return verdict

    # --- Le passage obligé de tout ordre ----------------------------------------------------------

    def submit_order(self, order: Any, position_id: Any = None, client_id: Any = None) -> Verdict:  # type: ignore[override]
        """Règles de la plateforme, puis RiskGuard, puis le marché. Rend le verdict."""
        if self._bro_stopping:
            log.debug("ordre ignoré : la stratégie s'arrête")
            return refused("STOPPING", "la stratégie s'arrête")
        iid = str(order.instrument_id)
        venue = str(order.instrument_id.venue)
        side = _side(order.side)
        order_type = str(order.order_type).upper().rsplit(".", 1)[-1]
        qty = _float(order.quantity) or 0.0
        is_quote = bool(order.is_quote_quantity)
        price = _float(getattr(order, "price", None)) if order_type != "MARKET" else None
        notional = self._bro_notional_usd(iid, side, qty, is_quote, price)
        reduce_only = bool(order.is_reduce_only)
        shape = OrderShape(
            order_type,
            side,
            quantity=None if is_quote else qty,
            quote_quantity=qty if is_quote else None,
            price=price,
            notional_usd=notional,
            reduce_only=reduce_only,
        )
        verdict = rules_for(venue).check(shape)
        if not verdict.ok:
            log.warning("ordre refusé (%s) : %s %s : %s", verdict.code, side, iid, verdict.reason)
            return verdict
        reduces = reduce_only or self._bro_reduces(iid, side, qty, is_quote)
        intent = OrderIntent(iid, side, notional, self.name or type(self).__name__, reduces)
        verdict = self._bro_guard.check(intent)
        if not verdict.ok:
            return verdict
        self._bro_instruments.add(iid)
        size = f"{order.quantity} {'(en monnaie de cotation)' if is_quote else ''}".strip()
        at = f" à {order.price}" if price is not None else ""
        value = f"{notional:.2f} USD" if notional is not None else "valeur inconnue"
        what = "ordre simulé" if self.mode == "paper" else "ordre envoyé"
        log.info("%s : %s %s %s %s%s (%s)", what, order_type, side, size, iid, at, value)
        super().submit_order(order, position_id=position_id, client_id=client_id)
        return ACCEPTED

    def _bro_reference_price(self, iid: str, side: str) -> float | None:
        quote = self._bro_quotes.get(iid)
        if quote is None:
            cached = self.cache.quote(InstrumentId.from_str(iid))
            if cached is None:
                return None
            quote = (_float(cached.bid_price) or 0.0, _float(cached.ask_price) or 0.0)
        bid, ask = quote
        return ask if side == "BUY" else bid

    def _bro_notional_usd(
        self, iid: str, side: str, qty: float, is_quote: bool, price: float | None
    ) -> float | None:
        _, found = self._bro_resolve(iid)
        if found is None or str(found.quote_currency) not in USD_LIKE:
            return None
        if is_quote:
            return qty
        reference = price if price is not None else self._bro_reference_price(iid, side)
        if not reference:
            return None
        multiplier = _float(getattr(found, "multiplier", 1)) or 1.0
        return qty * reference * multiplier

    def _bro_reduces(self, iid: str, side: str, qty: float, is_quote: bool) -> bool:
        if is_quote:
            return False
        held = self._bro_pnl.position(iid)
        if side == "SELL":
            return held > 0 and qty <= held + EPSILON
        return held < 0 and qty <= -held + EPSILON

    # --- Travail de BroTrading autour des crochets ------------------------------------------------

    def _bro_before_start(self) -> None:
        self.clock.set_timer(
            "bro-kill", dt.timedelta(seconds=KILL_POLL_SECS), callback=lambda _event: self._bro_poll_kill()
        )
        if self.services.hub is not None:
            self.clock.set_timer(
                "bro-drain", dt.timedelta(seconds=DRAIN_SECS), callback=lambda _event: self._bro_drain()
            )
        if self._bro_kill.engaged:
            self._bro_kill_applied = True
            log.critical(
                "kill switch posé (%s) : aucun nouvel ordre tant qu'il n'est pas retiré (brotrading unkill)",
                self._bro_kill.reason,
            )

    def _bro_before_stop(self) -> None:
        self._bro_stopping = True
        log.info(
            "bilan de la stratégie : PnL du jour %.2f USD (réalisé %.2f, latent %.2f)",
            *(
                round(value, 2) + 0.0
                for value in (self._bro_pnl.today(), self._bro_pnl.realized, self._bro_pnl.unrealized)
            ),
        )

    def _bro_before_quote(self, quote: Any) -> None:
        bid, ask = _float(quote.bid_price), _float(quote.ask_price)
        if bid is None or ask is None:
            return
        iid = str(quote.instrument_id)
        self._bro_quotes[iid] = (bid, ask)
        self._bro_pnl.mark(iid, (bid + ask) / 2)

    def _bro_before_filled(self, event: Any) -> None:
        side = _side(event.order_side)
        iid = str(event.instrument_id)
        commission = str(event.commission)
        parts = commission.split()
        fee_usd = _float(parts[0]) if len(parts) == 2 and parts[1] in USD_LIKE else 0.0
        self._bro_pnl.on_fill(
            iid, side, _float(event.last_qty) or 0.0, _float(event.last_px) or 0.0, fee_usd or 0.0
        )
        self._bro_instruments.add(iid)
        log.info(
            "ordre rempli : %s %s %s à %s (frais %s)", side, event.last_qty, iid, event.last_px, commission
        )

    def _bro_before_denied(self, event: Any) -> None:
        log.warning("ordre %s refusé par le moteur de risque : %s", event.client_order_id, event.reason)

    def _bro_before_rejected(self, event: Any) -> None:
        log.warning("ordre %s rejeté par la plateforme : %s", event.client_order_id, event.reason)

    def _bro_before_canceled(self, event: Any) -> None:
        log.info("ordre annulé : %s (%s)", event.client_order_id, event.instrument_id)

    def _bro_drain(self) -> None:
        hub = self.services.hub
        if hub is None or self._bro_suspended or self._bro_stopping:
            return
        for signal in hub.drain_signals():
            self.on_signal(signal)
        for result in hub.drain_research():
            self.on_research(result)

    # --- Kill switch et erreurs -------------------------------------------------------------------

    def _bro_poll_kill(self) -> None:
        try:
            engaged = self._bro_kill.engaged
            if engaged and not self._bro_kill_applied:
                self._bro_kill_applied = True
                self._bro_apply_kill()
            elif not engaged and self._bro_kill_applied:
                self._bro_kill_applied = False
                if self._bro_suspended:
                    log.warning("kill switch retiré, mais la stratégie reste suspendue jusqu'au redémarrage")
                else:
                    log.warning("kill switch retiré : les nouveaux ordres sont de nouveau permis")
        except Exception:
            log.exception("erreur interne de BroTrading pendant la surveillance du kill switch")

    def _bro_apply_kill(self) -> None:
        reason, flatten = self._bro_kill.reason, self._bro_kill.flatten
        log.critical("kill switch posé (%s) : aucun nouvel ordre, ordres ouverts annulés", reason)
        if flatten:
            log.warning("liquidation des positions demandée par le kill switch")
            self.market_exit()
        else:
            self._bro_cancel_all()

    def _bro_cancel_all(self) -> None:
        instruments = set(self._bro_instruments)
        for order in self.cache.orders_open():
            instruments.add(str(order.instrument_id))
        for instrument in instruments:
            self.cancel_all_orders(InstrumentId.from_str(instrument))

    def _bro_strategy_error(self, hook_name: str, exc: Exception) -> None:
        self._bro_errors += 1
        limit = self.services.risk.max_strategy_errors
        log.error(
            "erreur de stratégie dans %s (%d/%d) : %s: %s",
            hook_name,
            self._bro_errors,
            limit,
            type(exc).__name__,
            exc,
        )
        log.debug("trace de l'erreur :\n%s", "".join(traceback.format_exception(exc)))
        if self._bro_errors >= limit and not self._bro_suspended:
            self._bro_suspended = True
            reason = f"{self._bro_errors} erreurs de stratégie (dernière : {type(exc).__name__}: {exc})"
            self._bro_kill.engage(reason)
            self._bro_kill_applied = True
            log.critical("kill switch posé (%s) : stratégie suspendue, ordres ouverts annulés", reason)
            self._bro_cancel_all()


_wrap_hooks(BroStrategy)
