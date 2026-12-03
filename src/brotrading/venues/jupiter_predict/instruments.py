"""Instruments Jupiter Prediction : chaque `marketId` donne deux options binaires en USDC.

`<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED`, prix et tailles à 6 décimales (micro-USD,
micro-contrats, O-079). Les conversions vers les unités de l'API se font ici, en `Decimal`.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, Decimal
from typing import Any

from nautilus_trader.model import AssetClass, BinaryOption, InstrumentId, Price, Quantity, Symbol

from brotrading.venues.jupiter.instruments import Token, currency

VENUE = "JUPPRED"
PRECISION = 6
MICRO = Decimal(10) ** PRECISION
USDC = Token("USDC", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", 6)
NANOS = 1_000_000_000


def instrument_id(market_id: str, is_yes: bool) -> str:
    return f"{market_id}-{'YES' if is_yes else 'NO'}.{VENUE}"


def parse(instrument: str) -> tuple[str, bool] | None:
    """(`marketId`, côté OUI) d'un identifiant d'instrument, ou None s'il n'est pas de cette plateforme."""
    symbol, _, venue = str(instrument).rpartition(".")
    market_id, _, side = symbol.rpartition("-")
    if venue != VENUE or side not in ("YES", "NO") or not market_id:
        return None
    return market_id, side == "YES"


def to_micro(amount: Decimal | float | str) -> int:
    """Montant lisible → millionièmes, arrondi vers le bas (jamais plus que demandé)."""
    return int((Decimal(str(amount)) * MICRO).to_integral_value(rounding=ROUND_DOWN))


def from_micro(value: Any) -> Decimal:
    return Decimal(int(value)) / MICRO


def decimal_str(value: Decimal) -> str:
    return str(value.quantize(Decimal(1).scaleb(-PRECISION)))


def _seconds(value: Any) -> int:
    try:
        return max(int(float(value)), 0)
    except (TypeError, ValueError):
        return 0


def build_instruments(market: dict[str, Any]) -> list[BinaryOption]:
    market_id = str(market["marketId"])
    title = str(market.get("title") or market_id)[:200]
    activation = _seconds(market.get("openTime")) * NANOS
    expiration = _seconds(market.get("closeTime")) * NANOS
    usdc = currency(USDC)
    found = []
    for is_yes in (True, False):
        iid = instrument_id(market_id, is_yes)
        found.append(
            BinaryOption(
                instrument_id=InstrumentId.from_str(iid),
                raw_symbol=Symbol(iid.rsplit(".", 1)[0]),
                asset_class=AssetClass.ALTERNATIVE,
                currency=usdc,
                activation_ns=activation,
                expiration_ns=expiration,
                price_precision=PRECISION,
                size_precision=PRECISION,
                price_increment=Price.from_str("0.000001"),
                size_increment=Quantity.from_str("0.000001"),
                ts_event=0,
                ts_init=0,
                outcome="Yes" if is_yes else "No",
                description=title,
            )
        )
    return found
