"""Étape 7 : pilote à l'aveugle. 400 tours SOL tirés au sort (novembre-21 décembre 2026), un instantané par tour
à T = 120 s, sans date, prix ramenés à strike = 100, issue gardée à part. Un LLM estime P(Up)."""
import datetime as dt
import glob
import json
import sys
import numpy as np
import polars as pl
from scipy.stats import norm

OUT = sys.argv[1]
D = "/home/user/BroTrading/.ahhh/run/data/"
N, PAR, T = 400, 80, 120


def minute(coin):
    b = pl.concat([pl.read_parquet(f, columns=["ts", "instrument_class", "mid_open", "mid_high", "mid_low",
                                               "mid_close", "quote_volume"]).filter(
        pl.col("instrument_class") == "perp") for f in sorted(
        glob.glob(D + f"updown10s/data/2026-1[012]-*/binance.{coin}_*"))]).unique("ts").sort("ts")
    return b.group_by_dynamic("ts", every="1m").agg(o=pl.col("mid_open").first(), h=pl.col("mid_high").max(),
        l=pl.col("mid_low").min(), c=pl.col("mid_close").last(), v=pl.col("quote_volume").sum())


def ema(x, n):
    a = 2 / (n + 1); e = np.empty_like(x); e[0] = x[0]
    for i in range(1, len(x)):
        e[i] = a * x[i] + (1 - a) * e[i - 1]
    return e


def rma(x, n):
    e = np.empty_like(x); e[0] = x[0]
    for i in range(1, len(x)):
        e[i] = x[i] / n + (1 - 1 / n) * e[i - 1]
    return e


def ind(bars, now, tf):
    w = bars.filter((pl.col("ts") < now) & (pl.col("ts") >= now - dt.timedelta(minutes=tf * 120)))
    if tf > 1:
        w = w.group_by_dynamic("ts", every=f"{tf}m").agg(o=pl.col("o").first(), h=pl.col("h").max(),
                                                        l=pl.col("l").min(), c=pl.col("c").last(), v=pl.col("v").sum())
    o, h, l, c, v = (w[k].to_numpy() for k in "ohlcv")
    d = np.diff(c, prepend=c[0]); up, dn = rma(np.maximum(d, 0), 14), rma(np.maximum(-d, 0), 14)
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc))); atr = rma(tr, 14)
    macd = ema(c, 12) - ema(c, 26); sig = ema(macd, 9)
    m20, s20 = c[-20:].mean(), c[-20:].std()
    upm = np.diff(h, prepend=h[0]); dnm = -np.diff(l, prepend=l[0])
    pdm = np.where((upm > dnm) & (upm > 0), upm, 0.0); ndm = np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    pdi, ndi = 100 * rma(pdm, 14) / np.maximum(atr, 1e-9), 100 * rma(ndm, 14) / np.maximum(atr, 1e-9)
    adx = rma(100 * abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-9), 14)
    p = c[-1]
    return {"RSI14": round(100 * up[-1] / max(up[-1] + dn[-1], 1e-12), 1),
            "MACD_hist_pb": round((macd[-1] - sig[-1]) / p * 1e4, 2),
            "vs_EMA20_pb": round((p / ema(c, 20)[-1] - 1) * 1e4, 1), "vs_EMA50_pb": round((p / ema(c, 50)[-1] - 1) * 1e4, 1),
            "BB_pos": round((p - m20) / max(2 * s20, 1e-9), 2), "ATR14_pb": round(atr[-1] / p * 1e4, 1),
            "ADX14": round(adx[-1], 1), "DI+-": f"{pdi[-1]:.0f}/{ndi[-1]:.0f}", "vol_x_moy20": round(v[-1] / max(v[-20:].mean(), 1), 2),
            "var_5_bougies_pb": round((p / c[-6] - 1) * 1e4, 1)}, [round((x / p - 1) * 1e4, 1) for x in c[-10:]]


f = pl.read_parquet(D + "sol_feat.parquet").filter((pl.col("T") == T) & (pl.col("s") >= dt.datetime(2026, 11, 1, tzinfo=dt.UTC))
    & pl.col("x").is_not_nan()).drop_nulls(["ua0", "ub0", "da0", "ua20", "da20"])
f = f.sample(N, seed=20261222, shuffle=True)
bars = {c: minute(c) for c in ("sol", "btc")}
truth = []
for k in range(0, N, PAR):
    with open(f"{OUT}/lot{k//PAR+1}.jsonl", "w") as fh:
        for j, r in enumerate(f[k:k + PAR].iter_rows(named=True)):
            now = r["s"] + dt.timedelta(seconds=T)
            v = 0.15 * r["v5"] + 0.35 * r["v15"] + 0.25 * r["v60"] + 0.15 * r["v240"] + 0.10 * r["v1440"]
            snap = {"id": f"R{k+j:03d}", "ecoule_s": T, "reste_s": 900 - T, "ecart_au_strike_pb": round(r["x"] * 1e4, 2),
                    "sigma_1min_pb": round(float(np.sqrt(v * 60)) * 1e4, 2),
                    "juste_valeur_modele": round(float(norm.cdf(r["x"] / np.sqrt(v * r["eff"]))), 3),
                    "marche_Up": {"achat": r["ub0"], "vente": r["ua0"]},
                    "flux_acheteur_1min": round(r["flow1"], 2), "flux_acheteur_5min": round(r["flow5"], 2),
                    "volume_5min_x_24h": round(r["vol_ratio"], 2)}
            for c in ("sol", "btc"):
                for tf in (1, 5, 15, 60):
                    i, closes = ind(bars[c], now, tf)
                    snap[f"{c.upper()}_{tf}m"] = i
                    if tf in (1, 15):
                        snap[f"{c.upper()}_{tf}m_10_clotures_pb"] = closes
            fh.write(json.dumps(snap, ensure_ascii=False) + "\n")
            truth.append({"id": snap["id"], "up": bool(r["w"]), "ub0": r["ub0"], "ua0": r["ua0"], "ua20": r["ua20"],
                          "da20": r["da20"], "fair": snap["juste_valeur_modele"], "s": r["s"].isoformat()})
json.dump(truth, open(D + "pilote_verite.json", "w"))
print("Up réels", np.mean([t["up"] for t in truth]))
