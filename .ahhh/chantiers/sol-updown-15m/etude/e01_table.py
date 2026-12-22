"""Étude SOL 15 min, étape 1 : table compacte (une ligne par tour et par barre de 10 s).

Source : HF `RabbitGo777/polymarket-updown-10s` (keydata.shop, CC BY 4.0), révision ad28cc9.
Convention : `t` = secondes écoulées depuis le début du tour À LA FIN de la barre ; tout est connu à cet
instant. Chainlink arrive ≈ 1,7 s après sa seconde : on prend la barre précédente (pas de look-ahead).
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import polars as pl

ROOT = Path("/home/user/BroTrading/.ahhh/run/data/updown10s/data")
OUT = Path("/home/user/BroTrading/.ahhh/run/data")


def day(args):
    d, coin = args
    tag = d.name.replace("-", "")
    f = d / f"polymarket.{coin}.15m_{tag}.v4.10s.parquet"
    if not f.exists():
        return None
    cols = ["ts", "condition_id", "outcome", "market_start_ts", "winning_outcome", "bid_price", "bid_size",
            "ask_price", "ask_size", "ask_price_01", "ask_size_01", "ask_price_02", "ask_size_02",
            "bid_size_total", "ask_size_total", "quote_volume", "taker_buy_quote_volume", "quote_age_ms"]
    p = pl.read_parquet(f, columns=cols).with_columns(
        t=(pl.col("ts") - pl.col("market_start_ts")).dt.total_seconds() + 10)
    p = p.filter((pl.col("t") >= -20) & (pl.col("t") <= 900))
    keep = ["condition_id", "market_start_ts", "ts", "t", "winning_outcome"]
    side = [c for c in cols if c not in keep and c != "outcome"]
    up = p.filter(pl.col("outcome") == "Up").select(keep + [pl.col(c).alias("up_" + c) for c in side])
    dn = p.filter(pl.col("outcome") == "Down").select(
        ["condition_id", "ts"] + [pl.col(c).alias("dn_" + c) for c in side])
    q = up.join(dn, on=["condition_id", "ts"], how="left")
    for c in ("sol", "btc"):
        b = pl.read_parquet(d / f"binance.{c}_{tag}.v4.10s.parquet",
                            columns=["ts", "instrument_class", "mid_close", "quote_volume",
                                     "taker_buy_quote_volume", "bid_depth_5bps", "ask_depth_5bps"])
        for k in ("spot", "perp"):
            x = b.filter(pl.col("instrument_class") == k).select(
                "ts", pl.col("mid_close").alias(f"{c}_{k}"), pl.col("quote_volume").alias(f"{c}_{k}_qv"),
                pl.col("taker_buy_quote_volume").alias(f"{c}_{k}_tb"),
                pl.col("bid_depth_5bps").alias(f"{c}_{k}_bd"), pl.col("ask_depth_5bps").alias(f"{c}_{k}_ad"))
            q = q.join(x, on="ts", how="left")
    cl = d / f"chainlink.{coin}_{tag}.v4.10s.parquet"
    if cl.exists():
        c = pl.read_parquet(cl, columns=["ts", "price", "twap_60s"]).with_columns(
            ts=pl.col("ts") + pl.duration(seconds=10))  # barre précédente
        q = q.join(c.rename({"price": "cl", "twap_60s": "cl_twap"}), on="ts", how="left")
    else:
        q = q.with_columns(cl=pl.lit(None, pl.Float64), cl_twap=pl.lit(None, pl.Float64))
    return q


if __name__ == "__main__":
    coin = sys.argv[1] if len(sys.argv) > 1 else "sol"
    days = sorted(p for p in ROOT.iterdir() if p.is_dir())
    with ProcessPoolExecutor(4) as ex:
        parts = [x for x in ex.map(day, [(d, coin) for d in days]) if x is not None]
    df = pl.concat(parts, how="vertical_relaxed").unique(["condition_id", "t"], keep="last").sort(
        "market_start_ts", "t")
    df.write_parquet(OUT / f"{coin}15m.parquet")
    print(coin, df.shape, df["condition_id"].n_unique(), df["market_start_ts"].min(), df["market_start_ts"].max())
