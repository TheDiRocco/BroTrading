from decimal import Decimal
from nautilus_trader.execution import MakerTakerFeeModel
import asyncio
from examples.live._template.factories import TemplateDataClientFactory
from examples.live._template.constants import INSTRUMENT_ID
from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory
from nautilus_trader.common import Environment
from nautilus_trader.config import DataClientConfig, InstrumentProviderConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import TraderId, OrderSide, Quantity, Venue, Money, StrategyId
from nautilus_trader.trading import Strategy, StrategyConfig
EVENTS=[]
class Once(Strategy):
    def __new__(cls, cfg, *a, **k):
        return super().__new__(cls, cfg)
    def __init__(self, cfg, guard):
        super().__init__(cfg); self.guard = guard
    def submit_order(self, order, *a, **k):
        EVENTS.append(("guard", self.guard(order)))
        if self.guard(order) != "ok": return
        return super().submit_order(order, *a, **k)
    def on_start(self):
        self.subscribe_quotes(INSTRUMENT_ID)
        self.clock.set_timer("t1", __import__("datetime").timedelta(milliseconds=200), callback=lambda e: EVENTS.append(("timer",)))
    def on_quote(self, q):
        if not any(e[0]=="submitted" for e in EVENTS):
            o=self.order_factory.market(INSTRUMENT_ID, OrderSide.BUY, Quantity.from_str("1000"), quote_quantity=QQ); self.submit_order(o); EVENTS.append(("submitted",))
    def on_order_filled(self, ev): EVENTS.append(("filled", str(ev.last_px), str(ev.commission)))
    def on_order_denied(self, ev): EVENTS.append(("denied", str(ev.reason)))
    def on_order_rejected(self, ev): EVENTS.append(("rejected", str(ev.reason)))
node=(LiveNode.builder("SPIKE2", TraderId("SPIKE-002"), Environment.SANDBOX)
  .add_data_client("TEMPLATE", TemplateDataClientFactory, DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)))
  .with_reconciliation(reconciliation=False)
  .add_simulated_exec_client("TEMPLATE", SandboxExecutionClientFactory(), SandboxExecutionClientConfig(venue=Venue("TEMPLATE"), starting_balances=[Money.from_str("100000 USD"), Money.from_str("0 EUR")], fee_model=MakerTakerFeeModel(maker_rate=Decimal("0.001"), taker_rate=Decimal("0.001"))))
  .build())
import sys
QQ = sys.argv[1] == "qq"
node.add_strategy(Once(StrategyConfig(strategy_id=StrategyId("Once-001")), lambda o: "ok" if sys.argv[2] == "allow" else "refused"))
async def main():
    h=node.handle(); t=asyncio.create_task(node.run_async())
    for _ in range(40):
        await asyncio.sleep(0.1)
        if any(e[0] in ("filled","denied","rejected") for e in EVENTS): break
    h.stop()
    try: await asyncio.wait_for(t, 15)
    except Exception as e: print("stop:", type(e).__name__, e)
asyncio.run(main()); print("EVENTS", EVENTS)
