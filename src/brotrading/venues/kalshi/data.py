"""Données Kalshi : instruments par `GET /markets/{ticker}`, cotations par le carnet, à intervalle.

Le carnet (`orderbook_fp`) liste les bids OUI (`yes_dollars`) et les bids NON (`no_dollars`), niveaux
`[prix, quantité]` en chaînes, dans un ordre non garanti. Cotations (D-026) :
- OUI : bid = max(OUI), ask = 1 − max(NON) ; tailles de ces niveaux ;
- NON : bid = max(NON), ask = 1 − max(OUI).
Un côté vide (`[]`, `null`, absent) : aucune cotation pour ce marché à cet intervalle (jamais un côté
manquant pris pour 0 ou 1). Un marché introuvable est ignoré (WARN) ; un marché qui n'est pas
`active` est signalé (WARN) et ses instruments restent connus (l'exécution refuse ses ordres).
"""

from __future__ import annotations

import asyncio
import logging
import time
from decimal import Decimal
from typing import Any

from nautilus_trader.live.clients import MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import InstrumentId, Price, Quantity, QuoteTick

from brotrading.venues.kalshi.auth import KalshiSigner
from brotrading.venues.kalshi.http import KalshiError, KalshiHttp
from brotrading.venues.kalshi.instruments import (
    ONE,
    build_instruments,
    dec,
    instrument_id,
    parse,
    price_str,
    size_str,
)

log = logging.getLogger("brotrading.kalshi")
WARN_EVERY_SECS = 60.0
STATUS_FR = {"closed": "fermé", "settled": "réglé", "determined": "résultat connu", "inactive": "inactif"}


class SharedKalshiHttp:
    """Un seul client par nœud : données et exécution partagent le limiteur (et le quota de la clé)."""

    def __init__(self, base: str, signer: KalshiSigner | None, max_requests_per_sec: float | None) -> None:
        self._base = base
        self._signer = signer
        self._rate = max_requests_per_sec
        self._http: KalshiHttp | None = None
        self._users = 0

    @property
    def current(self) -> KalshiHttp | None:
        return self._http

    def acquire(self) -> KalshiHttp:
        if self._http is None:
            self._http = KalshiHttp(self._base, self._signer, max_requests_per_sec=self._rate)
        self._users += 1
        return self._http

    async def release(self) -> None:
        self._users = max(0, self._users - 1)
        if self._users == 0 and self._http is not None:
            http, self._http = self._http, None
            await http.aclose()


def describe_status(status: Any) -> str:
    text = str(status or "?")
    return f"« {text} » ({STATUS_FR[text]})" if text in STATUS_FR else f"« {text} »"


class KalshiInstrumentProvider(InstrumentProvider):
    def __init__(self, config: Any, markets: list[str], shared: SharedKalshiHttp) -> None:
        super().__init__(config)
        self._markets = markets
        self._shared = shared

    async def load_all_async(self, filters: dict | None = None) -> None:
        http = self._shared.current
        if http is None:
            return
        for ticker in self._markets:
            try:
                market = await http.market(ticker)
            except KalshiError as exc:
                why = "introuvable (HTTP 404)" if exc.status == 404 else str(exc)
                log.warning("marché Kalshi %s ignoré : %s", ticker, why)
                continue
            status = market.get("status")
            if status not in ("active", "open"):
                log.warning(
                    "marché Kalshi %s : statut %s, aucun ordre ne sera accepté",
                    ticker,
                    describe_status(status),
                )
            for instrument in build_instruments({**market, "ticker": ticker}):
                self.add(instrument)


def _best(levels: Any) -> tuple[Decimal, Decimal] | None:
    """(meilleur prix, taille à ce prix) des bids d'un côté, ou None si le côté est vide."""
    if not isinstance(levels, list):
        return None
    best: Decimal | None = None
    size = Decimal(0)
    for level in levels:
        if not isinstance(level, list | tuple) or len(level) < 2:
            continue
        price, quantity = dec(level[0]), dec(level[1])
        if price is None or quantity is None or quantity <= 0 or not ONE > price > 0:
            continue
        if best is None or price > best:
            best, size = price, quantity
        elif price == best:
            size += quantity
    return (best, size) if best is not None else None


