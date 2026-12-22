"""Étape 14 : combien de temps après la fin d'une minute Coinbase et Kraken publient-ils sa bougie ?"""
import json, time, urllib.request
def g(u): return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "brotrading-etude/0.1"}), timeout=8).read())
seen = {}; end = time.time() + 78
while time.time() < end:
    t = time.time(); minute = int(t // 60) * 60 - 60
    c = {r[0]: r for r in g("https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=60")}
    k = {r[0]: r for r in next(v for q, v in g(f"https://api.kraken.com/0/public/OHLC?pair=SOLUSD&interval=1&since={minute-180}")["result"].items() if q != "last")}
    tr = g("https://api.exchange.coinbase.com/products/SOL-USD/trades?limit=1000")
    span = [x["time"] for x in tr]
    print(f"{t % 60:5.1f} s dans la minute | dernière bougie close : coinbase -{(int(t//60)*60 - max(x for x in c if x <= minute))//60} min, en cours {'oui' if minute+60 in c else 'non'} ; kraken "
          f"-{(int(t//60)*60 - max(x for x in k if x <= minute))//60} min, en cours {'oui' if minute+60 in k else 'non'} | {len(tr)} échanges depuis {span[-1][11:19]} ({t%3600//60:.0f} min)", flush=True)
    time.sleep(6)
