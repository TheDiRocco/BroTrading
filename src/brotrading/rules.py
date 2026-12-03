"""Règles de forme d'ordre par plateforme (D-017). Même verdict en papier et en live : pas de mode ici.

- Jupiter (swap) : ordre au marché ; achat exprimé en monnaie de cotation, vente en quantité de base.
- Jupiter Prediction : ordre au marché ; un achat engage au moins 5 USD.
- Kalshi : ordre à cours limité seulement, prix strictement entre 0 et 1 (USD par contrat), sur la
  grille du marché (`tick` : le plus petit pas de `price_ranges`, jamais arrondi en silence ; même
  refus en papier et en live, D-032 R6) ; position longue seulement par instrument (D-026) : pas de
  vente au-delà de la quantité tenue, pas d'achat du côté opposé d'une position tenue (Kalshi nette
  OUI et NON : l'achat fermerait l'autre côté).
- Polymarket (D-029) : ordre à cours limité seulement ; prix sur la grille de l'instrument
  (`price_increment`) dans [pas ; 1 − pas] ; achat d'au moins `min_order_size` parts ; achat immédiat
  (IOC ou FOK) d'au moins 1 pUSD ; position longue seulement par issue ; jamais `reduce_only` (refusé
  par Polymarket sur un ordre à cours limité). Tenir les deux issues d'un marché est permis.
- FAKE (simulation) : une quantité strictement positive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from brotrading.verdict import ACCEPTED, Verdict, refused

CODE = "ORDER_SHAPE"
JUPPRED_MIN_BUY_USD = 5.0
POLYMARKET_MIN_IMMEDIATE_BUY = 1.0  # pUSD
EPSILON = 1e-9


@dataclass(frozen=True)
class OrderShape:
    order_type: str
    side: str
    quantity: float | None = None
    quote_quantity: float | None = None
    price: float | None = None
    notional_usd: float | None = None
    reduce_only: bool = False
    held: float | None = None  # quantité tenue, moins les ventes en vol (plateformes « longues »)
    held_opposite: float | None = None  # tenu ou en achat du côté opposé du même marché
    time_in_force: str | None = None  # « GTC », « IOC », « FOK »… (ordres à cours limité)
    tick: float | None = None  # pas de prix de l'instrument
    min_size: float | None = None  # taille minimale d'un achat annoncée par la plateforme
    ask: float | None = None  # prix vendeur de la dernière cotation (achat « marchand » s'il est atteint)


def _positive(value: float | None) -> bool:
    """Nombre fini et strictement positif (NaN, l'infini, 0 et les négatifs ne le sont pas)."""
    if value is None or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and value > 0
    except TypeError:
        return False


def _has_size(shape: OrderShape) -> bool:
    """Chaque taille donnée est finie et positive, et il y en a au moins une."""
    sizes = [v for v in (shape.quantity, shape.quote_quantity, shape.notional_usd) if v is not None]
    return bool(sizes) and all(_positive(v) for v in sizes)


class VenueRules:
    """Règles communes : type d'ordre connu, sens connu, taille strictement positive."""

    venue = "?"
    order_types: tuple[str, ...] = ("MARKET", "LIMIT")
    quote_buys = False  # achat au marché exprimé en monnaie de cotation (`buy_quote`) permis
    base_buys = True  # achat au marché exprimé en quantité de base (`buy`) permis
    long_only = False  # position longue seulement par instrument (`held`, `held_opposite` exigés)
    reduce_only_sells = False  # vente immédiate marquée `reduce_only` (si la plateforme l'accepte)
    exact_prices = False  # prix jamais arrondi à la grille : un prix hors grille est refusé (`tick`)
    complementary = False  # NON = 1 − OUI, cotés sur le même carnet (prix de l'un tiré de l'autre)

    @staticmethod
    def opposite(instrument: str) -> str | None:
        """L'instrument du côté opposé du même marché (options binaires), ou None."""
        return None

    def check(self, shape: OrderShape) -> Verdict:
        order_type, side = shape.order_type.upper(), shape.side.upper()
        if side not in ("BUY", "SELL"):
            return refused(CODE, f"sens d'ordre inconnu : {shape.side}")
        if order_type not in self.order_types:
            allowed = " ou ".join(self.order_types)
            return refused(CODE, f"{self.venue} : ordre {order_type} non permis (permis : {allowed})")
        if not _has_size(shape):
            return refused(CODE, f"{self.venue} : quantité nulle, négative, infinie ou absente")
        if order_type == "LIMIT" and not _positive(shape.price):
            return refused(CODE, f"{self.venue} : ordre à cours limité sans prix positif et fini")
        if shape.price is not None and not _positive(shape.price):
            return refused(CODE, f"{self.venue} : prix invalide : {shape.price}")
        return self.venue_check(shape, order_type, side)

    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        return ACCEPTED


class _BinaryPriceRules(VenueRules):
    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        if shape.price is not None and not 0 < shape.price < 1:
            return refused(CODE, f"{self.venue} : prix {shape.price} hors de ]0 ; 1[ (USD par contrat)")
        return ACCEPTED


class FakeRules(VenueRules):
    venue = "FAKE"
    quote_buys = True


class JupiterRules(VenueRules):
    venue = "JUPITER"
    order_types = ("MARKET",)
    quote_buys = True
    base_buys = False

    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        if side == "BUY" and not _positive(shape.quote_quantity):
            return refused(CODE, "JUPITER : un achat s'exprime en monnaie de cotation (buy_quote)")
        if side == "SELL" and not _positive(shape.quantity):
            return refused(CODE, "JUPITER : une vente s'exprime en quantité de base (sell)")
        return ACCEPTED


class JupiterPredictRules(VenueRules):
    venue = "JUPPRED"
    order_types = ("MARKET",)
    quote_buys = True
    base_buys = False

    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        if side == "BUY":
            if shape.quantity is not None and shape.quote_quantity is None:
                return refused(CODE, "JUPPRED : un achat s'exprime en USD (take_usd ou buy_quote)")
            usd = shape.notional_usd if shape.notional_usd is not None else shape.quote_quantity
            if usd is None or usd < JUPPRED_MIN_BUY_USD:
                return refused(CODE, f"JUPPRED : un achat engage au moins {JUPPRED_MIN_BUY_USD:g} USD")
        elif not _positive(shape.quantity):
            return refused(CODE, "JUPPRED : une vente s'exprime en nombre de contrats")
        return ACCEPTED


def _sell_beyond_position(venue: str, shape: OrderShape, unit: str, held_word: str) -> Verdict:
    quantity = shape.quantity or 0.0
    if shape.held is not None and quantity > shape.held + EPSILON:
        return refused(
            CODE,
            f"{venue} : vente de {quantity:g} {unit}, {max(shape.held, 0.0):g} {held_word} "
            "(position longue seulement : pas de vente à découvert)",
        )
    return ACCEPTED


class KalshiRules(_BinaryPriceRules):
    venue = "KALSHI"
    order_types = ("LIMIT",)
    long_only = True
    reduce_only_sells = True
    exact_prices = True
    complementary = True

    @staticmethod
    def opposite(instrument: str) -> str | None:
        """`<ticker>-NO.KALSHI` pour `<ticker>-YES.KALSHI`, et inversement ; None sinon (m10 : le même
        analyseur que l'adaptateur)."""
        from brotrading.venues.kalshi.instruments import opposite

        return opposite(instrument)

    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        verdict = super().venue_check(shape, order_type, side)
        if not verdict.ok:
            return verdict
        price, tick = shape.price, shape.tick if _positive(shape.tick) else None
        if price is not None and tick is not None and abs(price / tick - round(price / tick)) > 1e-6:
            return refused(
                CODE, f"KALSHI : prix {price:g} hors de la grille de prix du marché (pas {tick:g})"
            )
        if side == "SELL":
            return _sell_beyond_position(self.venue, shape, "contrats", "tenus")
        if side == "BUY" and shape.held_opposite is not None and shape.held_opposite > EPSILON:
            return refused(
                CODE,
                f"KALSHI : achat refusé, le côté opposé de ce marché est tenu ({shape.held_opposite:g} "
                "contrats) ; vendez-le d'abord",
            )
        return ACCEPTED


class PolymarketRules(_BinaryPriceRules):
    venue = "POLYMARKET"
    order_types = ("LIMIT",)
    long_only = True
    exact_prices = True

    def venue_check(self, shape: OrderShape, order_type: str, side: str) -> Verdict:
        verdict = super().venue_check(shape, order_type, side)
        if not verdict.ok:
            return verdict
        if shape.reduce_only:
            return refused(CODE, "POLYMARKET : reduce_only refusé sur un ordre à cours limité")
        price = shape.price or 0.0
        tick = shape.tick if _positive(shape.tick) else None
        if tick is not None:
            if price < tick - EPSILON or price > 1 - tick + EPSILON:
                return refused(
                    CODE, f"POLYMARKET : prix {price:g} hors de [{tick:g} ; {1 - tick:g}] (pas {tick:g})"
                )
            steps = price / tick
            if abs(steps - round(steps)) > 1e-6:
                return refused(CODE, f"POLYMARKET : prix {price:g} hors de la grille (pas {tick:g})")
        quantity = shape.quantity or 0.0
        if side == "SELL":
            # Un reste plus petit que le minimum se vend : c'est Polymarket qui tranche (D-029).
            return _sell_beyond_position(self.venue, shape, "parts", "tenues")
        if _positive(shape.min_size) and quantity < (shape.min_size or 0.0) - EPSILON:
            return refused(
                CODE, f"POLYMARKET : achat de {quantity:g} parts, minimum {shape.min_size:g} pour ce marché"
            )
        immediate = str(shape.time_in_force or "").upper() in ("IOC", "FOK")
        # Achat « marchand » : son prix atteint le prix vendeur coté, quelle que soit sa durée (D-036, E).
        marketable = _positive(shape.ask) and price >= (shape.ask or 0.0) - EPSILON
        notional = quantity * price
        if (immediate or marketable) and notional < POLYMARKET_MIN_IMMEDIATE_BUY - EPSILON:
            kind = "immédiat (IOC ou FOK)" if immediate else "marchand (au prix vendeur ou au-dessus)"
            return refused(
                CODE,
                f"POLYMARKET : un achat {kind} engage au moins "
                f"{POLYMARKET_MIN_IMMEDIATE_BUY:g} pUSD ({notional:.4g} pUSD ici)",
            )
        return ACCEPTED


_RULES: dict[str, VenueRules] = {
    rules.venue: rules
    for rules in (FakeRules(), JupiterRules(), JupiterPredictRules(), KalshiRules(), PolymarketRules())
}
_DEFAULT = VenueRules()


def rules_for(venue: str) -> VenueRules:
    """Règles de la plateforme (`JUPITER`, `JUPPRED`, `KALSHI`, `POLYMARKET`, `FAKE`)."""
    return _RULES.get(str(venue).upper(), _DEFAULT)
