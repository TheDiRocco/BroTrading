"""Client de données Jupiter : cotations bid/ask par `GET /swap/v2/order` sans taker, à intervalle.

Pour chaque paire, deux cotations ExactIn :
1. `probe_amount` en monnaie de cotation → base : prix demandé (ask) = cotation dépensée / base reçue ;
2. la base reçue → cotation : prix offert (bid) = cotation reçue / base vendue.
Les deux faces portent sur la même quantité de base, qui sert aussi de taille affichée.
Aucun taker n'est envoyé : rien n'est construit ni signé pour coter.
"""

from __future__ import annotations

import asyncio
import logging
import time
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from nautilus_trader.live.clients import MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import InstrumentId, Price, Quantity, QuoteTick

from brotrading.venues.jupiter.http import JupiterError, JupiterHttp
from brotrading.venues.jupiter.instruments import Pair, build_instrument

log = logging.getLogger("brotrading.jupiter")
WARN_EVERY_SECS = 60.0


def _decimal_str(value: Decimal, precision: int) -> str:
    quantum = Decimal(1).scaleb(-precision)
    return str(value.quantize(quantum, rounding=ROUND_HALF_EVEN))


class SharedHttp:
    """Un seul client Jupiter par nœud (données et exécution partagent le quota), créé dans la boucle."""

    def __init__(self, api_key: str | None, max_requests_per_sec: float | None) -> None:
        self._api_key = api_key
        self._rate = max_requests_per_sec
        self._http: JupiterHttp | None = None
        self._users = 0

    def acquire(self) -> JupiterHttp:
        if self._http is None:
            self._http = JupiterHttp(self._api_key, max_requests_per_sec=self._rate)
        self._users += 1
        return self._http

    async def release(self) -> None:
        self._users = max(0, self._users - 1)
        if self._users == 0 and self._http is not None:
            http, self._http = self._http, None
            await http.aclose()


class JupiterInstrumentProvider(InstrumentProvider):
    def __init__(self, config: Any, pairs: list[Pair]) -> None:
        super().__init__(config)
        self._pairs = pairs

    async def load_all_async(self, filters: dict | None = None) -> None:
        for pair in self._pairs:
            self.add(build_instrument(pair))


class JupiterDataClient(MarketDataClient):
    def __init__(
        self, *, pairs: list[Pair], shared: SharedHttp, poll_secs: float, probe_amount: float, **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)
        self._pairs = {pair.instrument_id: pair for pair in pairs}
        self._shared = shared
        self._http: JupiterHttp | None = None
        self._poll_secs = poll_secs
        self._probe = Decimal(str(probe_amount))
        self._tasks: dict[str, Any] = {}
        self._last_warning: dict[str, float] = {}

    async def _connect(self) -> None:
        if self.instrument_provider is None:
            raise RuntimeError("JUPITER : fournisseur d'instruments absent")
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

    async def _subscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            key = str(instrument_id)
            if key in self._pairs and key not in self._tasks:
                self._tasks[key] = self.create_task(self._poll(instrument_id), name=f"jupiter-quotes-{key}")

    async def _unsubscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            task = self._tasks.pop(str(instrument_id), None)
            if task is not None:
                task.cancel()

    async def quote(self, pair: Pair) -> tuple[Decimal, Decimal, Decimal] | None:
        """(bid, ask, taille en base), ou None si la paire ne se cote pas en ce moment."""
        if self._http is None:
            return None
        spend = pair.quote.to_units(self._probe)
        buy = await self._http.order(input_mint=pair.quote.mint, output_mint=pair.base.mint, amount=spend)
        base_units = int(buy.get("outAmount") or 0)
        if base_units <= 0:
            return None
        sell = await self._http.order(
            input_mint=pair.base.mint, output_mint=pair.quote.mint, amount=base_units
        )
        quote_back = int(sell.get("outAmount") or 0)
        size = pair.base.from_units(base_units)
        ask = pair.quote.from_units(int(buy.get("inAmount") or spend)) / size
        bid = pair.quote.from_units(quote_back) / size
        if bid <= 0 or ask <= 0:
            return None
        return bid, ask, size

    def _warn(self, key: str, message: str) -> None:
        now = time.monotonic()
        if now - self._last_warning.get(key, 0.0) >= WARN_EVERY_SECS:
            self._last_warning[key] = now
            log.warning("cotation Jupiter indisponible pour %s : %s", key, message)
        else:
            log.debug("cotation Jupiter indisponible pour %s : %s", key, message)

    async def _poll(self, instrument_id: InstrumentId) -> None:
        key = str(instrument_id)
        pair = self._pairs[key]
        while True:
            started = time.monotonic()
            try:
                found = await self.quote(pair)
            except asyncio.CancelledError:
                raise
            except JupiterError as exc:
                self._warn(key, str(exc))
                found = None
            except Exception as exc:  # noqa: BLE001 - une cotation ratée ne doit pas arrêter le nœud
                self._warn(key, f"{type(exc).__name__}: {exc}")
                found = None
            if found is not None:
                bid, ask, size = found
                now = self.clock.timestamp_ns()
                self._handle_data(
                    QuoteTick(
                        instrument_id=instrument_id,
                        bid_price=Price.from_str(_decimal_str(bid, pair.price_precision)),
                        ask_price=Price.from_str(_decimal_str(ask, pair.price_precision)),
                        bid_size=Quantity.from_str(_decimal_str(size, pair.size_precision)),
                        ask_size=Quantity.from_str(_decimal_str(size, pair.size_precision)),
                        ts_event=now,
                        ts_init=now,
                    )
                )
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(self._poll_secs - elapsed, 0.05))
