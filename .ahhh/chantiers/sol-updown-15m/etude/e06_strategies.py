"""Étape 6 : PnL net de règles simples, achat au prix demandé après un délai, frais compris, gardé jusqu'au
règlement. Un tour = au plus une position par règle (pas de double compte). Mise : 1 contrat ; rendement en % de
la mise. Apprentissage août-octobre, test novembre-21 décembre."""
import datetime as dt
import sys
import numpy as np
import polars as pl
from scipy.stats import norm

coin = sys.argv[1]
LAG = int(sys.argv[2]) if len(sys.argv) > 2 else 20
FEE = float(sys.argv[3]) if len(sys.argv) > 3 else 0.07
D = "/home/user/BroTrading/.ahhh/run/data/"
f = pl.read_parquet(D + f"{coin}_feat.parquet").filter(pl.col("T") >= 30).drop_nulls(
    ["ua0", "ub0", f"ua{LAG}", f"da{LAG}"]).filter(pl.col("x").is_not_nan())
v = 0.15 * f["v5"] + 0.35 * f["v15"] + 0.25 * f["v60"] + 0.15 * f["v240"] + 0.10 * f["v1440"]
f = f.with_columns(fair=pl.Series(norm.cdf((f["x"] / (v * f["eff"]).sqrt()).to_numpy())),
                   pm=(pl.col("ua0") + pl.col("ub0")) / 2)
cut = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
f = f.with_columns(test=pl.col("s") >= cut, au=pl.col(f"ua{LAG}"), ad=pl.col(f"da{LAG}"))
f = f.filter((pl.col("au") > 0) & (pl.col("ad") > 0))


def pnl(g, up):  # un seul achat par tour : le premier instant où la règle s'allume
    g = g.sort("s", "T").unique("s", keep="first", maintain_order=True)
    a = g["au" if up else "ad"].to_numpy(); win = (g["w"] if up else ~g["w"]).to_numpy().astype(float)
    ok = a < 1
    return (win - a - FEE * a * (1 - a))[ok], a[ok]


def show(name, up_rule, dn_rule):
    out = []
    for t in (False, True):
        parts = []
        for rule, up in ((up_rule, True), (dn_rule, False)):
            if rule is not None:
                parts.append(pnl(f.filter(rule & (pl.col("test") == t)), up))
        x = np.concatenate([p[0] for p in parts]); a = np.concatenate([p[1] for p in parts])
        if len(x) < 5:
            out.append("n<5"); continue
        out.append(f"n={len(x):5d} prix {a.mean():.2f} net/contrat {x.mean()*100:+.2f}c ±{x.std()/np.sqrt(len(x))*100:.2f}"
                   f" (rdt {x.sum()/a.sum()*100:+.1f}%)")
    print(f"{name:46s} | {out[0]} | {out[1]}")


T, pm, fair = pl.col("T"), pl.col("pm"), pl.col("fair")
print(f"== {coin} délai {LAG}s frais {FEE}·p(1-p) : règle | août-oct | nov-déc (test)")
for th in (0.02, 0.04, 0.06, 0.08, 0.12):
    show(f"valeur : juste valeur - prix > {th}", (fair - pl.col("ua0") > th) & T.is_between(30, 780),
         ((1 - fair) - pl.col("da0") > th) & T.is_between(30, 780))
for lo, hi in ((0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 0.97)):
    for a, b in ((60, 300), (300, 600), (600, 780), (780, 870)):
        show(f"favori {lo}-{hi}, T {a}-{b}", pm.is_between(lo, hi) & T.is_between(a, b),
             (1 - pm).is_between(lo, hi) & T.is_between(a, b))
for lo, hi in ((0.03, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 0.4)):
    show(f"outsider {lo}-{hi}, T 60-780", pm.is_between(lo, hi) & T.is_between(60, 780),
         (1 - pm).is_between(lo, hi) & T.is_between(60, 780))
show("contre le favori Up 0.6-0.8 (achat Down)", None, pm.is_between(0.6, 0.8) & T.is_between(60, 780))
show("contre le favori Down 0.6-0.8 (achat Up)", (1 - pm).is_between(0.6, 0.8) & T.is_between(60, 780), None)
for k in (5e-4, 1e-3, 2e-3):
    show(f"momentum BTC 1 min > {k*1e4:.0f} pb", (pl.col("b1") > k) & T.is_between(30, 600),
         (pl.col("b1") < -k) & T.is_between(30, 600))
    show(f"retournement BTC 1 min > {k*1e4:.0f} pb", (pl.col("b1") < -k) & T.is_between(30, 600),
         (pl.col("b1") > k) & T.is_between(30, 600))
show("toujours Up à 30 s", T == 30, None); show("toujours Down à 30 s", None, T == 30)
show("tendance 60 min à 30 s", (pl.col("r60") > 0) & (T == 30), (pl.col("r60") < 0) & (T == 30))
show("contre tendance 60 min à 30 s", (pl.col("r60") < 0) & (T == 30), (pl.col("r60") > 0) & (T == 30))
