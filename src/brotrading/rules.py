"""Règles de forme d'ordre par plateforme (D-017). Même verdict en papier et en live : pas de mode ici.

- Jupiter (swap) : ordre au marché ; achat exprimé en monnaie de cotation, vente en quantité de base.
- Jupiter Prediction : ordre au marché ; un achat engage au moins 5 USD.
- Kalshi : ordre à cours limité seulement, prix strictement entre 0 et 1 (USD par contrat).
- Polymarket : prix strictement entre 0 et 1.
- FAKE (simulation) : une quantité strictement positive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from brotrading.verdict import ACCEPTED, Verdict, refused

CODE = "ORDER_SHAPE"
JUPPRED_MIN_BUY_USD = 5.0


@dataclass(frozen=True)
class OrderShape:
    order_type: str
    side: str
    quantity: float | None = None
    quote_quantity: float | None = None
    price: float | None = None
    notional_usd: float | None = None
    reduce_only: bool = False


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


class KalshiRules(_BinaryPriceRules):
    venue = "KALSHI"
    order_types = ("LIMIT",)


class PolymarketRules(_BinaryPriceRules):
    venue = "POLYMARKET"


_RULES: dict[str, VenueRules] = {
    rules.venue: rules
    for rules in (FakeRules(), JupiterRules(), JupiterPredictRules(), KalshiRules(), PolymarketRules())
}
_DEFAULT = VenueRules()


def rules_for(venue: str) -> VenueRules:
    """Règles de la plateforme (`JUPITER`, `JUPPRED`, `KALSHI`, `POLYMARKET`, `FAKE`)."""
    return _RULES.get(str(venue).upper(), _DEFAULT)
