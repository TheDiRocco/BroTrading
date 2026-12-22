"""Étape 8 : le retour à la moyenne à l'ouverture du tour est-il rentable contre les vraies cotes ?
Règle : à T, acheter le côté opposé au mouvement passé (15 min, 60 min) s'il dépasse k sigmas. Grille courte
annoncée d'avance : 2 horizons x 3 seuils x 2 instants. Frais : a·p(1-p), a = 0,02 (SOL depuis le 20/11, doublé
par Jupiter) et 0,07 (ancien barème). Délai 20 s."""
import datetime as dt
import sys
import numpy as np
import polars as pl
coin = sys.argv[1]; LAG = 20
D = "/home/user/BroTrading/.ahhh/run/data/"
f = pl.read_parquet(D + f"{coin}_feat.parquet").drop_nulls(["ua0", "ub0", f"ua{LAG}", f"da{LAG}"])
f = f.with_columns(sig=(0.4 * pl.col("v60") + 0.3 * pl.col("v240") + 0.3 * pl.col("v1440")).sqrt())
periods = [("août-oct", dt.datetime(2026, 8, 1, tzinfo=dt.UTC), dt.datetime(2026, 11, 1, tzinfo=dt.UTC)),
           ("nov-déc", dt.datetime(2026, 11, 1, tzinfo=dt.UTC), dt.datetime(2027, 1, 1, tzinfo=dt.UTC))]
for T in (30, 120):
    for h, secs in (("r15", 900), ("r60", 3600)):
        for k in (0.0, 1.0, 1.5):
            line = f"{coin} T={T:3d} {h} k={k:.1f}"
            for name, a, b in periods:
                g = f.filter((pl.col("T") == T) & (pl.col("s") >= a) & (pl.col("s") < b))
                m = (g[h] / (g["sig"] * secs ** 0.5)).to_numpy()
                up, dn = m < -k, m > k
                w = g["w"].to_numpy(); au, ad = g[f"ua{LAG}"].to_numpy(), g[f"da{LAG}"].to_numpy()
                win = np.where(up, w, ~w).astype(float); px = np.where(up, au, ad); ok = (up | dn) & (px < 1) & (px > 0)
                x = win[ok] - px[ok]; q = px[ok] * (1 - px[ok]); se = x.std() / np.sqrt(ok.sum())
                line += (f" | {name} n={ok.sum():4d} gagne {win[ok].mean():.3f} payé {px[ok].mean():.3f} net a=.02 "
                         f"{(x - .02*q).mean()*100:+.2f}c a=.07 {(x - .07*q).mean()*100:+.2f}c ±{se*100:.2f}")
            print(line)
