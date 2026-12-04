"""Analyse technique TradingView (`tradingview-ta`), lue sans jamais faire attendre la stratégie
(O-020, D-033, D-037).

`TaProvider.latest(symbol)` rend tout de suite la dernière lecture connue :
- fraîche (moins de `ttl_secs`) : rendue telle quelle ;
- sinon un rafraîchissement part dans un pool de 2 threads, un seul à la fois par (bourse, symbole,
  intervalle), et `latest` rend la lecture précédente, même périmée, ou « en attente » ;
- une lecture en échec rend « indisponible » avec sa raison, et n'est retentée qu'après `ttl_secs` ;
- une lecture en cours depuis plus de `timeout_secs` + 1 s rend « indisponible » (« délai dépassé »).
  Le délai part du début réel de la lecture, pas de sa mise en file. Si elle aboutit plus tard, son
  résultat est pris ; mais au bout de `ttl_secs` un seul nouvel essai part, et le résultat de la
  lecture abandonnée est alors ignoré ;
- après un HTTP 429 ou 5xx de TradingView, toutes les lectures font une pause commune, qui double à
  chaque nouvel échec de ce type (de `ttl_secs` à 15 min) et cesse à la première lecture réussie.

La clé ne tient pas compte de la casse : `binance:solusdt` et `BINANCE:SOLUSDT` sont la même lecture.
Les `summary` et `indicators` d'une `TaReading` sont en lecture seule.

Un WARN est écrit au passage à « indisponible », une fois par passage ; un INFO au retour à « ok ».

`FETCH` est le point d'injection du module, lu à chaque lecture : `None` appelle
`tradingview_ta.TA_Handler(...).get_analysis()` avec un délai explicite (celui de la bibliothèque vaut
`None`, F-042) ; sinon un appelable `(symbol, exchange, screener, interval, timeout) -> dict`
qui rend au moins `summary` et `indicators`.

`INTERVALS` est la seule liste des intervalles : la config la reprend (`tradingview.ta.interval`).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any

from brotrading.pool import DaemonPool
from brotrading.signals.hub import printable

log = logging.getLogger("brotrading.ta")

INTERVALS: tuple[str, ...] = ("1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1W", "1M")
OK, PENDING, UNAVAILABLE = "ok", "en attente", "indisponible"
OVERDUE_GRACE_SECS = 1.0
WORKERS = 2
BACKOFF_MAX_SECS = 900.0

FETCH: Callable[[str, str, str, str, float], dict[str, Any]] | None = None

_STATUS_CODE = re.compile(r"status code:?\s*(\d{3})", re.IGNORECASE)


class TaError(Exception):
    """Lecture d'analyse technique impossible."""


