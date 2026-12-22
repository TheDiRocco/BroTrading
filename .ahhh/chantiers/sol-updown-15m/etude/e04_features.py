"""Étape 4 : variables par (tour, instant de décision T), sans look-ahead, et juste valeur.

Strike K = TWAP 60 s de la ligne `début - 10 s` (99,76 % d'accord, e03). Règlement = TWAP de la ligne
`fin - 10 s`. Prix courant : dernière valeur Chainlink arrivée à T, prolongée par le rendement Binance spot.
Variance de la moyenne finale : temps effectif 860 - T avant 840 s ; dans la dernière minute, la part déjà
moyennée est connue.
"""
import glob
import sys
import numpy as np
import polars as pl

D = "/home/user/BroTrading/.ahhh/run/data/"
coin = sys.argv[1] if len(sys.argv) > 1 else "sol"
grid_c = pl.concat([pl.read_parquet(f, columns=["ts", "price", "twap_60s"]) for f in sorted(
    glob.glob(D + f"updown10s/data/*/chainlink.{coin}_*"))]).unique("ts").sort("ts")


def binance(c, kind):
    return pl.concat([pl.read_parquet(f, columns=["ts", "instrument_class", "mid_close", "quote_volume",
                                                  "taker_buy_quote_volume"]).filter(
        pl.col("instrument_class") == kind).drop("instrument_class") for f in sorted(
        glob.glob(D + f"updown10s/data/*/binance.{c}_*"))]).unique("ts").sort("ts")


q = pl.read_parquet(D + f"{coin}15m.parquet")
t0 = q["ts"].min().replace(hour=0, minute=0, second=0)
n = int((q["ts"].max() - t0).total_seconds() // 10) + 200


def series(df, col):
    out = np.full(n, np.nan)
    i = ((df["ts"] - t0).dt.total_seconds() // 10).to_numpy()
    v = df[col].cast(pl.Float64).to_numpy()
    ok = (i >= 0) & (i < n)
    out[i[ok]] = v[ok]
    return out


def ffill(a, limit=6):
    a = a.copy()
    for _ in range(limit):
        m = np.isnan(a[1:]) & ~np.isnan(a[:-1])
        if not m.any():
            break
        a[1:][m] = a[:-1][m]
    return a


cl, tw = ffill(series(grid_c, "price")), ffill(series(grid_c, "twap_60s"))
sp = binance(coin, "spot")
pe = binance(coin, "perp")
bsp, bpe = ffill(series(sp, "mid_close")), ffill(series(pe, "mid_close"))
btc = ffill(series(binance("btc" if coin == "sol" else "sol", "perp"), "mid_close"))
qv, tb = np.nan_to_num(series(pe, "quote_volume")), np.nan_to_num(series(pe, "taker_buy_quote_volume"))
lr = np.diff(np.log(bpe), prepend=np.nan)          # rendements 10 s du perpétuel
lr6 = np.full(n, np.nan); lr6[6:] = np.log(bpe[6:] / bpe[:-6])


def rolling(x, w):  # moyenne des w dernières valeurs, bornes comprises
    c = np.cumsum(np.nan_to_num(x)); k = np.cumsum(~np.isnan(x))
    s = c.copy(); s[w:] -= c[:-w]; m = k.astype(float).copy(); m[w:] -= k[:-w]
    return np.where(m > w * 0.5, s / np.maximum(m, 1), np.nan)


# variance par seconde, estimée sur des rendements 60 s (moins de bruit de tick que 10 s)
v = {w: rolling(lr6 ** 2, w * 6) / 60 for w in (5, 15, 60, 240, 1440)}
rounds = q.group_by("condition_id").agg(pl.col("market_start_ts").first(), pl.col("winning_outcome").first()
                                        ).drop_nulls().sort("market_start_ts")
rs = ((rounds["market_start_ts"] - t0).dt.total_seconds() // 10).to_numpy().astype(int)
frames = []
for T in list(range(0, 900, 30)) + [880, 890]:
    i = rs + T // 10 - 1                # dernière barre finie à T
    K = tw[rs - 1]
    s_now = cl[i - 1] * bsp[i] / bsp[i - 1]
    if T <= 840:
        mean, eff = s_now, 860.0 - T
    else:
        u = T - 840
        past = np.nanmean(np.stack([cl[i - 1 - k] for k in range(max(u // 10, 1))]), axis=0)
        mean, eff = (u * past + (60 - u) * s_now) / 60, (60 - u) ** 3 / (3 * 3600)
    d = {"s": rounds["market_start_ts"], "w": rounds["winning_outcome"] == "Up", "T": np.full(len(rs), T),
         "x": np.log(mean / K), "eff": np.full(len(rs), eff),
         "r1": np.log(bpe[i] / bpe[i - 6]), "r5": np.log(bpe[i] / bpe[i - 30]),
         "r15": np.log(bpe[i] / bpe[i - 90]), "r60": np.log(bpe[i] / bpe[i - 360]),
         "b1": np.log(btc[i] / btc[i - 6]), "b5": np.log(btc[i] / btc[i - 30]),
         "b15": np.log(btc[i] / btc[i - 90]),
         "flow1": (2 * rolling(tb, 6) - rolling(qv, 6))[i] / np.maximum(rolling(qv, 6)[i], 1),
         "flow5": (2 * rolling(tb, 30) - rolling(qv, 30))[i] / np.maximum(rolling(qv, 30)[i], 1),
         "vol_ratio": rolling(qv, 30)[i] / np.maximum(rolling(qv, 1440)[i], 1),
         "basis": np.log(bpe[i] / bsp[i])}
    d.update({f"v{w}": a[i] for w, a in v.items()})
    frames.append(pl.DataFrame(d))
f = pl.concat(frames)
m = q.select("market_start_ts", "t", "up_bid_price", "up_bid_size", "up_ask_price", "up_ask_size",
             "dn_bid_price", "dn_ask_price", "dn_ask_size", "up_quote_age_ms")
for lag in (0, 10, 20, 30, 60):
    k = m.select(s="market_start_ts", T=(pl.col("t") - lag).cast(pl.Int64),
                 **{f"ua{lag}": "up_ask_price", f"ub{lag}": "up_bid_price", f"da{lag}": "dn_ask_price",
                    f"db{lag}": "dn_bid_price", f"uas{lag}": "up_ask_size", f"das{lag}": "dn_ask_size"})
    f = f.with_columns(pl.col("T").cast(pl.Int64)).join(k, on=["s", "T"], how="left")
f.write_parquet(D + f"{coin}_feat.parquet")
print(f.shape, f.null_count().select("ua0", "x", "v15").row(0), f["s"].min(), f["s"].max())
