"""Étape 11 : enregistre des tours réels (lecture seule, sans clé, 0,5 requête/s chez Jupiter)."""
import json, sys, time, threading, urllib.request
OUT, SECS = sys.argv[1], float(sys.argv[2])
J = "https://api.jup.ag/prediction/v1"
fh = open(OUT, "a", buffering=1); lock = threading.Lock(); end = time.time() + SECS


def get(kind, url):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "brotrading-etude/0.1"})
        with urllib.request.urlopen(req, timeout=10) as r:
            code, body = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read(300).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        code, body = -1, repr(e)[:200]
    with lock:
        fh.write(json.dumps({"k": kind, "t0": round(t0, 3), "t1": round(time.time(), 3), "code": code, "body": body}) + "\n")
    return code, body


def jupiter():
    ids, evs = {}, 0
    while time.time() < end:
        now = time.time(); start = int(now // 900) * 900
        if start not in ids or start + 900 not in ids:
            code, b = get("timed", f"{J}/events/crypto/timed?subcategory=sol&tags=15m")
            if code == 200:
                for e in b["data"]:
                    ids[int(e["beginAt"])] = [m["marketId"] for m in e["markets"]]
            time.sleep(2.2); continue
        up, dn = ids[start]
        prev = ids.get(start - 900)
        jobs = [("up", f"{J}/markets/{up}"), ("book_up", f"{J}/orderbook/{up}"), ("dn", f"{J}/markets/{dn}"), ("book_dn", f"{J}/orderbook/{dn}")]
        if prev and now - start < 300:
            jobs.append(("prev", f"{J}/markets/{prev[0]}"))
        for k, u in jobs:
            get(k, u); time.sleep(2.2)


def coinbase():
    while time.time() < end:
        t = time.time()
        get("cb_sol", "https://api.exchange.coinbase.com/products/SOL-USD/ticker")
        time.sleep(max(0, 2 - (time.time() - t)))


for f in (coinbase,):
    threading.Thread(target=f, daemon=True).start()
get("cb_candles", "https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=60")
get("kr_ohlc", "https://api.kraken.com/0/public/OHLC?pair=SOLUSD&interval=1")
get("cb_btc", "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900")
jupiter()