def quotes(book: dict[str, Any]) -> dict[bool, tuple[Decimal, Decimal, Decimal, Decimal]]:
    """{côté OUI : (bid, ask, taille bid, taille ask)}, vide si un côté du carnet est vide."""
    yes, no = _best(book.get("yes_dollars")), _best(book.get("no_dollars"))
    if yes is None or no is None:
        return {}
    (yes_px, yes_size), (no_px, no_size) = yes, no
    return {
        True: (yes_px, ONE - no_px, yes_size, no_size),
        False: (no_px, ONE - yes_px, no_size, yes_size),
    }


class KalshiDataClient(MarketDataClient):
    def __init__(
        self, *, markets: list[str], shared: SharedKalshiHttp, poll_secs: float, **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)
        self._markets = list(markets)
        self._shared = shared
        self._http: KalshiHttp | None = None
        self._poll_secs = poll_secs
        self._tasks: dict[str, Any] = {}
        self._subscribed: set[str] = set()
        self._last_warning: dict[str, float] = {}

    async def _connect(self) -> None:
        if self.instrument_provider is None:
            raise RuntimeError("KALSHI : fournisseur d'instruments absent")
        self._http = self._shared.acquire()
        await self.instrument_provider.initialize()
        for instrument in self.instrument_provider.list_all():
            self._handle_instrument(instrument)

    async def _disconnect(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()
        if self._http is not None:
            self._http = None
            await self._shared.release()

    def _known(self, instrument_id_: Any) -> tuple[str, bool] | None:
        found = parse(str(instrument_id_))
        if found is None or self.instrument_provider is None:
            return None
        if self.instrument_provider.find(InstrumentId.from_str(str(instrument_id_))) is None:
            return None
        return found

    async def _subscribe_quotes(self, command: Any) -> None:
        for iid in command.instrument_ids:
            found = self._known(iid)
            if found is None:
                continue
            self._subscribed.add(str(iid))
            ticker = found[0]
            if ticker not in self._tasks:
                self._tasks[ticker] = self.create_task(self._poll(ticker), name=f"kalshi-{ticker}")

    async def _unsubscribe_quotes(self, command: Any) -> None:
        for iid in command.instrument_ids:
            self._subscribed.discard(str(iid))

    def _warn(self, key: str, message: str) -> None:
        now = time.monotonic()
        if now - self._last_warning.get(key, -WARN_EVERY_SECS) >= WARN_EVERY_SECS:
            self._last_warning[key] = now
            level = logging.WARNING
        else:
            level = logging.DEBUG
        log.log(level, "cotation Kalshi indisponible pour %s : %s", key, message)

    async def _poll(self, ticker: str) -> None:
        while True:
            started = time.monotonic()
            found: dict[bool, tuple[Decimal, ...]] = {}
            try:
                if self._http is not None:
                    found = quotes(await self._http.orderbook(ticker))
                    if not found:
                        self._warn(ticker, "un côté du carnet est vide")
            except asyncio.CancelledError:
                raise
            except KalshiError as exc:
                self._warn(ticker, str(exc))
            except Exception as exc:  # noqa: BLE001 - une cotation ratée ne doit pas arrêter le nœud
                self._warn(ticker, f"{type(exc).__name__}: {exc}")
            for is_yes, (bid, ask, bid_size, ask_size) in found.items():
                iid = instrument_id(ticker, is_yes)
                if iid not in self._subscribed:
                    continue
                now = self.clock.timestamp_ns()
                self._handle_data(
                    QuoteTick(
                        instrument_id=InstrumentId.from_str(iid),
                        bid_price=Price.from_str(price_str(bid)),
                        ask_price=Price.from_str(price_str(ask)),
                        bid_size=Quantity.from_str(size_str(bid_size)),
                        ask_size=Quantity.from_str(size_str(ask_size)),
                        ts_event=now,
                        ts_init=now,
                    )
                )
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(self._poll_secs - elapsed, 0.05))
