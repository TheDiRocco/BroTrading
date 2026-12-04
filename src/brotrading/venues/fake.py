"""Plateforme FAKE : marché simulé hors ligne, pour le mode papier sans aucune clé (D-017).

Un seul instrument, `DEMO/USD.FAKE` : prix autour de 100 USD (marche aléatoire), précision 2 pour
le prix et 3 pour la quantité, une cotation toutes les `venues.fake.interval_ms` millisecondes.
L'exécution est celle du simulateur de Nautilus (Sandbox), avec un solde de départ en USD.
"""

from __future__ import annotations

import asyncio
import random
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from nautilus_trader.live.clients import DataClientFactory, MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import (
    Currency,
    CurrencyPair,
    InstrumentId,
    Price,
    Quantity,
    QuoteTick,
    Symbol,
    Venue,
)

if TYPE_CHECKING:
    from brotrading.venues import VenueContext

VENUE = Venue("FAKE")
INSTRUMENT = "DEMO/USD.FAKE"
INSTRUMENT_ID = InstrumentId.from_str(INSTRUMENT)
START_PRICE = 100.0
HALF_SPREAD = 0.05
STEP = 0.05


class FakeInstrumentProvider(InstrumentProvider):
    async def load_all_async(self, filters: dict | None = None) -> None:
        self.add(
            CurrencyPair(
                instrument_id=INSTRUMENT_ID,
                raw_symbol=Symbol("DEMOUSD"),
                base_currency=Currency.from_str("DEMO"),
                quote_currency=Currency.from_str("USD"),
                price_precision=2,
                size_precision=3,
                price_increment=Price.from_str("0.01"),
                size_increment=Quantity.from_str("0.001"),
                ts_event=0,
                ts_init=0,
            )
        )


class FakeDataClient(MarketDataClient):
    """Publie des cotations simulées ; aucune connexion réseau."""

    interval_secs = 0.5

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._rng = random.Random()  # noqa: S311 - simulation de prix, pas de cryptographie
        self._mid = START_PRICE
        self._tasks: dict[str, Any] = {}

    async def _connect(self) -> None:
        if self.instrument_provider is None:
            raise RuntimeError("FAKE : fournisseur d'instruments absent")
        await self.instrument_provider.initialize()
        for instrument in self.instrument_provider.list_all():
            self._handle_instrument(instrument)

    async def _disconnect(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()

    async def _subscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            key = str(instrument_id)
            if key not in self._tasks:
                self._tasks[key] = self.create_task(self._stream(instrument_id), name=f"fake-quotes-{key}")

    async def _unsubscribe_quotes(self, command: Any) -> None:
        for instrument_id in command.instrument_ids:
            task = self._tasks.pop(str(instrument_id), None)
            if task is not None:
                task.cancel()

    def _next_quote(self, instrument_id: InstrumentId) -> QuoteTick:
        self._mid = min(150.0, max(50.0, self._mid + self._rng.gauss(0.0, STEP)))
        bid = round(self._mid - HALF_SPREAD, 2)
        ask = round(bid + 2 * HALF_SPREAD, 2)
        now = self.clock.timestamp_ns()
        return QuoteTick(
            instrument_id=instrument_id,
            bid_price=Price.from_str(f"{bid:.2f}"),
            ask_price=Price.from_str(f"{ask:.2f}"),
            bid_size=Quantity.from_str("1000.000"),
            ask_size=Quantity.from_str("1000.000"),
            ts_event=now,
            ts_init=now,
        )

    async def _stream(self, instrument_id: InstrumentId) -> None:
        while True:
            self._handle_data(self._next_quote(instrument_id))
            await asyncio.sleep(self.interval_secs)


def _factory(interval_ms: int) -> type[DataClientFactory]:
    class FakeDataClientFactory(DataClientFactory):
        @staticmethod
        def create(*, name: str, config: Any, cache: Any, clock: Any) -> FakeDataClient:
            client = FakeDataClient(
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                venue=VENUE,
                instrument_provider=FakeInstrumentProvider(config.instrument_provider),
            )
            client.interval_secs = interval_ms / 1000
            return client

    return FakeDataClientFactory


class FakeVenueSpec:
    name = "fake"
    venue = "FAKE"

    def missing(self, ctx: VenueContext) -> str | None:
        if ctx.mode != "paper":
            return "plateforme simulée : seulement en mode papier"
        return None

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return [INSTRUMENT]

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.adapters.sandbox import (
            SandboxExecutionClientConfig,
            SandboxExecutionClientFactory,
        )
        from nautilus_trader.config import DataClientConfig, InstrumentProviderConfig
        from nautilus_trader.execution import MakerTakerFeeModel
        from nautilus_trader.model import AccountType, Money

        interval_ms = ctx.config.venues.fake.interval_ms
        balance = Decimal(str(ctx.config.paper.starting_balance_usd))
        builder = builder.add_data_client(
            "FAKE",
            _factory(interval_ms),
            DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)),
        )
        return builder.add_simulated_exec_client(
            "FAKE",
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=VENUE,
                starting_balances=[Money.from_str(f"{balance} USD"), Money(0, Currency.from_str("DEMO"))],
                fee_model=MakerTakerFeeModel(maker_rate=Decimal("0.001"), taker_rate=Decimal("0.001")),
                account_type=AccountType.CASH,  # au comptant : pas de vente à découvert (O-061)
            ),
        )