def _frozen(value: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return MappingProxyType(dict(value or {}))


@dataclass(frozen=True)
class TaReading:
    symbol: str
    interval: str
    status: str
    recommendation: str | None = None
    summary: Mapping[str, Any] = field(default_factory=dict)
    indicators: Mapping[str, Any] = field(default_factory=dict)
    at: datetime | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        # Copies en lecture seule : modifier une lecture n'atteint ni le cache ni la lecture suivante.
        object.__setattr__(self, "summary", _frozen(self.summary))
        object.__setattr__(self, "indicators", _frozen(self.indicators))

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


def _http_status(exc: Exception) -> int | None:
    """Statut HTTP d'une erreur de la source : celui de la réponse jointe (`requests`), ou celui du texte
    de l'exception de `tradingview_ta` (« HTTP status code: 429 »)."""
    code = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(code, int):
        return code
    match = _STATUS_CODE.search(str(exc))
    return int(match.group(1)) if match else None


@dataclass
class _Entry:
    last: TaReading | None = None  # dernier résultat (ok ou erreur)
    next_at: float = 0.0  # instant (monotone) où une nouvelle lecture est permise
    running: bool = False  # une lecture est demandée (en file ou en cours)
    started: float | None = None  # début réel de la lecture en cours (None : encore en file)
    overdue: bool = False  # la lecture en cours a dépassé le délai : abandonnée au prochain essai
    generation: int = 0  # numéro de la dernière lecture lancée ; un résultat d'un autre numéro est ignoré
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
        self.exchange = exchange.strip().upper()
        self.screener = screener
        self.interval = interval
        self.timeout_secs = float(timeout_secs)
        self.ttl_secs = float(ttl_secs)
        self._entries: dict[tuple[str, str, str], _Entry] = {}
        self._lock = threading.Lock()
        self._pool = DaemonPool(WORKERS, "brotrading-ta")
        self._pause_until = 0.0  # pause commune après un 429 ou un 5xx
        self._pause_status = 0
        self._strikes = 0  # 429 ou 5xx de suite : la pause double à chaque fois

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
        exchange, _, name = symbol.strip().rpartition(":")
        exchange = exchange.strip().upper() or self.exchange
        name = name.strip().upper()
        interval = interval or self.interval
        if interval not in INTERVALS:
            return TaReading(name, interval, UNAVAILABLE, reason=f"intervalle inconnu : {interval}")
        key = (exchange, name, interval)
        now = time.monotonic()
        with self._lock:
            entry = self._entries.setdefault(key, _Entry())
            self._check_overdue(entry, key, now)
            idle = not entry.running or entry.overdue
            if idle and now >= entry.next_at and not self._pool.closed:
                if now < self._pause_until:
                    self._paused(entry, key)
                else:
                    self._launch(entry, key, now)
            if entry.last is not None:
                return entry.last
            return TaReading(name, interval, PENDING)

    # --- Sous le verrou -----------------------------------------------------------------------------

    def _check_overdue(self, entry: _Entry, key: tuple[str, str, str], now: float) -> None:
        """Lecture commencée depuis plus de `timeout_secs` + 1 s : « indisponible » (« délai dépassé »), et un
        seul nouvel essai permis `ttl_secs` plus tard."""
        if not entry.running or entry.overdue or entry.started is None:
            return
        late_at = entry.started + self.timeout_secs + OVERDUE_GRACE_SECS
        if now <= late_at:
            return
        entry.overdue = True
        entry.next_at = late_at + self.ttl_secs
        reason = f"délai dépassé ({self.timeout_secs:g} s)"
        entry.last = TaReading(key[1], key[2], UNAVAILABLE, at=datetime.now(UTC), reason=reason)
        self._announce(entry, key, reason)

    def _launch(self, entry: _Entry, key: tuple[str, str, str], now: float) -> None:
        entry.generation += 1
        generation = entry.generation
        entry.running, entry.started, entry.overdue = True, None, False
        if self._pool.submit(lambda: self._refresh(key, generation)):
            return
        # Pool fermé, ou thread impossible à lancer (processus à court de threads) : jamais d'exception
        # dans la stratégie, ni d'entrée bloquée « en cours ».
        entry.running = False
        entry.next_at = now + self.ttl_secs
        if self._pool.closed:
            reason = "analyse technique arrêtée"
        else:
            reason = "lecture impossible à lancer (threads épuisés)"
        entry.last = TaReading(key[1], key[2], UNAVAILABLE, at=datetime.now(UTC), reason=reason)
        self._announce(entry, key, reason)

    def _paused(self, entry: _Entry, key: tuple[str, str, str]) -> None:
        """Lecture due pendant la pause commune : « indisponible » sans appeler la source. Le WARN de la pause
        suffit au journal (pas un par symbole)."""
        entry.running = False
        entry.next_at = self._pause_until
        reason = f"lectures suspendues après un HTTP {self._pause_status} de TradingView (pause commune)"
        entry.last = TaReading(key[1], key[2], UNAVAILABLE, at=datetime.now(UTC), reason=reason)
        entry.unavailable = True

    def _throttle(self, status: int, key: tuple[str, str, str]) -> None:
        """HTTP 429 ou 5xx : pause commune à toutes les clés, avec recul exponentiel."""
        now = time.monotonic()
        if now < self._pause_until:
            return  # lecture partie avant la pause : même incident, pas de recul de plus
        self._strikes += 1
        pause = min(BACKOFF_MAX_SECS, max(self.ttl_secs, 1.0) * 2 ** (self._strikes - 1))
        self._pause_until, self._pause_status = now + pause, status
        exchange, name, interval = key
        log.warning(
            "analyse TradingView : HTTP %d sur %s:%s (%s), toutes les lectures sont suspendues %g s",
            status, exchange, name, interval, pause,
        )

    @staticmethod
    def _announce(entry: _Entry, key: tuple[str, str, str], reason: str) -> None:
        if entry.unavailable:
            return
        entry.unavailable = True
        exchange, name, interval = key
        log.warning("analyse TradingView indisponible : %s:%s (%s) : %s", exchange, name, interval, reason)

    # --- Thread de fond ---------------------------------------------------------------------------

    def _refresh(self, key: tuple[str, str, str], generation: int) -> None:
        exchange, name, interval = key
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.generation != generation:
                return
            if time.monotonic() < self._pause_until:  # pause commencée pendant l'attente en file
                self._paused(entry, key)
                return
            entry.started = time.monotonic()  # début réel : l'attente en file ne compte pas dans le délai
        fetch = FETCH or _tradingview_ta
        status = None
        try:
            data = fetch(name, exchange, self.screener, interval, self.timeout_secs)
            if not isinstance(data, dict):
                raise TaError(f"réponse inattendue : {type(data).__name__}")
            summary = dict(data.get("summary") or {})
            reading = TaReading(
                symbol=name, interval=interval, status=OK,
                recommendation=summary.get("RECOMMENDATION"),
                summary=summary,
                indicators=data.get("indicators") or {},
                at=datetime.now(UTC),
            )
        except Exception as exc:  # noqa: BLE001 - toute erreur de la source rend « indisponible »
            status = _http_status(exc)
            reason = printable(f"{type(exc).__name__}: {exc}", 200)
            reading = TaReading(name, interval, UNAVAILABLE, at=datetime.now(UTC), reason=reason)
        with self._lock:
            if self._pool.closed:
                return  # arrêt en cours : plus rien au journal (m-22)
            if status is not None and (status == 429 or status >= 500):
                self._throttle(status, key)
            elif reading.ok:
                self._strikes = 0
            if entry.generation != generation:
                return  # lecture abandonnée après un délai dépassé : un nouvel essai l'a remplacée
            entry.last = reading
            entry.running = False
            entry.overdue = False
            entry.next_at = max(time.monotonic() + self.ttl_secs, self._pause_until)
            if reading.ok:
                if entry.unavailable:
                    entry.unavailable = False
                    log.info(
                        "analyse TradingView de nouveau disponible : %s:%s (%s)", exchange, name, interval
                    )
            else:
                self._announce(entry, key, reading.reason or "erreur")
