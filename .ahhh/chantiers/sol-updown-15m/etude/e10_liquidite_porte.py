"""Étape 10 : profondeur réelle pour 5 à 25 USD, dérive du prix pendant le délai, et taille de la porte de preuve."""
import numpy as np
import polars as pl
D = "/home/user/BroTrading/.ahhh/run/data/"
q = pl.read_parquet(D + "sol15m.parquet").filter((pl.col("t") == 120) & (pl.col("market_start_ts").dt.month() >= 11))
for usd in (5, 10, 25):
    out = []
    for s in ("up", "dn"):
        left = np.full(len(q), float(usd)); paid = np.zeros(len(q)); sh = np.zeros(len(q))
        for l in ("", "_01", "_02"):
            p = q[f"{s}_ask_price{l}"].fill_null(1.0).to_numpy(); z = q[f"{s}_ask_size{l}"].fill_null(0.0).to_numpy()
            k = np.minimum(left, z); sh += k / np.maximum(p, 1e-6); paid += k; left -= k
        a = q[f"{s}_ask_price"].fill_null(1.0).to_numpy(); full = left < 1e-9
        out.append((full.mean(), ((paid / np.maximum(sh, 1e-9)) - a)[full].mean() * 100))
    print(f"{usd:3d} USD servis en 3 niveaux : Up {out[0][0]:.1%} (surcoût {out[0][1]:.2f}c), Down {out[1][0]:.1%} (surcoût {out[1][1]:.2f}c)")
f = pl.read_parquet(D + "sol_feat.parquet").filter(pl.col("T").is_in([120, 300, 600])).drop_nulls(["ua0", "ub0", "ua10", "ua30", "ua60", "ub30"])
for T in (120, 300, 600):
    g = f.filter(pl.col("T") == T)
    print(f"T={T}: écart type du mouvement du prix demandé Up en 10 s / 30 s / 60 s :", *[f"{((g[f'ua{k}']-g['ua0']).std()*100):.1f}c" for k in (10, 30, 60)])
# Porte : capital papier W = prod(1 + lam * r), r = rendement net par dollar misé ; mélange de lam ; seuil 20.
rng = np.random.default_rng(1); lams = np.array([.01, .02, .04, .08])
def gate(edge, n, price=.5, cost=.02, sims=2000):
    w = rng.random((sims, n)) < price + cost + edge          # p vraie = coût complet + avantage net
    r = np.where(w, 1 / (price + cost) - 1, -1.0)
    W = np.exp(np.cumsum(np.log1p(r[..., None] * lams), axis=1)).mean(axis=2)
    hit = (W >= 20).any(axis=1); first = np.where(hit, (W >= 20).argmax(axis=1), n)
    return hit.mean(), np.median(first[hit]) if hit.any() else float("nan")
for e in (-.02, 0, .01, .02, .03, .05, .08):
    print(f"avantage net {e*100:+.0f} pt : porte franchie", *[f"n={n}: {gate(e, n)[0]:.1%}" for n in (300, 1000, 3000)], f"(médiane {gate(e, 3000)[1]:.0f} trades)")
