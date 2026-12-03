"""Analyse technique TradingView (`tradingview-ta`), lue sans jamais faire attendre la stratégie
(O-020, D-033).

`TaProvider.latest(symbol)` rend tout de suite la dernière lecture connue :
- fraîche (moins de `ttl_secs`) : rendue telle quelle ;
- sinon un rafraîchissement part dans un pool de 2 threads, un seul à la fois par (bourse, symbole,
  intervalle), et `latest` rend la lecture précédente, même périmée, ou « en attente » ;
- une lecture en échec rend « indisponible » avec sa raison, et n'est retentée qu'après `ttl_secs` ;
- une lecture en cours depuis plus de `timeout_secs` + 1 s rend « indisponible » (« délai dépassé ») ;
  si elle aboutit plus tard, son résultat est pris.

Un WARN est écrit au passage à « indisponible », une fois par passage ; un INFO au retour à « ok ».

`FETCH` est le point d'injection du module, lu à chaque lecture : `None` appelle
`tradingview_ta.TA_Handler(...).get_analysis()` avec un délai explicite (celui de la bibliothèque vaut
`None`, F-042) ; sinon un appelable `(symbol, exchange, screener, interval, timeout) -> dict`
qui rend au moins `summary` et `indicators`.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from brotrading.pool import DaemonPool
from brotrading.signals.hub import printable

log = logging.getLogger("brotrading.ta")

INTERVALS: tuple[str, ...] = ("1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1W", "1M")
OK, PENDING, UNAVAILABLE = "ok", "en attente", "indisponible"
OVERDUE_GRACE_SECS = 1.0
WORKERS = 2

FETCH: Callable[[str, str, str, str, float], dict[str, Any]] | None = None


class TaError(Exception):
    """Lecture d'analyse technique impossible."""


@dataclass(frozen=True)
class TaReading:
    symbol: str
    interval: str
    status: str
    recommendation: str | None = None
    summary: dict[str, Any] = field(default_factory=dict)
    indicators: dict[str, Any] = field(default_factory=dict)
    at: datetime | None = None
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == OK


def _tradingview_ta(
    symbol: str, exchange: str, screener: str, interval: str, timeout: float
) -> dict[str, Any]:
    import tradingview_ta

    handler = tradingview_ta.TA_Handler(
        symbol=symbol, exchange=exchange, screener=screener, interval=interval, timeout=timeout
    )
    analysis = handler.get_analysis()
    if analysis is None:
        raise TaError(f"aucune analyse pour {exchange}:{symbol} (symbole ou bourse inconnus ?)")
    return {
        "summary": dict(getattr(analysis, "summary", None) or {}),
        "indicators": dict(getattr(analysis, "indicators", None) or {}),
        "oscillators": dict(getattr(analysis, "oscillators", None) or {}),
        "moving_averages": dict(getattr(analysis, "moving_averages", None) or {}),
    }


@dataclass
class _Entry:
    last: TaReading | None = None  # dernier résultat (ok ou erreur)
    next_at: float = 0.0  # instant (monotone) où une nouvelle lecture est due
    running: bool = False
    started: float = 0.0
    overdue: bool = False  # la lecture en cours a dépassé le délai
    unavailable: bool = False  # état annoncé au journal (WARN une fois par passage)


