"""Étude SOL 15 min, étape 2 : quelle règle de règlement reproduit les issues réelles ?"""
import glob
import polars as pl

D = "/home/user/BroTrading/.ahhh/run/data/"
c = pl.concat([pl.read_parquet(f, columns=["ts", "price", "twap_60s", "twap_30s"]) for f in sorted(
    glob.glob(D + "updown10s/data/*/chainlink.sol_*"))]).unique("ts").sort("ts")
b = pl.concat([pl.read_parquet(f, columns=["ts", "instrument_class", "mid_close"]).filter(
    pl.col("instrument_class") == "spot") for f in sorted(glob.glob(D + "updown10s/data/*/binance.sol_*"))])
b = b.select(ts=pl.col("ts") + pl.duration(seconds=10), bn=pl.col("mid_close")).unique("ts")
r = pl.read_parquet(D + "sol15m.parquet").group_by("condition_id").agg(
    pl.col("market_start_ts").first().alias("s"), pl.col("winning_outcome").first().alias("w")).drop_nulls("w")
r = r.with_columns(e=pl.col("s") + pl.duration(minutes=15))
j = (r.join(c.rename({"ts": "s", "price": "ps", "twap_60s": "t60s", "twap_30s": "t30s"}), on="s", how="left")
     .join(c.rename({"ts": "e", "price": "pe", "twap_60s": "t60e", "twap_30s": "t30e"}), on="e", how="left")
     .join(b.rename({"ts": "s", "bn": "bs"}), on="s", how="left")
     .join(b.rename({"ts": "e", "bn": "be"}), on="e", how="left"))
print("tours réglés", len(r), "Up", r["w"].eq("Up").mean())
for (a, z) in [("ps", "pe"), ("t60s", "t60e"), ("ps", "t60e"), ("t30s", "t30e"), ("bs", "be")]:
    x = j.drop_nulls([a, z]).with_columns(ok=((pl.col(z) >= pl.col(a)) == (pl.col("w") == "Up")),
                                          m=pl.col("s").dt.strftime("%m"))
    print(a, z, len(x), "accord global", round(x["ok"].mean(), 4),
          x.group_by("m").agg(pl.col("ok").mean().round(4)).sort("m").rows())
x = j.drop_nulls(["t60s", "t60e"])
print("égalités exactes twap", x.filter(pl.col("t60s") == pl.col("t60e")).shape[0])
bad = x.filter((pl.col("t60e") >= pl.col("t60s")) != (pl.col("w") == "Up")).with_columns(
    d=((pl.col("t60e") / pl.col("t60s") - 1) * 1e4).round(2))
print("désaccords twap", len(bad), bad.select("s", "w", "d").sort("s").tail(8).rows())
