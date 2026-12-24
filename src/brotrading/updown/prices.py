"""Bougies et prix SOL et BTC lus aux bourses, sans clé : Coinbase d'abord, Kraken en secours.

Pourquoi pas TradingView : il sert à valider le bot, jamais à le faire tourner (U-D17), et ses conditions
excluent le trading automatisé (U-D04). Les indicateurs sont calculés ici aux mêmes formules
(`indicators.py`). Une lecture vient d'une seule source : comparer un prix Kraken à un prix à battre Coinbase
fausserait l'écart, qui se compte en points de base.

Coinbase garde en cache, plusieurs minutes, une demande de bougies sans bornes (mesuré : 250 s de retard) :
chaque demande porte donc `start` et `end`. Les bougies longues sont recomposées depuis les minutes closes :
la bougie en cours ne contient ainsi jamais rien d'inconnu, en direct comme au rejeu.

Tout est synchrone : la stratégie appelle `PriceFeed.fetch` depuis un thread, jamais depuis celui du nœud.
Une donnée vieille, trouée ou illisible lève `DataError` ; rien n'est deviné.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from brotrading import net

ASSETS = ("SOL", "BTC")
FRAMES = (60, 300, 900, 3600)  # durées des bougies, en secondes
KEEP = 300  # bougies gardées par durée (le maximum de Coinbase)
MAX_AGE_SECS = 130.0  # la dernière minute close peut dater d'une minute, plus le retard de publication
MAX_MISSING = 5  # minutes manquantes tolérées sur la dernière heure (Coinbase omet une minute sans échange)
MAX_TICKER_AGE_SECS = 30.0
MAX_SKEW_SECS = 5.0  # écart toléré entre l'horloge du PC et celle de la bourse
TIMEOUT_SECS = 4.0


class DataError(Exception):
    """Données de marché absentes, vieilles, trouées ou illisibles."""


@dataclass(frozen=True)
class Candle:
    ts: int  # début, en secondes Unix
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class MarketView:
    source: str
    at: float  # heure de la lecture, en secondes Unix
    candles: dict[tuple[str, int], tuple[Candle, ...]]
    price: dict[str, float]
    skew: float = 0.0  # heure de la bourse moins heure du PC, en secondes

    def strike(self, asset: str, start: int) -> float | None:
        """Prix à battre estimé : moyenne de la minute qui précède le tour (le vrai est la moyenne de 60 s de
        Chainlink, payante). None si cette minute n'est pas connue."""
        for candle in reversed(self.candles.get((asset, 60), ())):
            if candle.ts == start - 60:
                return (candle.open + candle.high + candle.low + candle.close) / 4
        return None


@dataclass(frozen=True)
class _Reading:
    frames: dict[int, list[Candle]]
    price: float
    skew: float


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def skew_of(response: httpx.Response, now: float) -> float:
    """Heure du serveur moins `now` ; 0 si l'en-tête manque. L'en-tête est à la seconde près."""
    try:
        return parsedate_to_datetime(response.headers["Date"]).timestamp() - now
    except (KeyError, ValueError, TypeError):
        return 0.0


def _coinbase(client: httpx.Client, asset: str, now: float) -> _Reading:
    base = f"https://api.exchange.coinbase.com/products/{asset}-USD"
    response = client.get(f"{base}/ticker")
    ticker, skew = _json(response), skew_of(response, now)
    age = now - dt.datetime.fromisoformat(ticker["time"]).timestamp()
    if age > MAX_TICKER_AGE_SECS:
        raise DataError(f"{asset} : dernier échange vieux de {age:.0f} s")
    frames = {}
    for secs in FRAMES:
        bounds = {"start": _iso(now - secs * (KEEP - 2)), "end": _iso(now)}
        rows = _json(client.get(f"{base}/candles", params={"granularity": str(secs), **bounds}))
        # Coinbase : [début, bas, haut, ouverture, clôture, volume], de la plus récente à la plus ancienne.
        frames[secs] = [
            Candle(int(t), float(o), float(h), float(lo), float(c), float(v)) for t, lo, h, o, c, v in rows
        ]
    return _Reading(frames, float(ticker["price"]), skew)


