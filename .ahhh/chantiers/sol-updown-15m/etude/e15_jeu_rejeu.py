"""Étape 15 : jeu de données du rejeu, livré avec le bot (`src/brotrading/updown/data/`).

Source : Hugging Face `RabbitGo777/polymarket-updown-10s`, révision ad28cc9b, CC BY 4.0 (keydata.shop).
- bougies d'une minute SOL et BTC (Binance au comptant), du 24 octobre au 21 décembre 2026 ;
- tours SOL 15 min du 1er novembre au 21 décembre : cotes à 120 s et à 140 s, profondeur, issue.
Format : JSON compressé, colonnes d'entiers en différences successives (petit, lisible sans dépendance)."""
import datetime as dt, gzip, json
import numpy as np, polars as pl
D = "/home/user/BroTrading/.ahhh/run/data/"; OUT = "/home/user/BroTrading/src/brotrading/updown/data/sol15m.json.gz"
delta = lambda a: np.diff(np.asarray(a, dtype=np.int64), prepend=0).tolist()
out = {"source": "huggingface.co/datasets/RabbitGo777/polymarket-updown-10s @ ad28cc9b, CC BY 4.0, keydata.shop", "candles": {}}
for asset, scale in (("SOL", 1000), ("BTC", 10)):
    b = pl.read_parquet(D + f"{asset.lower()}_1m_spot.parquet").drop_nulls()
    c = {"scale": scale, "ts": delta(b["ts"].dt.epoch("s") // 60)}
    close = np.round(b["c"].to_numpy() * scale).astype(np.int64)
    c["close"] = delta(close)
    for k, name in (("o", "open"), ("h", "high"), ("l", "low")):
        c[name] = (np.round(b[k].to_numpy() * scale).astype(np.int64) - close).tolist()
    v = b["v"].to_numpy(); mag = 10 ** np.maximum(np.floor(np.log10(np.maximum(v, 1))) - 1, 0)
    c["volume"] = (np.round(v / mag) * mag).astype(np.int64).tolist()
    out["candles"][asset] = c
f = pl.read_parquet(D + "sol_feat.parquet").filter((pl.col("T") == 120) & (pl.col("s") >= dt.datetime(2026, 11, 1, tzinfo=dt.UTC)))
need = ["ua0", "ub0", "da0", "uas0", "das0", "ua20", "da20", "w"]
f = f.drop_nulls(need).sort("s"); cent = lambda c: np.round(f[c].to_numpy() * 1000).astype(int).tolist()
out["rounds"] = {"start": delta(f["s"].dt.epoch("s") // 900), "up_won": f["w"].cast(pl.Int8).to_list(), "bid": cent("ub0"), "ask": cent("ua0"),
                 "ask_down": cent("da0"), "ask_later": cent("ua20"), "ask_down_later": cent("da20"),
                 "depth": np.round(f["uas0"].to_numpy()).astype(int).tolist(), "depth_down": np.round(f["das0"].to_numpy()).astype(int).tolist()}
with gzip.GzipFile(OUT, "wb", compresslevel=9, mtime=0) as g: g.write(json.dumps(out, separators=(",", ":")).encode())
import os; print(len(f), "tours", os.path.getsize(OUT) // 1024, "Kio", f["s"].min(), f["s"].max(), "Up", f["w"].mean())
