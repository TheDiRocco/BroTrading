"""Données Jupiter Prediction : instruments par `GET /markets/{id}`, cotations à intervalle.

Une lecture du marché et une du carnet par intervalle donnent les cotations des deux côtés (D-023) :
- prix (`pricing`, micro-USD) : OUI offre `sellYesPriceUsd`, demande `buyYesPriceUsd` ; NON :
  `sellNoPriceUsd`, `buyNoPriceUsd`. Un prix absent ou nul : pas de cotation pour ce côté ;
- tailles (carnet, `yes_dollars` et `no_dollars`, offres d'achat par prix croissants) : taille offerte
  OUI = meilleure offre OUI ; taille demandée OUI = meilleure offre NON (vendre OUI, c'est acheter
  NON) ; symétrique pour NON. Sans carnet lisible : 1 000 contrats, taille nominale (le Sandbox
  refuse un ordre face à une taille nulle).
"""

from __future__ import annotations

import asyncio
import logging
import time
from decimal import Decimal, InvalidOperation
from typing import Any

from nautilus_trader.live.clients import MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import InstrumentId, Price, Quantity, QuoteTick

from brotrading.venues.jupiter.http import JupiterError
from brotrading.venues.jupiter_predict.http import PredictHttp
from brotrading.venues.jupiter_predict.instruments import build_instruments, decimal_str, from_micro, parse

log = logging.getLogger("brotrading.jupiter_predict")
WARN_EVERY_SECS = 60.0
NOMINAL_SIZE = Decimal(1000)


class SharedPredictHttp:
    """Un seul client par nœud : données et exécution partagent le quota de la clé."""

    def __init__(self, api_key: str, max_requests_per_sec: float | None) -> None:
        self._api_key = api_key
        self._rate = max_requests_per_sec
        self._http: PredictHttp | None = None
        self._users = 0

    @property
    def current(self) -> PredictHttp | None:
        return self._http

    def acquire(self) -> PredictHttp:
        if self._http is None:
            self._http = PredictHttp(self._api_key, max_requests_per_sec=self._rate)
        self._users += 1
        return self._http

    async def release(self) -> None:
        self._users = max(0, self._users - 1)
        if self._users == 0 and self._http is not None:
            http, self._http = self._http, None
            await http.aclose()


class PredictInstrumentProvider(InstrumentProvider):
    def __init__(self, config: Any, markets: list[str], shared: SharedPredictHttp) -> None:
        super().__init__(config)
        self._markets = markets
        self._shared = shared

    async def load_all_async(self, filters: dict | None = None) -> None:
        http = self._shared.current
        if http is None:
            return
        for market_id in self._markets:
            try:
                market = await http.market(market_id)
            except JupiterError as exc:
                why = "introuvable" if exc.status == 404 else str(exc)
                log.warning("marché Jupiter Prediction %s ignoré : %s", market_id, why)
                continue
            status = market.get("status")
            if status not in (None, "open"):
                log.warning(
                    "marché Jupiter Prediction %s : statut « %s », pas de trading attendu", market_id, status
                )
            for instrument in build_instruments({**market, "marketId": market_id}):
                self.add(instrument)


def _price(pricing: dict[str, Any], key: str) -> Decimal | None:
    try:
        value = from_micro(pricing.get(key))
    except (TypeError, ValueError, InvalidOperation):
        return None
    return value if 0 < value < 1 else None


def _best_size(levels: Any) -> Decimal:
    """Taille de la meilleure offre (dernier niveau, prix croissants), ou la taille nominale."""
    if not isinstance(levels, list) or not levels:
        return NOMINAL_SIZE
    best = levels[-1]
    try:
        size = Decimal(str(best[1]))
    except (TypeError, ValueError, IndexError, InvalidOperation):
        return NOMINAL_SIZE
    return size if size > 0 else NOMINAL_SIZE


