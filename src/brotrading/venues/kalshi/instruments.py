"""Instruments Kalshi : chaque ticker donne deux options binaires en USD (D-012, D-026).

`<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`, prix à 4 décimales (dollars par contrat) au pas du
marché : le plus petit pas de sa grille `price_ranges` (le centime sans grille), pour que la règle de
forme refuse en papier comme en live un prix hors grille (D-032, R6). Quantités au pas de 0,01
(contrats fractionnaires). Activation à `open_time`, échéance à `close_time` (fin du trading, pas
l'expiration du règlement).

Correspondance avec le carnet OUI de Kalshi : acheter OUI à p = `bid` p ; vendre OUI à p = `ask` p ;
acheter NON à q = `ask` 1 − q ; vendre NON à q = `bid` 1 − q.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from nautilus_trader.model import AssetClass, BinaryOption, Currency, InstrumentId, Price, Quantity, Symbol

VENUE = "KALSHI"
PRICE_PRECISION = 4
SIZE_PRECISION = 2
NANOS = 1_000_000_000
ONE = Decimal(1)
CENT = Decimal("0.01")


def instrument_id(ticker: str, is_yes: bool) -> str:
    return f"{ticker}-{'YES' if is_yes else 'NO'}.{VENUE}"


def opposite(instrument: str) -> str | None:
    """L'instrument de l'autre côté du même marché, ou None."""
    found = parse(instrument)
    return instrument_id(found[0], not found[1]) if found else None


def parse(instrument: str) -> tuple[str, bool] | None:
    """(ticker, côté OUI) d'un identifiant d'instrument, ou None s'il n'est pas de cette plateforme."""
    symbol, _, venue = str(instrument).rpartition(".")
    ticker, _, side = symbol.rpartition("-")
    if venue != VENUE or side not in ("YES", "NO") or not ticker:
        return None
    return ticker, side == "YES"


def dec(value: Any) -> Decimal | None:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return found if found.is_finite() else None


def price_str(value: Decimal) -> str:
    return f"{value.quantize(Decimal(1).scaleb(-PRICE_PRECISION)):f}"


def size_str(value: Decimal) -> str:
    return f"{value.quantize(Decimal(1).scaleb(-SIZE_PRECISION)):f}"


def _seconds(value: Any) -> int:
    if not value:
        return 0
    try:
        when = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return 0
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return max(int(when.timestamp()), 0)


def yes_price(is_yes: bool, price: Decimal) -> Decimal:
    """Prix OUI envoyé à Kalshi pour un prix de l'instrument (NON à q = OUI à 1 − q)."""
    return price if is_yes else ONE - price


def book_side(is_yes: bool, buying: bool) -> str:
    """`bid` ou `ask` du carnet OUI : acheter OUI ou vendre NON = `bid`."""
    return "bid" if is_yes == buying else "ask"


def grid_step(market: dict[str, Any]) -> Decimal:
    """Plus petit pas de la grille `price_ranges` du marché ; le centime sans grille lisible."""
    ranges = market.get("price_ranges")
    steps = []
    if isinstance(ranges, list):
        for item in ranges:
            step = dec(item.get("step")) if isinstance(item, dict) else None
            if step is not None and ONE > step > 0:
                steps.append(step)
    return min(steps) if steps else CENT


def on_grid(market: dict[str, Any], price: Decimal) -> tuple[bool, str]:
    """(prix OUI permis par `price_ranges` du marché, pas affiché). Sans grille : le centime."""
    if not ONE > price > 0:
        return False, "]0 ; 1["
    ranges = market.get("price_ranges")
    steps: list[str] = []
    if isinstance(ranges, list) and ranges:
        for item in ranges:
            if not isinstance(item, dict):
                continue
            start, end, step = dec(item.get("start")), dec(item.get("end")), dec(item.get("step"))
            if start is None or end is None or step is None or step <= 0:
                continue
            steps.append(f"{step.normalize():f}")
            if start <= price <= end and (price - start) % step == 0:
                return True, ""
        return False, " / ".join(dict.fromkeys(steps)) or "?"
    return (price % CENT == 0), f"{CENT}"


def build_instruments(market: dict[str, Any]) -> list[BinaryOption]:
    ticker = str(market["ticker"])
    title = str(market.get("title") or market.get("yes_sub_title") or ticker)[:200]
    activation = _seconds(market.get("open_time")) * NANOS
    expiration = _seconds(market.get("close_time")) * NANOS
    usd = Currency.from_str("USD")
    increment = Price.from_str(price_str(grid_step(market)))
    found = []
    for is_yes in (True, False):
        iid = instrument_id(ticker, is_yes)
        found.append(
            BinaryOption(
                instrument_id=InstrumentId.from_str(iid),
                raw_symbol=Symbol(iid.rsplit(".", 1)[0]),
                asset_class=AssetClass.ALTERNATIVE,
                currency=usd,
                activation_ns=activation,
                expiration_ns=expiration,
                price_precision=PRICE_PRECISION,
                size_precision=SIZE_PRECISION,
                price_increment=increment,
                size_increment=Quantity.from_str("0.01"),
                ts_event=0,
                ts_init=0,
                outcome="Yes" if is_yes else "No",
                description=title,
            )
        )
    return found