def _kraken(client: httpx.Client, asset: str, now: float) -> _Reading:
    base, pair = "https://api.kraken.com/0/public", f"{'XBT' if asset == 'BTC' else asset}USD"

    def read(path: str, **params: str) -> tuple[Any, httpx.Response]:
        response = client.get(f"{base}/{path}", params={"pair": pair, **params})
        body = _json(response)
        if body.get("error"):
            raise DataError(f"{asset} : {str(body['error'])[:120]}")
        return next(value for key, value in body["result"].items() if key != "last"), response

    ticker, response = read("Ticker")
    frames = {}
    for secs in FRAMES:
        rows, _ = read("OHLC", interval=str(secs // 60))
        frames[secs] = [
            Candle(int(t), float(o), float(h), float(lo), float(c), float(v))
            for t, o, h, lo, c, _vwap, v, _count in rows
        ]
    return _Reading(frames, float(ticker["c"][0]), skew_of(response, now))


def _json(response: httpx.Response) -> Any:
    if response.status_code != 200:
        raise DataError(f"HTTP {response.status_code}")
    return response.json()


SOURCES: tuple[tuple[str, Callable[..., Any]], ...] = (("coinbase", _coinbase), ("kraken", _kraken))


def closed_minutes(candles: Sequence[Candle], now: float) -> tuple[Candle, ...]:
    """Minutes valides et terminées à `now`, dans l'ordre."""
    found = {c.ts: c for c in candles if c.ts + 60 <= now and sane(c)}
    return tuple(found[ts] for ts in sorted(found))


def compose(minutes: Sequence[Candle], secs: int) -> list[Candle]:
    """Bougies de `secs` secondes faites de minutes ; la dernière peut être en cours."""
    groups: dict[int, list[Candle]] = {}
    for c in minutes:
        groups.setdefault(c.ts // secs * secs, []).append(c)
    return [
        Candle(
            ts,
            g[0].open,
            max(c.high for c in g),
            min(c.low for c in g),
            g[-1].close,
            sum(c.volume for c in g),
        )
        for ts, g in sorted(groups.items())
    ]


def assemble(frames: dict[int, Sequence[Candle]], now: float) -> dict[int, tuple[Candle, ...]]:
    """Les quatre durées, sans rien de postérieur à `now` : les bougies longues que les minutes couvrent sont
    recomposées, les plus anciennes gardées telles quelles."""
    minutes = closed_minutes(frames.get(60, ()), now)
    result = {60: minutes[-KEEP:]}
    for secs in FRAMES[1:]:
        own = compose(minutes, secs)
        if own and minutes[0].ts % secs:
            own = own[1:]  # première bougie incomplète : des minutes manquent au début
        first = own[0].ts if own else now
        older = {c.ts: c for c in frames.get(secs, ()) if c.ts + secs <= min(first, now) and sane(c)}
        result[secs] = tuple([*(older[ts] for ts in sorted(older)), *own])[-KEEP:]
    return result


def sane(c: Candle) -> bool:
    values = (c.open, c.high, c.low, c.close)
    return all(math.isfinite(v) and v > 0 for v in values) and c.low <= min(values) and c.high >= max(values)


def check(view: MarketView) -> None:
    """Lève `DataError` si la lecture est inutilisable : horloge fausse, vieille, trouée, prix absurde."""
    if abs(view.skew) > MAX_SKEW_SECS:
        raise DataError(f"horloge du PC décalée de {-view.skew:+.0f} s : synchronisez l'heure de Windows")
    for asset in ASSETS:
        minutes = view.candles.get((asset, 60), ())
        if not minutes:
            raise DataError(f"{asset} : aucune minute close")
        age = view.at - (minutes[-1].ts + 60)
        if age > MAX_AGE_SECS:
            raise DataError(f"{asset} : dernière minute vieille de {age:.0f} s")
        recent = sum(1 for c in minutes if c.ts > minutes[-1].ts - 3600)
        if recent < 60 - MAX_MISSING:
            raise DataError(f"{asset} : {60 - recent} minutes manquantes sur la dernière heure")
        price = view.price.get(asset, 0.0)
        if not math.isfinite(price) or abs(price / minutes[-1].close - 1) > 0.05:
            raise DataError(f"{asset} : prix {price} incohérent avec la dernière minute")


class PriceFeed:
    """Une lecture complète, prise en entier à la première source qui répond correctement."""

    def __init__(self, timeout: float = TIMEOUT_SECS) -> None:
        self._timeout = timeout

    def fetch(self, now: float) -> MarketView:
        problems = []
        for name, read in SOURCES:
            try:
                with net.client(timeout=self._timeout) as client:
                    found = {asset: read(client, asset, now) for asset in ASSETS}
                candles = {
                    (asset, secs): rows
                    for asset, reading in found.items()
                    for secs, rows in assemble(reading.frames, now).items()
                }
                prices = {asset: reading.price for asset, reading in found.items()}
                view = MarketView(name, now, candles, prices, found["SOL"].skew)
                check(view)
                return view
            except DataError as exc:
                problems.append(f"{name} : {exc}")
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, StopIteration) as exc:
                problems.append(f"{name} : {type(exc).__name__}")
        raise DataError(" ; ".join(problems))
