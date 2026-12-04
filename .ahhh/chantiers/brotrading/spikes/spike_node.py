import asyncio
from examples.live._template.factories import TemplateDataClientFactory, TemplateExecutionClientFactory
from examples.live._template.constants import INSTRUMENT_ID
from nautilus_trader.common import Environment
from nautilus_trader.config import DataClientConfig, ExecutionClientConfig, InstrumentProviderConfig, LiveNodeConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import TraderId, OrderSide, Quantity, InstrumentId
from nautilus_trader.trading import Strategy, StrategyConfig

EVENTS = []

class Once(Strategy):
    def on_start(self):
        self.subscribe_quotes(INSTRUMENT_ID)
    def on_quote(self, q):
        EVENTS.append(("quote", str(q.bid_price), str(q.ask_price)))
        if not any(e[0] == "submitted" for e in EVENTS):
            o = self.order_factory.market(INSTRUMENT_ID, OrderSide.BUY, Quantity.from_str("1000"))
            self.submit_order(o)
            EVENTS.append(("submitted", str(o.client_order_id)))
    def on_order_filled(self, ev):
        EVENTS.append(("filled", str(ev.last_px), str(ev.last_qty)))

config = LiveNodeConfig(environment=Environment.SANDBOX, trader_id=TraderId("SPIKE-001"),
    data_clients={"TEMPLATE": DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True))},
    exec_clients={"TEMPLATE": ExecutionClientConfig()})
node = LiveNode.build("SPIKE", config, data_factories={"TEMPLATE": TemplateDataClientFactory}, exec_factories={"TEMPLATE": TemplateExecutionClientFactory})
node.add_strategy(Once(StrategyConfig()))

async def main():
    h = node.handle()
    t = asyncio.create_task(node.run_async())
    for _ in range(50):
        await asyncio.sleep(0.1)
        if any(e[0]=="filled" for e in EVENTS): break
    h.stop()
    try:
        await asyncio.wait_for(t, 10)
    except Exception as e:
        print("stop:", type(e).__name__, e)
asyncio.run(main())
print("EVENTS", EVENTS)
