"""Indicateurs techniques, calculés par le bot aux formules de TradingView (Pine) : EMA et RMA amorcées par
une moyenne simple, RSI, ATR et ADX de Wilder, MACD 12/26/9, Bollinger 20/2, VWAP du jour UTC.

TradingView sert de référence pour les vérifier à la main (`brotrading validate`), jamais de source (U-D17).

Trop peu de bougies : `None`, jamais un chiffre inventé.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from brotrading.updown.prices import Candle


def _smooth(values: Sequence[float], n: int, alpha: float) -> list[float]:
    """Lissage exponentiel amorcé par la moyenne simple des `n` premières valeurs ; vide si trop court."""
    if len(values) < n:
        return []
    out = [sum(values[:n]) / n]
    for value in values[n:]:
        out.append(alpha * value + (1 - alpha) * out[-1])
    return out


def ema(values: Sequence[float], n: int) -> list[float]:
    return _smooth(values, n, 2 / (n + 1))


def rma(values: Sequence[float], n: int) -> list[float]:
    return _smooth(values, n, 1 / n)


def rsi(closes: Sequence[float], n: int = 14) -> float | None:
    moves = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    up, down = rma([max(m, 0.0) for m in moves], n), rma([max(-m, 0.0) for m in moves], n)
    if not up:
        return None
    total = up[-1] + down[-1]
    return 100 * up[-1] / total if total > 0 else 50.0


def _true_ranges(candles: Sequence[Candle]) -> list[float]:
    ranges = [candles[0].high - candles[0].low] if candles else []
    for before, c in zip(candles, candles[1:], strict=False):
        ranges.append(max(c.high - c.low, abs(c.high - before.close), abs(c.low - before.close)))
    return ranges


def atr(candles: Sequence[Candle], n: int = 14) -> float | None:
    smoothed = rma(_true_ranges(candles), n)
    return smoothed[-1] if smoothed else None


def macd(closes: Sequence[float]) -> tuple[float, float] | None:
    """(ligne, signal) du MACD 12/26/9."""
    fast, slow = ema(closes, 12), ema(closes, 26)
    line = [f - s for f, s in zip(fast[14:], slow, strict=False)]
    signal = ema(line, 9)
    return (line[-1], signal[-1]) if signal else None


def bollinger(closes: Sequence[float], n: int = 20, width: float = 2.0) -> tuple[float, float] | None:
    """(milieu, demi-largeur) des bandes de Bollinger."""
    if len(closes) < n:
        return None
    last = closes[-n:]
    mean = sum(last) / n
    return mean, width * math.sqrt(sum((x - mean) ** 2 for x in last) / n)


def adx(candles: Sequence[Candle], n: int = 14) -> tuple[float, float, float] | None:
    """(ADX, DI+, DI−)."""
    plus, minus = [0.0], [0.0]
    for before, c in zip(candles, candles[1:], strict=False):
        up, down = c.high - before.high, before.low - c.low
        plus.append(up if up > down and up > 0 else 0.0)
        minus.append(down if down > up and down > 0 else 0.0)
    ranges, plus, minus = rma(_true_ranges(candles), n), rma(plus, n), rma(minus, n)
    pairs = [
        (100 * p / r, 100 * m / r) if r > 0 else (0.0, 0.0)
        for r, p, m in zip(ranges, plus, minus, strict=False)
    ]
    smoothed = rma([100 * abs(p - m) / (p + m) if p + m > 0 else 0.0 for p, m in pairs], n)
    return (smoothed[-1], *pairs[-1]) if smoothed else None


def vwap(candles: Sequence[Candle]) -> float | None:
    """Prix moyen pondéré par le volume depuis minuit UTC."""
    if not candles:
        return None
    day = candles[-1].ts // 86_400
    rows = [c for c in candles if c.ts // 86_400 == day]
    volume = sum(c.volume for c in rows)
    return sum((c.high + c.low + c.close) / 3 * c.volume for c in rows) / volume if volume > 0 else None


def variance_per_sec(candles: Sequence[Candle], secs: int, count: int) -> float | None:
    """Variance par seconde des rendements des `count` dernières bougies de `secs` secondes."""
    rows = candles[-count - 1 :]
    if len(rows) < 2:
        return None
    moves = [math.log(b.close / a.close) for a, b in zip(rows, rows[1:], strict=False)]
    return sum(m * m for m in moves) / len(moves) / secs


def volume_ratio(closed: Sequence[Candle]) -> float | None:
    """Volume de la dernière bougie terminée, rapporté à la moyenne des 20 précédentes."""
    before = [c.volume for c in closed[-21:-1]]
    mean = sum(before) / len(before) if before else 0.0
    return round(closed[-1].volume / mean, 2) if mean > 0 else None


def summary(candles: Sequence[Candle]) -> dict[str, Any]:
    """Résumé d'une durée de bougie. Écarts en points de base (pb) : 1 pb = 0,01 %."""
    closes = [c.close for c in candles]
    price = closes[-1]

    def bp(level: float | None) -> float | None:
        return None if not level else round((price / level - 1) * 1e4, 1)

    def last(values: list[float]) -> float | None:
        return values[-1] if values else None

    strength, spread, bands, trend = rsi(closes), macd(closes), bollinger(closes), adx(candles)
    span = atr(candles)
    return {
        "RSI14": None if strength is None else round(strength, 1),
        "MACD_hist_pb": None if spread is None else round((spread[0] - spread[1]) / price * 1e4, 2),
        "vs_EMA20_pb": bp(last(ema(closes, 20))),
        "vs_EMA50_pb": bp(last(ema(closes, 50))),
        "BB_pos": None if not bands or bands[1] <= 0 else round((price - bands[0]) / bands[1], 2),
        "ATR14_pb": None if span is None else round(span / price * 1e4, 1),
        "ADX14": None if trend is None else round(trend[0], 1),
        "DI_plus": None if trend is None else round(trend[1], 1),
        "DI_moins": None if trend is None else round(trend[2], 1),
        "var_5_bougies_pb": bp(closes[-6]) if len(closes) > 5 else None,
    }
