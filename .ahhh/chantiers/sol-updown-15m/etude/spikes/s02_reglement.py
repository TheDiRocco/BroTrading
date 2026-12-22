"""Spike S2 (dérivé de S1) : `InstrumentClose` publié à la résolution ferme-t-il la position du Sandbox à 1 ou 0 ?
Un tour binaire naît 2 s après la connexion ; la stratégie s'y abonne par minuterie, achète pour 5 USDC, puis un
second tour naît. On regarde : instrument dans le cache, cotation reçue, ordre rempli par le Sandbox."""
import asyncio
import datetime as dt
from decimal import Decimal

from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory
from nautilus_trader.common import Environment, LoggerConfig
from nautilus_trader.config import DataClientConfig, InstrumentProviderConfig
from nautilus_trader.execution import MakerTakerFeeModel
from nautilus_trader.live import LiveNode
from nautilus_trader.live.clients import DataClientFactory, MarketDataClient
from nautilus_trader.live.providers import InstrumentProvider
from nautilus_trader.model import (AccountType, InstrumentClose, InstrumentCloseType, InstrumentId, Money, OrderSide, Price, Quantity, QuoteTick,
                                   StrategyId, TraderId, Venue)
from nautilus_trader.trading import Strategy, StrategyConfig

from brotrading.venues.jupiter.instruments import currency
from brotrading.venues.jupiter_predict.instruments import USDC, build_instruments

currency(USDC)
NOW = int(dt.datetime.now(dt.UTC).timestamp())


class Prov(InstrumentProvider):
    async def load_all_async(self, filters=None):
        return None


class Data(MarketDataClient):
    async def _connect(self):
        self.subs = set()
        self.t = self.create_task(self._loop(), name="tours")

    async def _disconnect(self):
        self.t.cancel()

    async def _subscribe_quotes(self, command):
        for i in command.instrument_ids:
            print("ABONNEMENT", i, flush=True)
            self.subs.add(str(i))

    async def _subscribe_instrument_close(self, command):
        print("ABONNEMENT CLÔTURE", command.instrument_id, flush=True)

    async def _loop(self):
        for n in range(2):
            await asyncio.sleep(2)
            for ins in build_instruments({"marketId": f"POLY-{n}", "title": "x", "openTime": NOW, "closeTime": NOW + 6 + 4 * n}):
                self.instrument_provider.add(ins)
                self._handle_instrument(ins)
            print("TOUR NÉ", n, flush=True)
            for _ in range(14):
                await asyncio.sleep(0.25)
                ts = self.clock.timestamp_ns()
                for s in list(self.subs):
                    self._handle_data(QuoteTick(instrument_id=InstrumentId.from_str(s), bid_price=Price.from_str("0.500000"),
                        ask_price=Price.from_str("0.520000"), bid_size=Quantity.from_str("100.000000"),
                        ask_size=Quantity.from_str("100.000000"), ts_event=ts, ts_init=ts))
            ts = self.clock.timestamp_ns()
            self._handle_data(InstrumentClose(InstrumentId.from_str(f"POLY-{n}-YES.JUPPRED"),
                Price.from_str("1.000000" if n == 0 else "0.000000"), InstrumentCloseType.CONTRACT_EXPIRED, ts, ts))
            print("CLÔTURE PUBLIÉE", n, flush=True)


class F(DataClientFactory):
    @staticmethod
    def create(*, name, config, cache, clock):
        return Data(name=name, config=config, cache=cache, clock=clock, venue=Venue("JUPPRED"),
                    instrument_provider=Prov(config.instrument_provider))


class S(Strategy):
    def __new__(cls, config, *a, **k):
        return super().__new__(cls, config)

    def on_start(self):
        self.done = set(); self.bought = set()
        self.clock.set_timer("t", dt.timedelta(seconds=0.5), callback=lambda e: self.tick())

    def tick(self):
        for n in range(2):
            i = InstrumentId.from_str(f"POLY-{n}-YES.JUPPRED")
            if i not in self.done and self.cache.instrument(i) is not None:
                self.done.add(i); print("DANS LE CACHE", i, flush=True); self.subscribe_quotes(i); self.subscribe_instrument_close(i)

    def on_quote(self, q):
        if q.instrument_id not in self.bought:
            self.bought.add(q.instrument_id); print("COTATION", q.instrument_id, flush=True)
            self.submit_order(self.order_factory.market(q.instrument_id, OrderSide.BUY, Quantity.from_str("5.000000"), quote_quantity=True, tags=["max_price=0.55"]))
            print("SOLDE", {str(k): str(v) for k, v in dict(self.portfolio.account(Venue("JUPPRED")).balances_total()).items()}, flush=True)

    def on_order_filled(self, e): print("REMPLI", e.instrument_id, e.last_qty, e.last_px, e.commission, flush=True)
    def on_instrument_close(self, c):
        print("CLÔTURE REÇUE", c.instrument_id, c.close_price, "solde", {str(k): str(v) for k, v in dict(self.portfolio.account(Venue("JUPPRED")).balances_total()).items()},
              "positions", [(str(p.instrument_id), str(p.quantity)) for p in self.cache.positions_open()], flush=True)

    def on_order_rejected(self, e): print("REJETÉ", e.reason, flush=True)
    def on_order_denied(self, e): print("REFUSÉ", e.reason, flush=True)
    def on_position_closed(self, e): print("POSITION FERMÉE", e, flush=True)


b = (LiveNode.builder("spike", TraderId("SPIKE-001"), Environment.SANDBOX).with_logging(LoggerConfig.from_spec("stdout=Warn"))
     .with_delay_post_stop_secs(1).with_reconciliation(False))
b = b.add_data_client("JUPPRED", F, DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)))
b = b.add_simulated_exec_client("JUPPRED", SandboxExecutionClientFactory(), SandboxExecutionClientConfig(
    venue=Venue("JUPPRED"), starting_balances=[Money(100.0, currency(USDC))],
    fee_model=MakerTakerFeeModel(maker_rate=Decimal(0), taker_rate=Decimal(0)), account_type=AccountType.CASH))
node = b.build()
node.add_strategy(S(StrategyConfig(strategy_id=StrategyId("S-001"))))


async def main():
    h = node.handle()
    task = asyncio.ensure_future(node.run_async())
    await asyncio.sleep(14)
    print("ORDRES", [(str(o.client_order_id), o.tags) for o in node.cache.orders()] if hasattr(node, "cache") else "?")
    h.stop()
    await asyncio.wait_for(task, 30)

asyncio.run(main())
print("FIN")
