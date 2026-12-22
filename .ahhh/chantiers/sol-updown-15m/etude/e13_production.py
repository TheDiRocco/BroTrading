"""Étape 13 : le code de production (`brotrading.updown`), nourri de bougies d'une minute comme en direct,
prédit-il aussi bien que l'étude (barres de 10 s, vrai prix Chainlink) ? Écrit aussi les bougies pour le rejeu."""
import glob, sys, datetime as dt
import numpy as np, polars as pl
from scipy.stats import norm
D = "/home/user/BroTrading/.ahhh/run/data/"
def minute(coin):
    fs = [f for f in sorted(glob.glob(D + f"updown10s/data/*/binance.{coin}_*")) if f.split("/data/2026-")[1][:5] >= "10-24"]
    b = pl.concat([pl.read_parquet(f, columns=["ts", "instrument_class", "mid_open", "mid_high", "mid_low", "mid_close", "quote_volume"])
                   .filter(pl.col("instrument_class") == "spot") for f in fs]).unique("ts").sort("ts").drop_nulls("mid_close")
    return b.group_by_dynamic("ts", every="1m").agg(o=pl.col("mid_open").first(), h=pl.col("mid_high").max(), l=pl.col("mid_low").min(),
                                                    c=pl.col("mid_close").last(), v=pl.col("quote_volume").sum())
m = {c: minute(c) for c in ("sol", "btc")}
for c, d in m.items():
    d.write_parquet(D + f"{c}_1m_spot.parquet"); print(c, d.shape, d["ts"].min(), d["ts"].max(), "trous", int((d["ts"].diff().dt.total_seconds() > 60).sum()))
s = m["sol"]; t0 = int(s["ts"][0].timestamp()); n = int(s["ts"][-1].timestamp() - t0) // 60 + 1
A = {k: np.full(n, np.nan) for k in "ohlc"}; i = ((s["ts"].dt.epoch("s") - t0) // 60).to_numpy()
for k in "ohlc": A[k][i] = s[k].to_numpy()
f = pl.read_parquet(D + "sol_feat.parquet").filter((pl.col("T") == 120) & (pl.col("s") >= dt.datetime(2026, 11, 1, tzinfo=dt.UTC))).drop_nulls(["ua0", "ub0"]).filter(pl.col("x").is_not_nan())
j = ((f["s"].dt.epoch("s") - t0) // 60).to_numpy(); w = f["w"].to_numpy().astype(float)
lr2 = np.full(n, np.nan); lr2[1:] = np.diff(np.log(A["c"])) ** 2
def var(end, k): return np.nanmean(np.stack([lr2[end - q] for q in range(k)]), axis=0) / 60
strike = {"moyenne OHLC de la minute": sum(A[k][j - 1] for k in "ohlc") / 4, "clôture": A["c"][j - 1]}
v = .15 * var(j + 1, 5) + .35 * var(j + 1, 15) + .25 * var(j + 1, 60) + .15 * var(j + 1, 240) + .10 * var(j + 1, 1440)
br = lambda p: np.nanmean((p - w) ** 2); mid = ((f["ua0"] + f["ub0"]) / 2).to_numpy()
ve = (.15 * f["v5"] + .35 * f["v15"] + .25 * f["v60"] + .15 * f["v240"] + .10 * f["v1440"]).to_numpy()
print("n", len(f), "| Brier marché %.4f" % br(mid), "| juste valeur de l'étude %.4f" % br(norm.cdf(f["x"].to_numpy() / np.sqrt(ve * 740))))
for name, K in strike.items():
    x = np.log(A["c"][j + 1] / K); e = (x - f["x"].to_numpy()) * 1e4; p = norm.cdf(x / np.sqrt(v * 740))
    print(f"{name:28s} Brier {br(p):.4f} | écart à Chainlink : médiane {np.nanmedian(abs(e)):.2f} pb, 95 % {np.nanpercentile(abs(e), 95):.2f} pb")
    for a, b in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        k = (p >= a) & (p < b); print(f"   p {a:.1f}-{b:.1f} n={k.sum():4d} prévu {p[k].mean():.3f} réel {w[k].mean():.3f} marché {mid[k].mean():.3f}")
