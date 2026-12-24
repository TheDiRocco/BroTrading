"""Analyse technique calculée ici, sur les bougies publiques de Coinbase puis de Kraken (U-D11).

Le bot tourne sans TradingView (U-D17) : ceci remplace la bibliothèque tierce qui en lisait un accès non
officiel. `brotrading validate` compare ces valeurs à un graphique TradingView, à la main. Les indicateurs
courants gardent les noms qu'elle leur donnait (`RSI`, `EMA20`, `MACD.macd`…) ; Ichimoku, Hull, points pivots
et SAR ne sont pas calculés.

La note suit le principe publié par TradingView : chaque moyenne et chaque oscillateur vote +1, 0 ou −1, la
note est la moyenne des deux groupes, au-delà de 0,1 elle devient BUY ou SELL, au-delà de 0,5 STRONG. Les
votes ne sont pas exactement les mêmes : la note peut différer de celle affichée sur leur site.

Seules les paires en dollars sont servies : `SOLUSDT`, `SOLUSDC` et `SOLUSD` lisent toutes SOL contre USD.
`exchange` à `COINBASE` ou `KRAKEN` impose la source ; toute autre valeur essaie Coinbase, puis Kraken.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import time
from collections.abc import Callable, Iterable, Sequence
from typing import Any

import httpx

from brotrading import net
from brotrading.updown import indicators as calc
from brotrading.updown.prices import Candle, sane, skew_of

NOW: Callable[[], float] = time.time  # point d'injection des tests
PAGE = 300  # bougies par demande, le maximum de Coinbase
STALE_SECS = 1800.0  # une paire peu échangée n'a pas une bougie par minute
MAX_SKEW_SECS = 120.0  # écart toléré entre l'horloge du PC et celle de la bourse
MAX_BYTES = 4_000_000
MIN_CANDLES = 15  # en dessous, presque aucun indicateur n'existe
FLAT = 1e-9  # un écart plus petit, rapporté à son échelle, n'est que de l'arrondi
MAS = (10, 20, 30, 50, 100, 200)

# Intervalle : (durée lue à la bourse, demandes à Coinbase). Les autres durées sont composées.
PLAN = {
    "1m": (60, 1), "5m": (300, 1), "15m": (900, 1), "30m": (900, 2), "1h": (3600, 1), "2h": (3600, 2),
    "4h": (3600, 4), "1d": (86_400, 1), "1W": (86_400, 5), "1M": (86_400, 6),
}  # fmt: skip
SECS = {"30m": 1800, "2h": 7200, "4h": 14_400}
_PAIR = re.compile(r"([A-Z0-9]{1,12}?)[-/_]?USD[TC]?")


class SourceError(Exception):
    """Lecture impossible. `status` (429 ou 5xx) justifie une pause de toutes les lectures ; `fetch` ne le
    donne que si chaque bourse essayée est saturée ou en panne."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _coinbase(get: Callable[..., Any], asset: str, secs: int, pages: int, now: float) -> list[Candle]:
    asset = "BTC" if asset == "XBT" else asset
    found: list[Candle] = []
    end = now
    for _ in range(pages):
        start = (int(end) // secs - (PAGE - 1)) * secs
        bounds = {k: dt.datetime.fromtimestamp(v, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                  for k, v in (("start", start), ("end", end))}  # fmt: skip
        rows = get(
            f"https://api.exchange.coinbase.com/products/{asset}-USD/candles",
            {"granularity": str(secs), **bounds},
        )
        # Coinbase : [début, bas, haut, ouverture, clôture, volume].
        found += [Candle(int(t), *map(float, (o, h, lo, c, v))) for t, lo, h, o, c, v in rows]
        if not rows:
            break  # avant la cotation de la paire
        end = start - 1
    return found


def _kraken(get: Callable[..., Any], asset: str, secs: int, pages: int, now: float) -> list[Candle]:
    pair = f"{'XBT' if asset == 'BTC' else asset}USD"
    body = get("https://api.kraken.com/0/public/OHLC", {"pair": pair, "interval": str(secs // 60)})
    if body.get("error"):
        reason = str(body["error"])[:120]  # Kraken dit sa saturation avec un HTTP 200
        busy = any(word in reason for word in ("Too many requests", "Rate limit", "EService"))
        raise SourceError(reason, 429 if busy else None)
    rows = next(value for key, value in body["result"].items() if key != "last")
    return [Candle(int(t), *map(float, (o, h, lo, c, v))) for t, o, h, lo, c, _vwap, v, _count in rows]


SOURCES = {"COINBASE": _coinbase, "KRAKEN": _kraken}


def _bucket(ts: int, interval: str) -> int:
    """Début de la bougie de `interval` qui contient `ts` : semaine au lundi, mois du calendrier."""
    if interval == "1W":
        return ((ts // 86_400 + 3) // 7 * 7 - 3) * 86_400
    if interval == "1M":
        day = dt.datetime.fromtimestamp(ts, dt.UTC)
        return int(dt.datetime(day.year, day.month, 1, tzinfo=dt.UTC).timestamp())
    secs = SECS.get(interval, 1)
    return ts // secs * secs


def compose(candles: Iterable[Candle], interval: str) -> list[Candle]:
    """Bougies triées de `interval`, bougie en cours comprise ; la plus ancienne, souvent partielle, est ôtée
    quand elle est composée."""
    groups: dict[int, list[Candle]] = {}
    for c in sorted({c.ts: c for c in candles}.values(), key=lambda c: c.ts):
        groups.setdefault(_bucket(c.ts, interval), []).append(c)
    merged = [
        Candle(ts, g[0].open, max(c.high for c in g), min(c.low for c in g), g[-1].close,
               sum(c.volume for c in g))
        for ts, g in groups.items()
    ]  # fmt: skip
    composed = interval in SECS or interval in ("1W", "1M")
    return merged[1:] if composed and len(merged) > 1 else merged


def fetch(symbol: str, exchange: str, screener: str, interval: str, timeout: float) -> dict[str, Any]:
    """Lecture complète (`summary`, `indicators`) ; `SourceError` si aucune bourse ne peut la servir.
    `screener` est ignoré : seules les cryptos sont servies."""
    found = _PAIR.fullmatch(symbol.strip().upper())
    if found is None:
        raise SourceError(f"{symbol} : seules les paires en dollars sont servies (SOLUSDT, BTCUSD…)")
    asset = found[1]
    secs, pages = PLAN[interval]
    now = NOW()
    names = [exchange.upper()] if exchange.upper() in SOURCES else list(SOURCES)
    problems: list[str] = []
    overloads: list[int] = []
    for name in names:
        deadline = time.monotonic() + timeout / len(names)  # chaque bourse a sa part du délai

        def get(url: str, params: dict[str, str], deadline: float = deadline) -> Any:
            left = deadline - time.monotonic()
            if left <= 0:
                raise SourceError("délai dépassé")
            body = bytearray()
            with client.stream("GET", url, params=params, timeout=left) as response:
                status = response.status_code
                if status != 200:
                    raise SourceError(f"HTTP {status}", status if status == 429 or status >= 500 else None)
                if abs(skew := skew_of(response, now)) > MAX_SKEW_SECS:
                    raise SourceError(f"horloge du PC décalée de {-skew:+.0f} s : synchronisez l'heure")
                for chunk in response.iter_bytes():
                    body += chunk
                    if time.monotonic() > deadline:
                        raise SourceError("délai dépassé")
                    if len(body) > MAX_BYTES:
                        raise SourceError("réponse trop longue")
            return json.loads(body)

        try:
            with net.client(timeout=timeout) as client:
                rows = [c for c in SOURCES[name](get, asset, secs, pages, now) if sane(c) and c.ts <= now]
            if not rows:
                raise ValueError("aucune bougie")
            if now - max(c.ts for c in rows) > secs + STALE_SECS:
                raise ValueError("dernière bougie trop vieille")
            return analyse(compose(rows, interval))
        except (SourceError, ValueError) as exc:
            if status := getattr(exc, "status", None):
                overloads.append(status)
            problems.append(f"{name.capitalize()} : {exc}")
        except (httpx.HTTPError, ArithmeticError, AttributeError, LookupError, OSError, RecursionError,
                StopIteration, TypeError) as exc:  # fmt: skip
            problems.append(f"{name.capitalize()} : {type(exc).__name__}")
    everywhere = overloads[0] if len(overloads) == len(names) else None
    raise SourceError(f"{asset} contre dollar illisible ({' ; '.join(problems)})", everywhere)


def rating(score: float) -> str:
    """Note de −1 à 1 en clair, aux seuils de TradingView."""
    if abs(score) <= 0.1:
        return "NEUTRAL"
    side = "BUY" if score > 0 else "SELL"
    return f"STRONG_{side}" if abs(score) > 0.5 else side


def _sign(value: float, scale: float) -> int:
    """+1, 0 ou −1 ; 0 quand l'écart n'est qu'une erreur d'arrondi à l'échelle `scale`."""
    return 0 if abs(value) <= FLAT * scale else (1 if value > 0 else -1)


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _turn(now: float, before: float, low: float, high: float) -> int:
    """Oscillateur borné : achat s'il remonte depuis la zone basse, vente s'il retombe de la zone haute."""
    if now < low and now > before:
        return 1
    return -1 if now > high and now < before else 0


def _cci(rows: Sequence[Candle], n: int = 20) -> float:
    typical = [(c.high + c.low + c.close) / 3 for c in rows[-n:]]
    mean = _mean(typical)
    spread = _mean([abs(x - mean) for x in typical])
    return (typical[-1] - mean) / (0.015 * spread) if spread > FLAT * mean else 0.0


def _stochastic(rows: Sequence[Candle], n: int = 14) -> float:
    """Place de la clôture entre le plus bas et le plus haut des `n` bougies, de 0 à 100."""
    low, high = min(c.low for c in rows[-n:]), max(c.high for c in rows[-n:])
    return 100 * (rows[-1].close - low) / (high - low) if high > low else 50.0


def analyse(candles: Sequence[Candle]) -> dict[str, Any]:
    """Indicateurs et note. Un indicateur vaut `None`, et ne vote pas, s'il manque des bougies."""
    if len(candles) < MIN_CANDLES:
        raise ValueError(f"trop peu de bougies ({len(candles)}, il en faut {MIN_CANDLES})")
    closes = [c.close for c in candles]
    last, price = candles[-1], closes[-1]
    found: dict[str, float | None] = {
        "open": last.open, "high": last.high, "low": last.low, "close": price, "volume": last.volume,
        "change": (price / closes[-2] - 1) * 100 if len(closes) > 1 else None,
    }  # fmt: skip
    trend: list[int] = []
    for n in MAS:
        simple = _mean(closes[-n:]) if len(closes) >= n else None
        smooth = (calc.ema(closes, n) or [None])[-1]
        found[f"SMA{n}"], found[f"EMA{n}"] = simple, smooth
        trend += [_sign(price - level, price) for level in (simple, smooth) if level is not None]
    volume = sum(c.volume for c in candles[-20:])
    found["VWMA"] = None
    if len(candles) >= 20 and volume > 0:
        found["VWMA"] = sum(c.close * c.volume for c in candles[-20:]) / volume
        trend.append(_sign(price - found["VWMA"], price))

    momentum: list[int] = []
    found["RSI"], found["RSI[1]"] = calc.rsi(closes), calc.rsi(closes[:-1])
    if found["RSI"] is not None and found["RSI[1]"] is not None:
        momentum.append(_turn(found["RSI"], found["RSI[1]"], 30, 70))
    line = calc.macd(closes)
    found["MACD.macd"], found["MACD.signal"] = line or (None, None)
    if line:
        momentum.append(_sign(line[0] - line[1], price))
    direction = calc.adx(candles)
    found["ADX"], found["ADX+DI"], found["ADX-DI"] = direction or (None, None, None)
    if direction:
        momentum.append(_sign(direction[1] - direction[2], 100) if direction[0] > 20 else 0)
    bands = calc.bollinger(closes)
    found["BB.upper"], found["BB.lower"] = (sum(bands), bands[0] - bands[1]) if bands else (None, None)
    found["ATR"] = calc.atr(candles)
    names = ("CCI20", "CCI20[1]", "Mom", "Mom[1]", "Stoch.K", "Stoch.D", "W.R", "AO", "AO[1]")
    found.update(dict.fromkeys(names))
    if len(candles) >= 21:
        now, before = _cci(candles), _cci(candles[:-1])
        found["CCI20"], found["CCI20[1]"] = now, before
        momentum.append(_turn(now, before, -100, 100))
        now, before = price - closes[-11], closes[-2] - closes[-12]
        found["Mom"], found["Mom[1]"] = now, before
        momentum.append(_sign(now - before, price))
        raw = [_stochastic(candles[: len(candles) - back]) for back in range(5)]  # la plus récente d'abord
        smooth = [_mean(raw[k : k + 3]) for k in range(3)]
        found["Stoch.K"], found["Stoch.D"] = smooth[0], _mean(smooth)
        both = (smooth[0] < 20 and found["Stoch.D"] < 20) - (smooth[0] > 80 and found["Stoch.D"] > 80)
        momentum.append(both if _sign(smooth[0] - found["Stoch.D"], 100) == both else 0)
        found["W.R"] = raw[0] - 100
        momentum.append(_turn(raw[0], raw[1], 20, 80))
    if len(candles) >= 35:
        middle = [(c.high + c.low) / 2 for c in candles[-35:]]
        now, before = (_mean(rows[-5:]) - _mean(rows[-34:]) for rows in (middle, middle[:-1]))
        found["AO"], found["AO[1]"] = now, before
        side = _sign(now, price)
        momentum.append(side if side == _sign(now - before, price) else 0)

    groups = [_mean(votes) for votes in (trend, momentum) if votes]
    score = _mean(groups) if groups else 0.0
    found["Recommend.MA"] = _mean(trend) if trend else None
    found["Recommend.Other"] = _mean(momentum) if momentum else None
    found["Recommend.All"] = score
    votes = trend + momentum
    summary = {
        "RECOMMENDATION": rating(score) if votes else None,
        "BUY": votes.count(1), "SELL": votes.count(-1), "NEUTRAL": votes.count(0),
    }  # fmt: skip
    finite = {k: v if v is None or math.isfinite(v) else None for k, v in found.items()}
    return {"summary": summary, "indicators": finite}
