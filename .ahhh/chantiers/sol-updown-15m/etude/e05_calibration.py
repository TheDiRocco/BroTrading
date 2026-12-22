"""Étape 5 : le marché est-il calibré ? Une juste valeur ou un modèle ML fait-il mieux ?
Apprentissage : août à octobre 2026. Test : 1er novembre au 21 décembre 2026 (jamais vu)."""
import sys
import datetime as dt
import numpy as np
import polars as pl
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

coin = sys.argv[1] if len(sys.argv) > 1 else "sol"
D = "/home/user/BroTrading/.ahhh/run/data/"
f = pl.read_parquet(D + f"{coin}_feat.parquet").filter(
    pl.col("ua0").is_not_null() & pl.col("ub0").is_not_null() & pl.col("x").is_not_nan())
f = f.filter((pl.col("ua0") < 1) & (pl.col("ub0") > 0)).with_columns(pm=(pl.col("ua0") + pl.col("ub0")) / 2,
                                                                    spread=pl.col("ua0") - pl.col("ub0"))
cut = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
feats = ["z", "r1", "r5", "r15", "r60", "b1", "b5", "b15", "flow1", "flow5", "vol_ratio", "basis"]


def logit(p):
    p = np.clip(p, 1e-3, 1 - 1e-3); return np.log(p / (1 - p))


def score(p, y):
    p = np.clip(p, 1e-3, 1 - 1e-3)
    return np.mean((p - y) ** 2), -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))


print("T  n_test spread | Brier marché / juste valeur / JV calibrée / ML / marché+ML | gain Brier marché+ML ± err.type")
rows = []
for T in (0, 30, 60, 120, 180, 300, 420, 540, 660, 720, 780, 840, 870):
    g = f.filter(pl.col("T") == T)
    v = 0.15 * g["v5"] + 0.35 * g["v15"] + 0.25 * g["v60"] + 0.15 * g["v240"] + 0.10 * g["v1440"]
    z = (g["x"] / (v * g["eff"]).sqrt()).to_numpy()
    X = np.column_stack([np.clip(np.nan_to_num(z), -8, 8)] + [np.nan_to_num(g[c].to_numpy()) for c in feats[1:]])
    y = g["w"].to_numpy().astype(float); tr = (g["s"] < cut).to_numpy(); te = ~tr
    pm = g["pm"].to_numpy(); fair = norm.cdf(X[:, 0])
    cal = LogisticRegression(C=1e6).fit(X[tr][:, :1], y[tr]).predict_proba(X[:, :1])[:, 1]
    sc = StandardScaler().fit(X[tr]); Xs = np.clip(sc.transform(X), -5, 5)
    ml = LogisticRegression(C=0.05).fit(Xs[tr], y[tr]).predict_proba(Xs)[:, 1]
    Xm = np.column_stack([logit(pm), logit(cal), Xs[:, 1:] * 0.3])
    st = LogisticRegression(C=0.05).fit(Xm[tr], y[tr]).predict_proba(Xm)[:, 1]
    b = [score(p[te], y[te])[0] for p in (pm, fair, cal, ml, st)]
    d = (pm[te] - y[te]) ** 2 - (st[te] - y[te]) ** 2
    print(f"{T:3d} {te.sum():5d} {g['spread'].to_numpy()[te].mean():.4f} | " + " ".join(f"{x:.4f}" for x in b)
          + f" | {d.mean()*1e4:+.1f}e-4 ± {d.std()/np.sqrt(len(d))*1e4:.1f}")
    rows.append((T, pm[te], y[te]))
print("\nCalibration du marché (test, tous T de 60 à 780 s confondus) : tranche de prix, n, prix moyen, fréquence Up")
pm = np.concatenate([r[1] for r in rows if 60 <= r[0] <= 780]); y = np.concatenate([r[2] for r in rows if 60 <= r[0] <= 780])
for a in np.arange(0, 1, 0.1):
    k = (pm >= a) & (pm < a + 0.1)
    if k.sum():
        print(f"{a:.1f}-{a+.1:.1f} {k.sum():6d} {pm[k].mean():.3f} {y[k].mean():.3f} écart {y[k].mean()-pm[k].mean():+.3f}")
