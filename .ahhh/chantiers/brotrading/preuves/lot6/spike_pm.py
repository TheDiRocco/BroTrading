"""Spike : client de données Polymarket (Rust) contre un faux serveur local, Sandbox en papier."""
import asyncio, json, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

COND = "0x01e64a3b41c057c976f9b5de07e357c99e000000000000000000000000000000"  # secret-scan: allow identifiant de condition public (fixture Nautilus)
T1 = "859200000273234893217704100561460298679196827126852708541873133663178194944"
T2 = "859200000273234893217704100561460298679196827126852708541873133663178194945"
MARKET = {"id": "5931597", "conditionId": COND, "question": "Cayirova vs. Bursaspor", "version": "v2",
          "clobTokenIds": json.dumps([T1, T2]), "positionIds": [T1, T2], "outcomes": json.dumps(["Cayirova", "Bursaspor"]),
          "active": True, "closed": False, "acceptingOrders": True, "slug": "cay-bur", "negRisk": False,
          "orderPriceMinTickSize": 0.01, "orderMinSize": 5, "endDate": "2027-01-01T00:00:00Z", "startDate": "2026-01-01T00:00:00Z"}
LOG = []

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlsplit(self.path); LOG.append(("GET", self.path))
        if u.path.startswith("/markets"):
            body = {"markets": [MARKET], "next_cursor": None} if "keyset" in u.path else [MARKET]
        elif u.path == "/book":
            tid = parse_qs(u.query).get("token_id", [""])[0]
            body = {"market": COND, "asset_id": tid, "bids": [{"price": "0.40", "size": "100"}], "asks": [{"price": "0.45", "size": "50"}], "timestamp": str(int(time.time()*1000)), "hash": "0x1"}
        elif u.path == "/version":
            body = {"version": 2}
        else:
            self.send_response(404); self.end_headers(); return
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

http = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=http.serve_forever, daemon=True).start()
HPORT = http.server_address[1]

import websockets
from websockets.asyncio.server import serve
WS = {}
async def handler(conn):
    LOG.append(("WS", conn.request.path))
    async for msg in conn:
        LOG.append(("WSMSG", msg[:200]))
        if msg == "PING":
            await conn.send("PONG"); continue
        try: sub = json.loads(msg)
        except Exception: continue
        for i, aid in enumerate(sub.get("assets_ids", [])):
            bid, ask = ("0.40", "0.45") if aid == T1 else ("0.55", "0.60")
            await conn.send(json.dumps([{"event_type": "book", "market": COND, "asset_id": aid,
                "bids": [{"price": bid, "size": "100.0"}], "asks": [{"price": ask, "size": "50.0"}],
                "timestamp": str(int(time.time()*1000)), "hash": "0xab"}]))
def ws_thread():
    async def main():
        async with serve(handler, "127.0.0.1", 0) as srv:
            WS["port"] = list(srv.sockets)[0].getsockname()[1]
            await asyncio.Future()
    asyncio.run(main())
threading.Thread(target=ws_thread, daemon=True).start()
while "port" not in WS: time.sleep(0.05)
WPORT = WS["port"]

from decimal import Decimal
from nautilus_trader.common import Environment, LoggerConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import TraderId, InstrumentId, StrategyId, Money, Currency, Venue, AccountType, OrderSide, Quantity, Price
from nautilus_trader.trading import Strategy, StrategyConfig
from nautilus_trader.adapters.polymarket import (PolymarketFeeModel, PolymarketDataClientConfig, PolymarketDataClientFactory, PolymarketInstrumentProviderConfig)
from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory

I1 = InstrumentId.from_str(f"{COND}-{T1}.POLYMARKET"); I2 = InstrumentId.from_str(f"{COND}-{T2}.POLYMARKET")

class S(Strategy):
    def on_start(self):
        for i in (I1, I2):
            inst = self.cache.instrument(i)
            print("INFO", inst and {k: v for k, v in (inst.info or {}).items() if k != "gamma_market"}, inst and (str(inst.min_price), str(inst.max_price), inst.min_quantity, inst.outcome, inst.description, inst.expiration_ns), flush=True); print("INSTR", i, inst and (type(inst).__name__, inst.quote_currency.code, inst.price_precision, str(inst.price_increment), inst.size_precision), flush=True)
            self.subscribe_quotes(i)
        self.sent = False
    def on_quote(self, q):
        print("COTE", q.instrument_id, q.bid_price, q.ask_price, q.bid_size, q.ask_size, flush=True)
        if not self.sent and q.instrument_id == I1:
            self.sent = True
            o = self.order_factory.limit(I1, OrderSide.BUY, Quantity.from_str("10"), Price.from_str("0.30"))
            self.submit_order(o)
    def on_order_accepted(self, e):
        print("ACCEPTE", e.client_order_id, flush=True)
        self.cancel_order(e.client_order_id)
    def on_order_canceled(self, e):
        print("ANNULE", e.client_order_id, flush=True)
        acct = self.portfolio.account(Venue("POLYMARKET"))
        print("COMPTE", acct and acct.balances_total(), flush=True)
    def on_order_rejected(self, e): print("REJET", e.reason, flush=True)
    def on_order_denied(self, e): print("REFUS", e.reason, flush=True)

base = f"http://127.0.0.1:{HPORT}"
pcfg = PolymarketInstrumentProviderConfig(load_ids=[I1, I2])
dcfg = PolymarketDataClientConfig(instrument_config=pcfg, base_url_http=base, base_url_gamma=base, base_url_data_api=base,
                                  base_url_ws=f"ws://127.0.0.1:{WPORT}/ws/market", update_instruments_interval_mins=None)
b = (LiveNode.builder("Spike", TraderId("SPIKE-001"), Environment.SANDBOX).with_logging(LoggerConfig.from_spec(sys.argv[1] if len(sys.argv) > 1 else "stdout=Warning"))
     .with_delay_post_stop_secs(0).with_reconciliation(False))
b = b.add_data_client(None, PolymarketDataClientFactory(), dcfg)
b = b.add_simulated_exec_client("POLYMARKET", SandboxExecutionClientFactory(), SandboxExecutionClientConfig(
    venue=Venue("POLYMARKET"), starting_balances=[Money(1000, Currency.from_str("pUSD"))], account_type=AccountType.CASH, fee_model=PolymarketFeeModel()))
node = b.build()
node.add_strategy(S(StrategyConfig(strategy_id=StrategyId("S-001"))))
async def run():
    h = node.handle()
    t = asyncio.create_task(node.run_async())
    await asyncio.sleep(8); h.stop(); await t
try:
    asyncio.run(run())
finally:
    print("LOG", LOG[:20], flush=True)
print("LOG", LOG[:20])
