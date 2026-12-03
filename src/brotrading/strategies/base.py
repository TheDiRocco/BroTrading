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
- toute exception d'un crochet `on_*` est attrapée et comptée : à `risk.max_strategy_errors`, le
  kill switch est posé et la stratégie est suspendue.

L'encadrement vaut aussi pour un crochet hérité d'une classe utilitaire (mixin, O-064).

Chaque ordre passe par `submit_order` : règles de la plateforme, puis RiskGuard, puis le marché.
Les aides `buy`, `sell`, `buy_quote`, `limit`, `take` et `take_usd` rendent toujours un verdict
(`ok`, `code`, `reason`), même pour une taille impossible (O-070).

Un ordre « réduit l'exposition » (et passe le kill switch) s'il est couvert par la position tenue,
moins les ordres du même sens encore en vol (O-062). Le drapeau `reduce_only` n'y suffit pas (O-065).
"""

from __future__ import annotations

import datetime as dt
import functools
import inspect
import logging
import math
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal, InvalidOperation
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
REFUSAL_LOG_EVERY_SECS = 5.0
FLATTEN_CHUNK = 0.95  # part du plafond par ordre utilisée par chaque ordre de liquidation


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


# Travail de BroTrading fait juste avant le code de la stratégie, pour certains crochets.
_PRE_HOOKS: dict[str, str] = {
    "on_start": "_bro_before_start",
    "on_stop": "_bro_before_stop",
    "on_quote": "_bro_before_quote",
    "on_order_filled": "_bro_before_filled",
    "on_order_denied": "_bro_before_denied",
    "on_order_rejected": "_bro_before_rejected",
    "on_order_canceled": "_bro_before_canceled",
}
# Crochets du cycle de vie : le code de la stratégie y tourne même suspendue ou à l'arrêt.
_LIFECYCLE = frozenset({"on_stop", "on_dispose", "on_save", "on_load", "on_reset", "on_resume",
                        "on_degrade", "on_fault"})
# Tous les crochets encadrés : ceux de Nautilus (O-069) et ceux de BroTrading.
_HOOKS: tuple[str, ...] = tuple(sorted(
    {name for name in dir(Strategy) if name.startswith("on_")}
    | set(_PRE_HOOKS)
    | {"on_signal", "on_research", "on_timer"}
))


def _wrap(hook_name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    pre = _PRE_HOOKS.get(hook_name)
    always = hook_name in _LIFECYCLE

    @functools.wraps(fn)
    def hook(self: BroStrategy, *args: Any, **kwargs: Any) -> Any:
        active: set[str] = self._bro_active
        if hook_name in active:  # appel par super() : l'encadrement est déjà fait
            return fn(self, *args, **kwargs)
        active.add(hook_name)
        try:
            if pre is not None:
                try:
                    getattr(self, pre)(*args)
                except Exception:
                    log.exception("erreur interne de BroTrading avant %s", hook_name)
            if (self._bro_suspended or self._bro_stopping) and not always:
                return None
            try:
                return fn(self, *args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - une stratégie ne doit pas abattre le nœud
                self._bro_strategy_error(hook_name, exc)
                return None
        finally:
            active.discard(hook_name)

    hook._bro_wrapped = True  # type: ignore[attr-defined]
    return hook


def _wrap_hooks(cls: type) -> None:
    """Encadre chaque crochet tel que la classe le résout, mixins compris (O-064)."""
    for hook_name in _HOOKS:
        raw = inspect.getattr_static(cls, hook_name, None)
        if isinstance(raw, (staticmethod, classmethod)):
            continue
        fn = getattr(cls, hook_name, None)
        if inspect.isfunction(fn) and not getattr(fn, "_bro_wrapped", False):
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


def _finite_positive(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return False
    try:
        return math.isfinite(value) and value > 0
    except (TypeError, ValueError):
        return False


def _floor(value: float, precision: int) -> Decimal:
    """Arrondi vers zéro à `precision` décimales : on ne vend jamais plus que demandé."""
    quantum = Decimal(1).scaleb(-precision)
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_DOWN)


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
        self._bro_kill_applied = False  # le kill switch vu posé a été appliqué
        self._bro_flatten_applied = False  # sa demande de liquidation aussi (O-063)
        self._bro_flatten_wanted = False  # liquidation en cours, reprise à chaque tour de surveillance
        self._bro_quotes: dict[str, tuple[float, float]] = {}
        self._bro_instruments: set[str] = set()
        self._bro_refusals: dict[tuple[str, str], float] = {}
        self._bro_flatten_watched: set[str] = set()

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
        """Quantité détenue (négative si vendue à découvert), d'après les exécutions.

        En live, elle survit au redémarrage (registre gardé sur disque).
        """
        return self._bro_pnl.position(instrument)

    def pending(self, instrument: str, side: str) -> float:
        """Quantité de base encore en vol (envoyée, pas encore remplie ni close) dans ce sens."""
        try:
            iid = InstrumentId.from_str(instrument)
        except Exception:  # noqa: BLE001 - nom d'instrument mal formé : rien en vol
            return 0.0
        order_side = OrderSide.SELL if _side(side) == "SELL" else OrderSide.BUY
        total = 0.0
        for order in self.cache.orders(instrument_id=iid, side=order_side):
            if order.is_closed:
                continue
            leaves = _float(order.leaves_qty) or 0.0
            if order.is_quote_quantity:
                reference = self._bro_reference_price(instrument, _side(side))
                leaves = leaves / reference if reference else math.inf
            total += leaves
        return total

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

    def _bro_refuse(self, code: str, reason: str, instrument: str) -> Verdict:
        """Refus avant le RiskGuard. Le journal est espacé par (code, instrument), comme le RiskGuard."""
        verdict = refused(code, reason)
        key = (code, instrument)
        now = time.monotonic()
        last = self._bro_refusals.get(key)
        if last is None or now - last >= REFUSAL_LOG_EVERY_SECS:
            self._bro_refusals[key] = now
            log.warning("ordre refusé (%s) : %s", code, reason)
        else:
            log.debug("ordre refusé (%s) : %s", code, reason)
        return verdict

    def _bro_unknown(self, instrument: str) -> Verdict:
        return self._bro_refuse(
            "UNKNOWN_INSTRUMENT", f"instrument inconnu : {instrument} (plateforme exclue ?)", instrument
        )

    def _bro_shape(self, instrument: str, reason: str) -> Verdict:
        return self._bro_refuse("ORDER_SHAPE", reason, instrument)

    def _bro_quantity(self, instrument: str, found: Any, amount: Any, quote: bool) -> Quantity | Verdict:
        """Quantité Nautilus à la précision de l'instrument (ou de la monnaie de cotation), ou un refus."""
        if not _finite_positive(amount):
            return self._bro_shape(instrument, f"quantité invalide : {amount!r} (nombre fini et positif)")
        if quote:
            precision = getattr(found.quote_currency, "precision", found.price_precision)
        else:
            precision = found.size_precision
        try:
            value = _floor(float(amount), precision)
            if value <= 0:
                return self._bro_shape(
                    instrument, f"quantité {amount!r} trop petite : 0 à la précision {precision}"
                )
            return Quantity.from_str(str(value))
        except (ValueError, OverflowError, InvalidOperation) as exc:
            return self._bro_shape(instrument, f"quantité {amount!r} refusée : {exc}")

    def _bro_price(self, instrument: str, found: Any, price: Any) -> Any:
        if not _finite_positive(price):
            return self._bro_shape(instrument, f"prix invalide : {price!r} (nombre fini et positif)")
        try:
            made = found.make_price(float(price))
        except (ValueError, OverflowError) as exc:
            return self._bro_shape(instrument, f"prix {price!r} refusé : {exc}")
        if (_float(made) or 0.0) <= 0:
            return self._bro_shape(instrument, f"prix {price!r} trop petit pour la précision de l'instrument")
        return made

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

    def _bro_market(self, instrument: str, side: str, amount: Any, quote: bool = False) -> Verdict:
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        quantity = self._bro_quantity(instrument, found, amount, quote)
        if isinstance(quantity, Verdict):
            return quantity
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
        quantity = self._bro_quantity(instrument, found, qty, quote=False)
        if isinstance(quantity, Verdict):
            return quantity
        made = self._bro_price(instrument, found, price)
        if isinstance(made, Verdict):
            return made
        order_side = OrderSide.SELL if _side(side) == "SELL" else OrderSide.BUY
        order = self.order_factory.limit(iid, order_side, quantity, made)
        return self.submit_order(order)

    def take(self, instrument: str, side: str, qty: float) -> Verdict:
        """Ordre exécutable tout de suite, dans la forme que la plateforme accepte : au marché si
        elle le permet, sinon à cours limité au prix opposé de la dernière cotation."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        if not _finite_positive(qty):
            return self._bro_shape(instrument, f"quantité invalide : {qty!r} (nombre fini et positif)")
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
        if not _finite_positive(usd):
            return self._bro_shape(instrument, f"montant invalide : {usd!r} (nombre fini et positif)")
        rules = rules_for(str(iid.venue))
        if "MARKET" in rules.order_types and rules.quote_buys:
            return self.buy_quote(instrument, usd)
        reference = self._bro_reference_price(str(iid), "BUY")
        if reference is None:
            return self._bro_no_price(instrument)
        return self.take(instrument, "BUY", usd / reference)

    def _bro_no_price(self, instrument: str) -> Verdict:
        return self._bro_refuse(
            "NO_USD_PRICE", f"aucune cotation reçue pour {instrument} (appelez watch)", instrument
        )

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
        shape = OrderShape(
            order_type,
            side,
            quantity=None if is_quote else qty,
            quote_quantity=qty if is_quote else None,
            price=price,
            notional_usd=notional,
            reduce_only=bool(order.is_reduce_only),
        )
        verdict = rules_for(venue).check(shape)
        if not verdict.ok:
            return self._bro_refuse(verdict.code or "ORDER_SHAPE", f"{side} {iid} : {verdict.reason}", iid)
        # Le drapeau `reduce_only` n'est pas cru : seule la position tenue compte (O-065).
        reduces = self._bro_reduces(iid, side, qty, is_quote)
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
            try:
                cached = self.cache.quote(InstrumentId.from_str(iid))
            except Exception:  # noqa: BLE001 - instrument mal formé : pas de prix
                return None
            if cached is None:
                return None
            quote = (_float(cached.bid_price) or 0.0, _float(cached.ask_price) or 0.0)
        bid, ask = quote
        reference = ask if side == "BUY" else bid
        return reference if reference and reference > 0 else None

    def _bro_notional_usd(
        self, iid: str, side: str, qty: float, is_quote: bool, price: float | None
    ) -> float | None:
        """Valeur en USD de l'ordre, jamais sous-estimée (O-061).

        Un achat à cours limité vaut au plus son prix limite : il est rempli à ce prix ou moins cher.
        Une vente vaut au moins le prix acheteur du marché, car une vente « bradée » à cours limité
        est remplie à ce prix. Sans cotation, la valeur d'une vente est inconnue (NO_USD_PRICE).
        """
        _, found = self._bro_resolve(iid)
        if found is None or str(found.quote_currency) not in USD_LIKE:
            return None
        if is_quote:
            return qty
        market = self._bro_reference_price(iid, side)
        if side == "SELL":
            if market is None:
                return None
            reference = max(price, market) if price is not None else market
        else:
            reference = price if price is not None else market
        if not reference:
            return None
        multiplier = _float(getattr(found, "multiplier", 1)) or 1.0
        return qty * reference * multiplier

    def _bro_reduces(self, iid: str, side: str, qty: float, is_quote: bool) -> bool:
        """Vrai si la position tenue, moins les ordres du même sens en vol, couvre l'ordre (O-062)."""
        if is_quote:
            return False
        held = self._bro_pnl.position(iid)
        covered = held if side == "SELL" else -held
        available = covered - self.pending(iid, side)
        return available > EPSILON and qty <= available + EPSILON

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
            if self._bro_kill.flatten:
                self._bro_flatten_applied = True
                self._bro_start_flatten()

    def _bro_before_stop(self) -> None:
        self._bro_stopping = True
        self._bro_flatten_wanted = False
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
        self._bro_instruments.add(iid)
        log.info(
            "ordre rempli : %s %s %s à %s (frais %s)", side, event.last_qty, iid, event.last_px, commission
        )
        self._bro_pnl.on_fill(
            iid, side, _float(event.last_qty) or 0.0, _float(event.last_px) or 0.0, fee_usd or 0.0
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
            elif engaged and not self._bro_flatten_applied and self._bro_kill.flatten:
                # Kill déjà appliqué, puis reposé avec liquidation (O-063).
                self._bro_flatten_applied = True
                log.critical("kill switch : liquidation demandée (%s)", self._bro_kill.reason)
                self._bro_start_flatten()
            elif not engaged and self._bro_kill_applied:
                self._bro_kill_applied = False
                self._bro_flatten_applied = False
                self._bro_flatten_wanted = False
                if self._bro_suspended:
                    log.warning("kill switch retiré, mais la stratégie reste suspendue jusqu'au redémarrage")
                else:
                    log.warning("kill switch retiré : les nouveaux ordres sont de nouveau permis")
            if self._bro_flatten_wanted:
                self._bro_flatten_step()
        except Exception:
            log.exception("erreur interne de BroTrading pendant la surveillance du kill switch")

    def _bro_apply_kill(self) -> None:
        reason, flatten = self._bro_kill.reason, self._bro_kill.flatten
        log.critical("kill switch posé (%s) : aucun nouvel ordre, ordres ouverts annulés", reason)
        self._bro_cancel_all()
        if flatten:
            self._bro_flatten_applied = True
            self._bro_start_flatten()

    def _bro_start_flatten(self) -> None:
        log.warning("liquidation des positions demandée par le kill switch")
        self._bro_cancel_all()
        self._bro_flatten_wanted = True
        self._bro_flatten_step()

    def _bro_flatten_step(self) -> None:
        """Un tour de liquidation : chaque position tenue est soldée par un ordre qui la réduit.

        Repris à chaque tour de surveillance tant qu'il reste une position : un ordre trop gros pour
        le plafond est découpé, un instrument sans cotation est surveillé puis soldé au tour suivant.
        """
        remaining = False
        for iid, held in sorted(self._bro_pnl.positions().items()):
            if abs(held) <= EPSILON:
                continue
            _, found = self._bro_resolve(iid)
            if found is not None and _floor(abs(held), found.size_precision) <= 0:
                continue  # poussière sous le pas de l'instrument : rien à vendre
            remaining = True
            side = "SELL" if held > 0 else "BUY"
            left = abs(held) - self.pending(iid, side)
            if left <= EPSILON:
                continue
            reference = self._bro_reference_price(iid, side)
            if reference is None:
                if iid not in self._bro_flatten_watched:
                    self._bro_flatten_watched.add(iid)
                    self.watch(iid)
                continue
            cap = self.services.risk.max_order_usd * FLATTEN_CHUNK
            chunk = min(left, cap / reference)
            verdict = self.take(iid, side, chunk)
            if not verdict.ok:
                log.debug("liquidation de %s reportée : %s", iid, verdict.reason)
        if not remaining:
            self._bro_flatten_wanted = False
            log.warning("liquidation terminée : aucune position tenue")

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
            try:
                self._bro_kill.engage(reason)
            except OSError as error:
                log.critical("fichier KILL impossible à écrire (%s) : la stratégie est suspendue quand même",
                             error.strerror or error)
            self._bro_kill_applied = True
            log.critical("kill switch posé (%s) : stratégie suspendue, ordres ouverts annulés", reason)
            self._bro_cancel_all()


_wrap_hooks(BroStrategy)
