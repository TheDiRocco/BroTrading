"""Classe de base des stratégies BroTrading, au-dessus de `nautilus_trader.trading.Strategy` (D-017).

Une stratégie maison hérite de `BroStrategy`, définit `name`, ses `Params`, et les crochets
Nautilus dont elle a besoin (`on_start`, `on_quote`, `on_order_filled`…), plus trois crochets
BroTrading : `on_signal(signal)` (alerte TradingView, en papier), `on_research(result)` (Firecrawl) et
`on_timer(name)` (minuterie posée par `every`).

Ce que BroTrading fait autour de ces crochets, sans que la stratégie ait à appeler `super()` :
- avant `on_start` : surveillance du kill switch (chaque seconde) et vidage des files d'entrée ;
- avant `on_quote` : dernier prix connu (valeur en USD des ordres, PnL latent) ;
- avant `on_order_filled`, `on_order_denied`, `on_order_rejected`, `on_order_canceled` : journal
  et registre du PnL ;
- toute exception d'un crochet `on_*` est attrapée et comptée : à `risk.max_strategy_errors`, le
  kill switch est posé et la stratégie est suspendue.

Une stratégie suspendue n'envoie plus aucun ordre, par les aides comme par `submit_order`, même depuis
une minuterie posée par `self.clock.set_timer` ou après `unkill` (D-040, m-6) : seule la liquidation
demandée par le kill switch (`kill --flatten`) passe encore.

L'encadrement vaut aussi pour un crochet hérité d'une classe utilitaire (mixin, O-064), et pour un
crochet rappelé pendant qu'il tourne encore (réentrance : l'annulation d'un ordre faite par BroTrading
rappelle `on_order_event`, O-105). Seul l'appel `super().on_x()` d'un crochet passe sans second cadre.

Une minuterie se pose avec `every(secondes, nom)` : son rappel passe par `on_timer`, encadré. Un rappel
posé directement avec `self.clock.set_timer` n'est pas encadré : une exception y échappe au compte
des erreurs de stratégie.

Formes de crochet non encadrées : un crochet décoré par un objet appelable (`functools.lru_cache`…),
un crochet affecté à la classe après sa création, et les filles d'une classe qui redéfinit
`__init_subclass__` sans appeler `super()`. Un crochet s'écrit donc en simple `def`, dans le corps
de la classe.

Chaque ordre passe par `submit_order` : règles de la plateforme, puis RiskGuard, puis le marché.
Les aides `buy`, `sell`, `buy_quote`, `limit`, `take` et `take_usd` rendent toujours un verdict
(`ok`, `code`, `reason`), même pour une taille impossible (O-070).

Un prix à cours limité plus fin que la précision de l'instrument est refusé, jamais arrondi (D-036, D) ;
le bruit de flottant d'un prix calculé (0,1 + 0,2 = 0,30000000000000004) n'en fait pas un prix plus fin :
le nombre de décimales est jugé sur le prix ramené à 12 décimales. Le prix d'une option NON tiré du carnet
OUI (Kalshi, 1 − p) est calculé en `Decimal` et ramené à la précision de l'instrument (D-040, M-1).

Un ordre « réduit l'exposition » (et passe le kill switch) s'il est couvert par la position tenue,
moins les ordres du même sens encore en vol (O-062). Le drapeau `reduce_only` n'y suffit pas (O-065).

La liquidation demandée par le kill switch renonce à un instrument après `FLATTEN_MAX_FAILURES` ordres
refusés (par BroTrading, le moteur de risque ou la plateforme) : un message CRITICAL le dit, la position
reste à solder à la main (O-097).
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
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, Decimal, InvalidOperation
from pathlib import Path
from typing import Any, ClassVar

from nautilus_trader.model import ClientOrderId, InstrumentId, OrderSide, Quantity, TimeInForce, Venue
from nautilus_trader.trading import Strategy
from pydantic import BaseModel, ConfigDict

from brotrading.config import RiskConfig
from brotrading.risk import BUSY_MARK, USD_LIKE, DailyPnl, KillSwitch, OrderIntent, RiskGuard
from brotrading.rules import OrderShape, rules_for
from brotrading.signals import SignalHub
from brotrading.signals.hub import printable
from brotrading.stopping import STOPPING
from brotrading.verdict import ACCEPTED, Verdict, refused

log = logging.getLogger("brotrading.strategy")

KILL_POLL_SECS = 1.0
DRAIN_SECS = 0.25
EPSILON = 1e-9
_TIFS = {"GTC": TimeInForce.GTC, "IOC": TimeInForce.IOC, "FOK": TimeInForce.FOK}
REFUSAL_LOG_EVERY_SECS = 5.0
FLATTEN_CHUNK = 0.95  # part du plafond par ordre utilisée par chaque ordre de liquidation
FLATTEN_MAX_FAILURES = 3  # ordres de liquidation refusés de suite avant d'abandonner un instrument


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
    # File propre à la stratégie, même créée à la main : `on_research` reçoit toujours ses résultats (m-19).
    hub: SignalHub | None = field(default_factory=SignalHub)
    wallet_addresses: dict[str, str] = field(default_factory=dict)
    data_dir: Path | None = None
    declared: tuple[str, ...] = ()  # instruments déclarés par les plateformes actives (config)
    ta: Any = None  # TaProvider : analyse technique (créée à la demande si absente)
    research: Any = None  # Research : recherche web (Firecrawl) ; résultats par `on_research`
    llm: Any = None  # brotrading.llm.Llm : modèle Claude dans Microsoft Foundry
    rounds: Any = None  # RoundBoard : tours « Up ou Down » suivis par Jupiter Prediction
    strategy_name: str = ""  # nom du registre (celui de `strategy:` dans la config), posé par le nœud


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
        active: list[tuple[str, Any]] = self._bro_active
        reentrant = any(entry is hook for _, entry in active)
        nested = bool(active) and active[-1][0] == hook_name
        active.append((hook_name, hook))
        try:
            if nested and not reentrant:  # super().on_x() : l'encadrement est déjà fait
                return fn(self, *args, **kwargs)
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
                error = exc
            # Hors du `except` : les annulations qui suivent ne s'enchaînent pas à cette exception (O-105).
            try:
                self._bro_strategy_error(hook_name, error)
            except Exception:
                log.exception("erreur interne de BroTrading après une erreur de %s", hook_name)
            return None
        finally:
            active.pop()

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
    """Arrondi vers zéro à `precision` décimales : on ne vend jamais plus que demandé.

    La valeur est d'abord ramenée à 12 décimales : 0,3 − 0,1 (0,19999999999999998) donne 0,200 et non
    0,199, qui laisserait une poussière invendable (O-107).
    """
    quantum = Decimal(1).scaleb(-precision)
    return Decimal(repr(round(value, 12))).quantize(quantum, rounding=ROUND_DOWN)


def _decimals(value: float) -> int:
    """Nombre de décimales d'un prix, jugé sur sa valeur ramenée à 12 décimales : le bruit de flottant
    (0,9299999999999999 pour 1 − 0,07) n'est pas une décimale de plus (D-040, M-1)."""
    exponent = Decimal(repr(round(value, 12))).normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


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
        self._bro_active: list[tuple[str, Any]] = []  # crochets en cours : (nom, cadre)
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
        self._bro_flatten_current: str | None = None  # instrument que la liquidation est en train de vendre
        self._bro_flatten_orders: dict[str, str] = {}  # ordre de liquidation -> instrument
        self._bro_flatten_failures: dict[str, int] = {}
        self._bro_flatten_abandoned: set[str] = set()
        self._bro_flatten_tried: dict[str, int] = {}  # instrument -> rang de sa dernière tentative
        self._bro_flatten_rank = 0

    @classmethod
    def check_start(cls, mode: str, params: Any, config: Any, base: Path) -> str | None:
        """Raison de refuser le lancement, avant toute connexion ; None : la stratégie peut partir."""
        return None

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

    @property
    def ta(self) -> Any:
        """Analyse technique : `self.ta.latest("SOLUSDT")` rend une `TaReading` sans attendre."""
        if self.services.ta is None:
            from brotrading.signals.ta import TaProvider

            self.services.ta = TaProvider()
        return self.services.ta

    @property
    def research(self) -> Any:
        """Recherche web : `self.research.search("…")` ou `.scrape(url)` rendent un identifiant tout de
        suite ; le résultat arrive dans `on_research(result)`."""
        if self.services.research is None:
            from brotrading.config import ResearchConfig
            from brotrading.research import Research
            from brotrading.research.firecrawl import FirecrawlProvider

            if self.services.hub is None:
                raise RuntimeError(
                    "recherche indisponible : services créés sans file (`BroServices(hub=None)`), "
                    "aucun résultat ne pourrait arriver dans `on_research`"
                )
            cfg = ResearchConfig()
            provider = FirecrawlProvider(cfg.firecrawl_url, timeout_secs=cfg.timeout_secs)
            self.services.research = Research(provider, self.services.hub, max_parallel=cfg.max_parallel)
        return self.services.research

    def _bro_signal_for_me(self, signal: Any) -> bool:
        """Un signal qui vise une autre stratégie (`strategy`) n'est pas livré (D-033). La stratégie qui
        tourne répond au nom du registre (celui de `strategy:` dans la config) et à son attribut `name`."""
        target = signal.get("strategy") if isinstance(signal, dict) else None
        mine = {self.services.strategy_name, self.name} - {""} or {type(self).__name__}
        if target is None or str(target) in mine:
            return True
        log.info("alerte TradingView ignorée : destinée à la stratégie %s", printable(target))
        return False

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
        """Signal reçu (webhook TradingView, en papier seulement). Appelé par la minuterie de BroTrading,
        jamais par Nautilus."""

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
        precision = int(found.price_precision)
        if _decimals(float(price)) > precision:
            # Jamais arrondi en silence (D-036, D) : un prix plus fin que l'instrument est refusé.
            # Le bruit de flottant d'un prix calculé n'en est pas un (D-040, M-1).
            return self._bro_shape(
                instrument,
                f"prix {price!r} hors de la grille : {precision} décimale(s) au plus pour {instrument}",
            )
        try:
            if rules_for(str(found.id.venue)).exact_prices:
                # Jamais arrondi à la grille en silence : les règles refusent un prix hors grille (D-029).
                from nautilus_trader.model import Price

                made = Price(float(price), found.price_precision)
            else:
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

    def _bro_market(
        self, instrument: str, side: str, amount: Any, quote: bool = False, tags: list[str] | None = None
    ) -> Verdict:
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        quantity = self._bro_quantity(instrument, found, amount, quote)
        if isinstance(quantity, Verdict):
            return quantity
        order_side = OrderSide.SELL if side == "SELL" else OrderSide.BUY
        order = self.order_factory.market(iid, order_side, quantity, quote_quantity=quote, tags=tags)
        return self.submit_order(order)

    def buy(self, instrument: str, qty: float) -> Verdict:
        """Achat au marché d'une quantité de base."""
        return self._bro_market(instrument, "BUY", qty)

    def sell(self, instrument: str, qty: float) -> Verdict:
        """Vente au marché d'une quantité de base."""
        return self._bro_market(instrument, "SELL", qty)

    def buy_quote(
        self,
        instrument: str,
        usd: float,
        max_price: float | None = None,
        expires: float | None = None,
        max_fee: float | None = None,
    ) -> Verdict:
        """Achat au marché pour un montant en monnaie de cotation (USD, USDC…).

        `max_price` : refusé si le prix demandé le dépasse. `expires` (secondes Unix) : rien ne part après.
        `max_fee` : frais totaux permis, en USD. Jupiter Prediction contrôle les trois avant de signer, puis
        l'échéance avant chaque envoi (U-O04).
        """
        if max_price is not None:
            ask = self._bro_reference_price(instrument, "BUY")
            if ask is None:
                return self._bro_no_price(instrument)
            if ask > max_price + EPSILON:
                why = f"prix demandé {ask:g} > maximum {max_price:g}"
                return self._bro_refuse("MAX_PRICE", why, instrument)
        limits = {"max_price": max_price, "expires": expires, "max_fee": max_fee}
        tags = [f"{name}={value!r}" for name, value in limits.items() if value is not None]
        return self._bro_market(instrument, "BUY", usd, quote=True, tags=tags or None)

    def limit(self, instrument: str, side: str, qty: float, price: float, tif: str = "GTC") -> Verdict:
        """Ordre à cours limité (`side` : « BUY » ou « SELL »).

        `tif` : « GTC » (défaut : l'ordre reste au repos jusqu'à son exécution ou son annulation),
        « IOC » (exécuté tout de suite, le reste annulé) ou « FOK » (tout ou rien).
        """
        time_in_force = _TIFS.get(str(tif).upper())
        if time_in_force is None:
            return self._bro_shape(instrument, f"durée {tif!r} inconnue (GTC, IOC ou FOK)")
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
        # Vente immédiate marquée `reduce_only` là où la plateforme l'accepte : elle ne peut pas
        # retourner la position (Kalshi, en IOC seulement, D-026). Polymarket le refuse (D-029).
        reduce_only = (
            order_side == OrderSide.SELL
            and time_in_force == TimeInForce.IOC
            and rules_for(str(iid.venue)).reduce_only_sells
        )
        order = self.order_factory.limit(
            iid, order_side, quantity, made, time_in_force=time_in_force, reduce_only=reduce_only
        )
        return self.submit_order(order)

    def take(self, instrument: str, side: str, qty: float) -> Verdict:
        """Ordre exécutable tout de suite, dans la forme que la plateforme accepte : au marché si
        elle le permet, sinon à cours limité IOC au prix opposé de la dernière cotation (le reste
        non exécuté est annulé, jamais laissé au repos)."""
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
        # Jamais au repos : non exécuté tout de suite, il est annulé (N12, D-026).
        return self.limit(instrument, side, qty, reference, tif="IOC")

    def take_usd(
        self,
        instrument: str,
        usd: float,
        max_price: float | None = None,
        expires: float | None = None,
        max_fee: float | None = None,
    ) -> Verdict:
        """Achat exécutable tout de suite pour environ `usd` dollars. `max_price`, `expires` et `max_fee` :
        voir `buy_quote` ; sur une plateforme à cours limité, ils sont refusés."""
        iid, found = self._bro_resolve(instrument)
        if found is None:
            return self._bro_unknown(instrument)
        if not _finite_positive(usd):
            return self._bro_shape(instrument, f"montant invalide : {usd!r} (nombre fini et positif)")
        rules = rules_for(str(iid.venue))
        if "MARKET" in rules.order_types and rules.quote_buys:
            return self.buy_quote(instrument, usd, max_price, expires, max_fee)
        if any(limit is not None for limit in (max_price, expires, max_fee)):
            return self._bro_shape(instrument, "max_price, expires et max_fee : pas pris en charge ici")
        reference = self._bro_reference_price(str(iid), "BUY")
        if reference is None:
            return self._bro_no_price(instrument)
        return self.take(instrument, "BUY", usd / reference)

    def cancel_order(self, order: Any, client_id: Any = None, params: Any = None) -> None:  # type: ignore[override]
        """Annule un ordre ouvert : l'ordre lui-même, son `client_order_id` ou ce texte. Toujours permis."""
        coid = getattr(order, "client_order_id", order)
        if isinstance(coid, str):
            coid = ClientOrderId(coid)
        super().cancel_order(coid, client_id=client_id, params=params)

    def modify_order(self, *args: Any, **kwargs: Any) -> Verdict:  # type: ignore[override]
        """Refusé (D-036, A) : une modification ne passerait ni par les règles, ni par les limites de
        risque, ni par le kill switch, et sur Polymarket elle signe un nouvel ordre."""
        return self._bro_refuse(
            "ORDER_SHAPE",
            "modification d'ordre refusée : annulez l'ordre (`cancel_order`) puis passez-en un nouveau "
            "(BroTrading contrôle chaque ordre)",
            "modify_order",
        )

    def modify_orders(self, *args: Any, **kwargs: Any) -> Verdict:  # type: ignore[override]
        """Refusé (D-036, A), comme `modify_order`."""
        return self._bro_refuse(
            "ORDER_SHAPE",
            "modification d'ordres refusée : annulez les ordres puis passez-en de nouveaux "
            "(BroTrading contrôle chaque ordre)",
            "modify_orders",
        )

    def submit_order_list(self, *args: Any, **kwargs: Any) -> Verdict:  # type: ignore[override]
        """Refusé (D-036, A) : une liste d'ordres ne passerait pas par les contrôles de chaque ordre."""
        return self._bro_refuse(
            "ORDER_SHAPE", "liste d'ordres refusée : passez les ordres un par un", "submit_order_list"
        )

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
        if self._bro_suspended and self._bro_flatten_current != iid:
            # Suspendue : plus aucun ordre de la stratégie, quel que soit le chemin (minuterie non
            # encadrée, `unkill`, fichier KILL impossible à écrire). Seule la liquidation passe (D-040, m-6).
            return self._bro_refuse(
                "SUSPENDED",
                f"{_side(order.side)} {iid} : stratégie suspendue après {self._bro_errors} erreur(s), "
                "aucun ordre jusqu'au redémarrage",
                iid,
            )
        venue = str(order.instrument_id.venue)
        side = _side(order.side)
        order_type = str(order.order_type).upper().rsplit(".", 1)[-1]
        qty = _float(order.quantity) or 0.0
        is_quote = bool(order.is_quote_quantity)
        price = _float(getattr(order, "price", None)) if order_type != "MARKET" else None
        notional = self._bro_notional_usd(iid, side, qty, is_quote, price)
        tick, min_size = self._bro_instrument_limits(iid)
        shape = OrderShape(
            order_type,
            side,
            quantity=None if is_quote else qty,
            quote_quantity=qty if is_quote else None,
            price=price,
            notional_usd=notional,
            reduce_only=bool(order.is_reduce_only),
            time_in_force=str(order.time_in_force).upper().rsplit(".", 1)[-1],
            tick=tick,
            min_size=min_size,
            ask=(self._bro_quotes.get(iid) or (None, None))[1],
            **self._bro_holdings(iid, venue),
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
        if self._bro_flatten_current == iid:
            self._bro_flatten_orders[str(order.client_order_id)] = iid
        size = f"{order.quantity} {'(en monnaie de cotation)' if is_quote else ''}".strip()
        at = f" à {order.price}" if price is not None else ""
        value = f"{notional:.2f} USD" if notional is not None else "valeur inconnue"
        what = "ordre simulé" if self.mode == "paper" else "ordre envoyé"
        log.info("%s : %s %s %s %s%s (%s)", what, order_type, side, size, iid, at, value)
        super().submit_order(order, position_id=position_id, client_id=client_id)
        return ACCEPTED

    def _bro_instrument_limits(self, iid: str) -> tuple[float | None, float | None]:
        """(pas de prix, taille minimale d'un achat) de l'instrument, tirés du cache (Polymarket :
        `price_increment` et `info.min_order_size`, relus à chaque ordre : le pas change, D-029)."""
        _, found = self._bro_resolve(iid)
        if found is None:
            return None, None
        tick = _float(getattr(found, "price_increment", None))
        info = getattr(found, "info", None)
        min_size = _float(info.get("min_order_size")) if isinstance(info, dict) else None
        return tick, min_size

    def _bro_holdings(self, iid: str, venue: str) -> dict[str, float]:
        """Positions tenues pour les règles d'une plateforme « longue » (D-026) : tenu moins les ventes
        en vol, et tenu ou en achat du côté opposé du même marché."""
        rules = rules_for(venue)
        if not rules.long_only:
            return {}
        held = self._bro_pnl.position(iid) - self.pending(iid, "SELL")
        other = rules.opposite(iid)
        opposite = self._bro_pnl.position(other) + self.pending(other, "BUY") if other else 0.0
        return {"held": held, "held_opposite": opposite}

    def _bro_quote(self, iid: str) -> tuple[float, float] | None:
        quote = self._bro_quotes.get(iid)
        if quote is not None:
            return quote
        try:
            cached = self.cache.quote(InstrumentId.from_str(iid))
        except Exception:  # noqa: BLE001 - instrument mal formé : pas de prix
            return None
        if cached is None:
            return None
        return (_float(cached.bid_price) or 0.0, _float(cached.ask_price) or 0.0)

    def _bro_reference_price(self, iid: str, side: str) -> float | None:
        quote = self._bro_quote(iid) or self._bro_mirror_quote(iid)
        if quote is None:
            return None
        bid, ask = quote
        reference = ask if side == "BUY" else bid
        return reference if reference and reference > 0 else None

    def _bro_mirror_quote(self, iid: str) -> tuple[float, float] | None:
        """Option binaire cotée sur le carnet de l'autre côté (Kalshi) : NON = 1 − OUI.

        Calculé en `Decimal`, puis ramené à la précision de l'instrument (vers le bas pour le prix acheteur,
        vers le haut pour le prix vendeur) : c'est un prix de marché, jamais un bruit de flottant
        (1 − 0,07 = 0,9299999999999999 en flottant) que la grille refuserait (D-040, M-1).
        """
        rules = rules_for(iid.rpartition(".")[2])
        other = rules.opposite(iid) if rules.complementary else None
        mirror = self._bro_quote(other) if other else None
        if mirror is None or not all(0 < value < 1 for value in mirror):
            return None
        _, found = self._bro_resolve(iid)
        precision = int(found.price_precision) if found is not None else 12
        quantum = Decimal(1).scaleb(-precision)
        mirror_bid, mirror_ask = (Decimal(repr(round(value, 12))) for value in mirror)
        bid = (1 - mirror_ask).quantize(quantum, rounding=ROUND_FLOOR)
        ask = (1 - mirror_bid).quantize(quantum, rounding=ROUND_CEILING)
        return float(bid), float(ask)

    def _bro_notional_usd(
        self, iid: str, side: str, qty: float, is_quote: bool, price: float | None
    ) -> float | None:
        """Valeur en USD de l'ordre, jamais sous-estimée (O-061).

        Un achat à cours limité vaut au plus son prix limite : il est rempli à ce prix ou moins cher.
        Une vente vaut au moins le prix acheteur du marché, car une vente « bradée » à cours limité
        est remplie à ce prix. Sans cotation, la valeur d'une vente est inconnue (NO_USD_PRICE).
        """
        _, found = self._bro_resolve(iid)
        if found is None or str(found.quote_currency).upper() not in USD_LIKE:  # pUSD (Polymarket)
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
        self._bro_check_declared()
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
                "kill switch posé (%s) : achats refusés tant qu'il n'est pas retiré (brotrading unkill) ; "
                "les ventes qui réduisent une position restent permises",
                self._bro_kill.reason,
            )
            if self._bro_kill.flatten:
                self._bro_flatten_applied = True
                self._bro_start_flatten()

    def _bro_check_declared(self) -> None:
        """Instrument déclaré dans la config, absent après la connexion (marché fermé, identifiant
        faux) : signalé, et les autres tournent (O-130)."""
        for instrument in self.services.declared:
            _, found = self._bro_resolve(instrument)
            if found is None:
                log.warning(
                    "instrument déclaré introuvable : %s (marché fermé, identifiant faux ou plateforme "
                    "injoignable) ; rien n'y sera tradé, les autres instruments tournent",
                    instrument,
                )

    def _bro_before_stop(self) -> None:
        self._bro_stopping = True
        STOPPING.set()
        self._bro_flatten_wanted = False
        self._bro_cancel_own_at_stop()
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
        fee_usd = _float(parts[0]) if len(parts) == 2 and parts[1].upper() in USD_LIKE else 0.0
        self._bro_instruments.add(iid)
        self._bro_flatten_failures.pop(iid, None)
        log.info(
            "ordre rempli : %s %s %s à %s (frais %s)", side, event.last_qty, iid, event.last_px, commission
        )
        self._bro_pnl.on_fill(
            iid, side, _float(event.last_qty) or 0.0, _float(event.last_px) or 0.0, fee_usd or 0.0
        )

    def _bro_before_denied(self, event: Any) -> None:
        log.warning("ordre %s refusé par le moteur de risque : %s", event.client_order_id, event.reason)
        self._bro_flatten_refused(str(event.client_order_id), str(event.reason))

    def _bro_before_rejected(self, event: Any) -> None:
        log.warning("ordre %s rejeté par la plateforme : %s", event.client_order_id, event.reason)
        if BUSY_MARK in str(event.reason):
            # Plateforme occupée par un autre ordre, rien n'a été envoyé : la liquidation réessaie au
            # tour suivant, sans compter ce rejet comme un échec (D-027, M1).
            self._bro_flatten_orders.pop(str(event.client_order_id), None)
            return
        self._bro_flatten_refused(str(event.client_order_id), str(event.reason))

    def _bro_before_canceled(self, event: Any) -> None:
        log.info("ordre annulé : %s (%s)", event.client_order_id, event.instrument_id)
        iid = self._bro_flatten_orders.pop(str(event.client_order_id), None)
        if iid is not None and self._bro_filled(event.client_order_id) <= EPSILON:
            # Un IOC de liquidation annulé sans aucun fill : pas de contrepartie, compté comme un échec
            # de l'instrument (D-032, M3) ; un fill partiel a déjà remis le compte à zéro.
            self._bro_flatten_failed(iid, "ordre de liquidation annulé sans aucun fill (pas de contrepartie)")

    def _bro_filled(self, client_order_id: Any) -> float:
        try:
            order = self.cache.order(client_order_id)
        except Exception:  # noqa: BLE001 - ordre absent du cache : rien de rempli connu
            return 0.0
        return (_float(getattr(order, "filled_qty", None)) or 0.0) if order is not None else 0.0

    def _bro_drain(self) -> None:
        hub = self.services.hub
        if hub is None or self._bro_suspended or self._bro_stopping:
            return
        for signal in hub.drain_signals():
            if self._bro_signal_for_me(signal):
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
                    log.warning("kill switch retiré : les achats sont de nouveau permis")
            if self._bro_flatten_wanted:
                self._bro_flatten_step()
        except Exception:
            log.exception("erreur interne de BroTrading pendant la surveillance du kill switch")

    def _bro_apply_kill(self) -> None:
        reason, flatten = self._bro_kill.reason, self._bro_kill.flatten
        log.critical(
            "kill switch posé (%s) : achats refusés, ordres ouverts annulés ; les ventes qui réduisent une "
            "position restent permises",
            reason,
        )
        self._bro_cancel_all()
        if flatten:
            self._bro_flatten_applied = True
            self._bro_start_flatten()

    def _bro_start_flatten(self) -> None:
        log.warning("liquidation des positions demandée par le kill switch")
        self._bro_flatten_orders.clear()
        self._bro_flatten_failures.clear()
        self._bro_flatten_abandoned.clear()
        self._bro_flatten_tried.clear()
        self._bro_cancel_all()
        self._bro_flatten_wanted = True
        self._bro_flatten_step()

    def _bro_flatten_step(self) -> None:
        """Un tour de liquidation : chaque position tenue est soldée par un ordre qui la réduit.

        Repris à chaque tour de surveillance tant qu'il reste une position : un ordre trop gros pour
        le plafond est découpé, un instrument sans cotation est surveillé puis soldé au tour suivant.
        Une plateforme qui a déjà un ordre ouvert ou en vol n'en reçoit pas d'autre : les adaptateurs
        live n'en traitent qu'un à la fois (D-027, M1). Les instruments tournent : celui tenté le moins
        récemment passe d'abord, pour qu'une position sans contrepartie ne bloque pas les autres de sa
        plateforme (D-032, M3). Après `FLATTEN_MAX_FAILURES` échecs de suite (refus, rejet, ou IOC annulé
        sans fill), l'instrument est abandonné (CRITICAL, O-097) et sa plateforme libérée.
        """
        remaining = False
        busy = self._bro_flatten_busy_venues()
        tried = self._bro_flatten_tried
        rotation = sorted(self._bro_pnl.positions().items(), key=lambda kv: (tried.get(kv[0], -1), kv[0]))
        for iid, held in rotation:
            if abs(held) <= EPSILON or iid in self._bro_flatten_abandoned:
                continue
            _, found = self._bro_resolve(iid)
            if found is not None and _floor(abs(held), found.size_precision) <= 0:
                continue  # poussière sous le pas de l'instrument : rien à vendre
            remaining = True
            venue = iid.rsplit(".", 1)[-1]
            if venue in busy:
                continue  # un ordre à la fois par plateforme : la tranche part au tour suivant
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
            self._bro_flatten_rank += 1
            self._bro_flatten_tried[iid] = self._bro_flatten_rank
            self._bro_flatten_current = iid
            try:
                verdict = self.take(iid, side, chunk)
            finally:
                self._bro_flatten_current = None
            if verdict.ok:
                busy.add(venue)
            else:
                log.debug("liquidation de %s reportée : %s", iid, verdict.reason)
                self._bro_flatten_failed(iid, f"{verdict.code} : {verdict.reason}")
        if not remaining and self._bro_flatten_wanted:
            self._bro_flatten_wanted = False
            if self._bro_flatten_abandoned:
                log.critical(
                    "liquidation arrêtée : positions à solder à la main sur %s",
                    ", ".join(sorted(self._bro_flatten_abandoned)),
                )
            else:
                log.warning("liquidation terminée : aucune position tenue")

    def _bro_flatten_busy_venues(self) -> set[str]:
        """Plateformes qui ont un ordre ni rempli, ni rejeté, ni annulé (toutes stratégies confondues)."""
        try:
            return {str(order.instrument_id.venue) for order in self.cache.orders() if not order.is_closed}
        except Exception:  # noqa: BLE001 - cache illisible : aucune plateforme réputée occupée
            log.exception("lecture des ordres en cours impossible")
            return set()

    def _bro_flatten_refused(self, client_order_id: str, reason: str) -> None:
        """Un ordre refusé ou rejeté : compté s'il venait de la liquidation."""
        iid = self._bro_flatten_orders.pop(client_order_id, None)
        if iid is not None:
            self._bro_flatten_failed(iid, reason)

    def _bro_flatten_failed(self, iid: str, reason: str) -> None:
        if not self._bro_flatten_wanted or iid in self._bro_flatten_abandoned:
            return
        failures = self._bro_flatten_failures.get(iid, 0) + 1
        self._bro_flatten_failures[iid] = failures
        if failures >= FLATTEN_MAX_FAILURES:
            self._bro_flatten_abandoned.add(iid)
            log.critical(
                "liquidation impossible sur %s : %d échecs de suite (dernier : %s) ; "
                "position %s à solder à la main",
                iid, failures, reason, self._bro_pnl.position(iid),
            )

    def _bro_cancel_own_at_stop(self) -> None:
        """À l'arrêt, les ordres ouverts de la stratégie sont annulés sur toutes les plateformes, avant
        l'arrêt du nœud : aucun ordre GTC laissé au repos sans surveillance (D-036, B). Les ordres en vol
        (soumis, pas encore acceptés par la plateforme) le sont aussi : leur accusé peut arriver après
        l'arrêt, l'ordre resterait alors au repos (D-040, m-7)."""
        me = str(self.strategy_id)
        mine: dict[str, Any] = {}
        try:
            for order in (*(self.cache.orders_open() or ()), *(self.cache.orders_inflight() or ())):
                if str(order.strategy_id) == me:
                    mine.setdefault(str(order.client_order_id), order)
        except Exception:
            log.exception("lecture des ordres ouverts impossible à l'arrêt")
            return
        if not mine:
            return
        log.info("arrêt : annulation de %d ordre(s) ouvert(s) ou en vol", len(mine))
        for order in mine.values():
            try:
                self.cancel_order(order)
            except Exception:
                log.exception("annulation de l'ordre %s impossible à l'arrêt", order.client_order_id)

    def _bro_cancel_all(self) -> None:
        instruments = set(self._bro_instruments)
        try:
            for order in self.cache.orders_open():
                instruments.add(str(order.instrument_id))
        except Exception:
            log.exception("lecture des ordres ouverts impossible")
        for instrument in sorted(instruments):
            try:
                # Toute stratégie : un ordre retrouvé au démarrage (EXTERNAL) est annulé aussi (D-036, C).
                self.cancel_all_orders(InstrumentId.from_str(instrument), strategy_only=False)
            except Exception:
                log.exception("annulation des ordres de %s impossible", instrument)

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
            log.critical(
                "kill switch posé (%s) : stratégie suspendue jusqu'au redémarrage (plus aucun ordre de sa "
                "part), ordres ouverts annulés ; la liquidation (`kill --flatten`) reste possible",
                reason,
            )
            self._bro_cancel_all()


_wrap_hooks(BroStrategy)
