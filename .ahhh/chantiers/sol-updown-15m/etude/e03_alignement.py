"""Étape 3 : à quelle seconde correspond une ligne Chainlink de 10 s ? (début ou fin de barre)"""
import glob
import polars as pl
D = "/home/user/BroTrading/.ahhh/run/data/"
c = pl.concat([pl.read_parquet(f, columns=["ts", "price", "twap_60s"]) for f in sorted(
    glob.glob(D + "updown10s/data/*/chainlink.sol_*"))]).unique("ts").sort("ts")
r = pl.read_parquet(D + "sol15m.parquet").group_by("condition_id").agg(
    pl.col("market_start_ts").first().alias("s"), pl.col("winning_outcome").first().alias("w")).drop_nulls("w")
for lag in (-20, -10, 0, 10):
    x = r.with_columns(a=pl.col("s") + pl.duration(seconds=lag), z=pl.col("s") + pl.duration(seconds=900 + lag))
    x = x.join(c.select(a=pl.col("ts"), pa=pl.col("twap_60s")), on="a").join(
        c.select(z=pl.col("ts"), pz=pl.col("twap_60s")), on="z")
    print("décalage", lag, len(x), round(((x["pz"] >= x["pa"]) == (x["w"] == "Up")).mean(), 4))
# la TWAP affichée reproduit-elle la moyenne des prix ? (moyenne des 6 dernières lignes)
c = c.with_columns(m0=pl.col("price").rolling_mean(6), m1=pl.col("price").rolling_mean(6).shift(1))
for k in ("m0", "m1"):
    print(k, "écart type (pb) à la TWAP", c.select(((pl.col(k) / pl.col("twap_60s") - 1) * 1e4).std()).item())
# corrélation avec Binance : quel décalage colle le mieux ?
b = pl.concat([pl.read_parquet(f, columns=["ts", "instrument_class", "mid_close"]).filter(
    pl.col("instrument_class") == "spot").select("ts", bn="mid_close") for f in sorted(
    glob.glob(D + "updown10s/data/*/binance.sol_*"))]).unique("ts").sort("ts")
j = b.join(c.select("ts", "price"), on="ts").with_columns(
    rb=pl.col("bn").log().diff(), rc=pl.col("price").log().diff())
for k in (-2, -1, 0, 1, 2):
    print("corr(ret Binance[t], ret Chainlink[t+%d])" % k, round(j.select(pl.corr("rb", pl.col("rc").shift(-k))).item(), 3))
print("écart Binance spot / Chainlink (pb) quantiles", j.select(((pl.col("bn") / pl.col("price") - 1) * 1e4)).to_series().quantile(0.05), j.select(((pl.col("bn") / pl.col("price") - 1) * 1e4)).to_series().median(), j.select(((pl.col("bn") / pl.col("price") - 1) * 1e4)).to_series().quantile(0.95))
