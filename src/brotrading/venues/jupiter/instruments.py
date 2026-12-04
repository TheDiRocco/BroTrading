"""Instruments Jupiter : une paire déclarée `BASE/QUOTE` devient `BASE/QUOTE.JUPITER` (CurrencyPair).

Les montants envoyés à Jupiter sont en plus petites unités on-chain (O-051) : ils se calculent
avec les décimales déclarées du jeton, en `Decimal`, jamais avec la précision des devises de
Nautilus (8 pour SOL et USDC, quand la chaîne en a 9 et 6). La quantité de l'instrument a la
précision des décimales de la base : un fill se compte au lamport près.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from nautilus_trader.model import Currency, CurrencyPair, CurrencyType, InstrumentId, Price, Quantity, Symbol

from brotrading.config import JupiterVenue

VENUE = "JUPITER"
MAX_PRECISION = 16
PRICE_EXTRA_DIGITS = 4


@dataclass(frozen=True)
class Token:
    symbol: str
    mint: str
    decimals: int

    def to_units(self, amount: Decimal | float | str) -> int:
        """Montant lisible → plus petites unités, arrondi vers le bas (jamais plus que demandé)."""
        value = Decimal(str(amount)) * (Decimal(10) ** self.decimals)
        return int(value.to_integral_value(rounding=ROUND_DOWN))

    def from_units(self, units: int | str) -> Decimal:
        return Decimal(int(units)) / (Decimal(10) ** self.decimals)


@dataclass(frozen=True)
class Pair:
    base: Token
    quote: Token

    @property
    def symbol(self) -> str:
        return f"{self.base.symbol}/{self.quote.symbol}"

    @property
    def instrument_id(self) -> str:
        return f"{self.symbol}.{VENUE}"

    @property
    def size_precision(self) -> int:
        return min(self.base.decimals, MAX_PRECISION)

    @property
    def price_precision(self) -> int:
        return min(self.quote.decimals + PRICE_EXTRA_DIGITS, MAX_PRECISION)


def tokens(cfg: JupiterVenue) -> dict[str, Token]:
    from brotrading.config import JUPITER_BUILTIN_TOKENS

    found = {
        symbol: Token(symbol, mint, decimals) for symbol, (mint, decimals) in JUPITER_BUILTIN_TOKENS.items()
    }
    for symbol, declared in cfg.tokens.items():
        found[symbol] = Token(symbol, declared.mint, declared.decimals)
    return found


def pairs(cfg: JupiterVenue) -> list[Pair]:
    known = tokens(cfg)
    result = []
    for name in cfg.pairs:
        base, quote = name.split("/")
        result.append(Pair(known[base], known[quote]))
    return result


def currency(token: Token) -> Currency:
    """Devise Nautilus du jeton, à la précision de ses décimales on-chain (O-051).

    Nautilus connaît SOL et USDC avec 8 décimales ; on les réenregistre avec 9 et 6, sinon une
    quantité au lamport près est refusée par le moteur de risque (QUANTITY_CONVERSION_FAILED).
    """
    precision = min(token.decimals, MAX_PRECISION)
    current = Currency.from_str(token.symbol)
    if current.precision != precision:
        Currency.register(Currency(token.symbol, precision, 0, token.symbol, CurrencyType.CRYPTO), True)
    return Currency.from_str(token.symbol)


def _increment(precision: int) -> str:
    return "1" if precision == 0 else "0." + "0" * (precision - 1) + "1"


def build_instrument(pair: Pair) -> CurrencyPair:
    return CurrencyPair(
        instrument_id=InstrumentId.from_str(pair.instrument_id),
        raw_symbol=Symbol(pair.symbol),
        base_currency=currency(pair.base),
        quote_currency=currency(pair.quote),
        price_precision=pair.price_precision,
        size_precision=pair.size_precision,
        price_increment=Price.from_str(_increment(pair.price_precision)),
        size_increment=Quantity.from_str(_increment(pair.size_precision)),
        ts_event=0,
        ts_init=0,
    )


def build_instruments(cfg: JupiterVenue) -> list[CurrencyPair]:
    return [build_instrument(pair) for pair in pairs(cfg)]