class TaProvider:
    """Analyse technique TradingView, mise en cache, lue dans des threads de fond."""

    def __init__(
        self,
        exchange: str = "BINANCE",
        screener: str = "crypto",
        interval: str = "1h",
        timeout_secs: float = 5.0,
        ttl_secs: float = 60.0,
    ) -> None:
        if interval not in INTERVALS:
            raise ValueError(f"intervalle inconnu : {interval} (permis : {', '.join(INTERVALS)})")
        if timeout_secs <= 0:
            raise ValueError("timeout_secs doit être positif")
        self.exchange = exchange
        self.screener = screener
        self.interval = interval
        self.timeout_secs = float(timeout_secs)
        self.ttl_secs = float(ttl_secs)
        self._entries: dict[tuple[str, str, str], _Entry] = {}
        self._lock = threading.Lock()
        self._pool = DaemonPool(WORKERS, "brotrading-ta")

    @classmethod
    def from_config(cls, cfg: Any) -> TaProvider:
        return cls(
            exchange=cfg.exchange, screener=cfg.screener, interval=cfg.interval,
            timeout_secs=cfg.timeout_secs, ttl_secs=cfg.ttl_secs,
        )

    def __repr__(self) -> str:
        return (
            f"TaProvider(exchange={self.exchange!r}, screener={self.screener!r}, "
            f"interval={self.interval!r})"
        )

    def close(self) -> None:
        self._pool.close()

    def latest(self, symbol: str, interval: str | None = None) -> TaReading:
        """Dernière lecture connue de `symbol` (« BOURSE:SYMBOLE » pour une autre bourse). N'attend jamais."""
        exchange, _, name = symbol.rpartition(":")
        exchange = exchange or self.exchange
        interval = interval or self.interval
        if interval not in INTERVALS:
            return TaReading(name, interval, UNAVAILABLE, reason=f"intervalle inconnu : {interval}")
        key = (exchange, name, interval)
        now = time.monotonic()
        with self._lock:
            entry = self._entries.setdefault(key, _Entry())
            if not entry.running and now >= entry.next_at and not self._pool.closed:
                entry.running, entry.started, entry.overdue = True, now, False
                if not self._pool.submit(lambda: self._refresh(key)):
                    entry.running = False
            late = now - entry.started > self.timeout_secs + OVERDUE_GRACE_SECS
            if entry.running and not entry.overdue and late:
                entry.overdue = True
                self._announce(entry, key, self._overdue_reason())
            if entry.running and entry.overdue:
                return TaReading(name, interval, UNAVAILABLE, reason=self._overdue_reason())
            if entry.last is not None:
                return entry.last
            return TaReading(name, interval, PENDING)

    def _overdue_reason(self) -> str:
        return f"délai dépassé ({self.timeout_secs:g} s)"

    # --- Thread de fond ---------------------------------------------------------------------------

    def _refresh(self, key: tuple[str, str, str]) -> None:
        exchange, name, interval = key
        fetch = FETCH or _tradingview_ta
        try:
            data = fetch(name, exchange, self.screener, interval, self.timeout_secs)
            if not isinstance(data, dict):
                raise TaError(f"réponse inattendue : {type(data).__name__}")
            summary = dict(data.get("summary") or {})
            reading = TaReading(
                symbol=name, interval=interval, status=OK,
                recommendation=summary.get("RECOMMENDATION"),
                summary=summary,
                indicators=dict(data.get("indicators") or {}),
                at=datetime.now(UTC),
            )
        except Exception as exc:  # noqa: BLE001 - toute erreur de la source rend « indisponible »
            reason = printable(f"{type(exc).__name__}: {exc}", 200)
            reading = TaReading(name, interval, UNAVAILABLE, at=datetime.now(UTC), reason=reason)
        with self._lock:
            entry = self._entries.setdefault(key, _Entry())
            entry.last = reading
            entry.running = False
            entry.overdue = False
            entry.next_at = time.monotonic() + self.ttl_secs
            if reading.status == OK:
                if entry.unavailable:
                    entry.unavailable = False
                    log.info(
                        "analyse TradingView de nouveau disponible : %s:%s (%s)", exchange, name, interval
                    )
            else:
                self._announce(entry, key, reading.reason or "erreur")

    @staticmethod
    def _announce(entry: _Entry, key: tuple[str, str, str], reason: str) -> None:
        if entry.unavailable:
            return
        entry.unavailable = True
        exchange, name, interval = key
        log.warning("analyse TradingView indisponible : %s:%s (%s) : %s", exchange, name, interval, reason)