def quotes(pricing: dict[str, Any], book: dict[str, Any] | None) -> dict[bool, tuple[Decimal, ...]]:
    """{côté OUI : (offre, demande, taille offerte, taille demandée)} pour les côtés cotables."""
    yes_size = _best_size(book.get("yes_dollars")) if book else NOMINAL_SIZE
    no_size = _best_size(book.get("no_dollars")) if book else NOMINAL_SIZE
    found: dict[bool, tuple[Decimal, ...]] = {}
    sides = {
        True: ("sellYesPriceUsd", "buyYesPriceUsd", yes_size, no_size),
        False: ("sellNoPriceUsd", "buyNoPriceUsd", no_size, yes_size),
    }
    for is_yes, (bid_key, ask_key, bid_size, ask_size) in sides.items():
        bid, ask = _price(pricing, bid_key), _price(pricing, ask_key)
        if bid is not None and ask is not None:
            found[is_yes] = (bid, ask, bid_size, ask_size)
    return found


class PredictDataClient(MarketDataClient):
    def __init__(
        self, *, markets: list[str], shared: SharedPredictHttp, poll_secs: float, **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)
        self._markets = list(markets)
        self._shared = shared
        self._http: PredictHttp | None = None
        self._poll_secs = poll_secs
        self._tasks: dict[str, Any] = {}
        self._subscribed: set[str] = set()
        self._last_warning: dict[str, float] = {}

    async def _connect(self) -> None:
        if self.instrument_provider is None:
            raise RuntimeError("JUPPRED : fournisseur d'instruments absent")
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

    def _known(self, instrument_id: Any) -> tuple[str, bool] | None:
        found = parse(str(instrument_id))
        if found is None or self.instrument_provider is None:
            return None
        if self.instrument_provider.find(InstrumentId.from_str(str(instrument_id))) is None:
            return None
        return found

    async def _subscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            found = self._known(instrument_id)
            if found is None:
                continue
            self._subscribed.add(str(instrument_id))
            market_id = found[0]
            if market_id not in self._tasks:
                self._tasks[market_id] = self.create_task(self._poll(market_id), name=f"juppred-{market_id}")

    async def _unsubscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            self._subscribed.discard(str(instrument_id))

    def _warn(self, key: str, message: str) -> None:
        now = time.monotonic()
        level = (
            logging.WARNING
            if now - self._last_warning.get(key, -WARN_EVERY_SECS) >= WARN_EVERY_SECS
            else logging.DEBUG
        )
        if level == logging.WARNING:
            self._last_warning[key] = now
        log.log(level, "cotation Jupiter Prediction indisponible pour %s : %s", key, message)

    async def _read(self, market_id: str) -> dict[bool, tuple[Decimal, ...]] | None:
        if self._http is None:
            return None
        market = await self._http.market(market_id)
        pricing = market.get("pricing") if isinstance(market.get("pricing"), dict) else {}
        try:
            book = await self._http.orderbook(market_id)
        except JupiterError as exc:
            if exc.status != 404:
                self._warn(f"{market_id} (carnet)", f"{exc} ; taille nominale")
            book = None
        return quotes(pricing, book)

    async def _poll(self, market_id: str) -> None:
        while True:
            started = time.monotonic()
            try:
                found = await self._read(market_id)
            except asyncio.CancelledError:
                raise
            except JupiterError as exc:
                self._warn(market_id, str(exc))
                found = None
            except Exception as exc:  # noqa: BLE001 - une cotation ratée ne doit pas arrêter le nœud
                self._warn(market_id, f"{type(exc).__name__}: {exc}")
                found = None
            for is_yes, (bid, ask, bid_size, ask_size) in (found or {}).items():
                iid = f"{market_id}-{'YES' if is_yes else 'NO'}.JUPPRED"
                if iid not in self._subscribed:
                    continue
                now = self.clock.timestamp_ns()
                self._handle_data(
                    QuoteTick(
                        instrument_id=InstrumentId.from_str(iid),
                        bid_price=Price.from_str(decimal_str(bid)),
                        ask_price=Price.from_str(decimal_str(ask)),
                        bid_size=Quantity.from_str(decimal_str(bid_size)),
                        ask_size=Quantity.from_str(decimal_str(ask_size)),
                        ts_event=now,
                        ts_init=now,
                    )
                )
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(self._poll_secs - elapsed, 0.05))
