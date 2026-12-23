"""UD-12 : l'analyse technique (`self.ta`) lit les bourses, plus TradingView (U-D11).

- Même API pour les stratégies : `latest("SOLUSDT")` rend `status`, `recommendation`, `summary`, `indicators`.
- Bougies de Coinbase, puis de Kraken ; tous les intervalles de la configuration ; bougie en cours comprise.
- La note suit le principe de TradingView : votes des moyennes et des oscillateurs, seuils 0,1 et 0,5.
- La bibliothèque `tradingview-ta` a quitté le projet.
Doublure `httpx.MockTransport` ; aucun appel réseau.
"""

from __future__ import annotations

import datetime as dt
import math
import random
import time
from email.utils import formatdate
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
NOW = 1_797_967_920.0
GRAINS = {60, 300, 900, 3600, 21_600, 86_400}  # les seules durées que Coinbase accepte


class Bourses:
    """`trend` : dérive par seconde ; `known` : cryptos cotées ; `status` : panne commune ; `kraken` :
    erreur rendue avec un HTTP 200, à la façon de Kraken ; `late` : retard des bougies ; `ahead` : avance de
    l'heure du serveur sur le PC ; `bad` : bougie ajoutée."""

    def __init__(self, trend: float = 0.0, known: tuple[str, ...] = ("SOL", "BTC"), status: int = 200,
                 coinbase: int = 200, kraken: str = "", late: float = 0.0,
                 ahead: float | None = None, bad: list | None = None) -> None:  # fmt: skip
        self.trend, self.known, self.status, self.coinbase = trend, known, status, coinbase
        self.kraken, self.late, self.ahead, self.bad = kraken, late, ahead, bad
        self.calls: list[httpx.Request] = []

    def price(self, ts: float) -> float:
        return 57.0 * math.exp(self.trend * (ts - NOW) + 0.002 * math.sin(ts / 7000))

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        response = self.answer(request)
        if self.ahead is not None:
            response.headers["Date"] = formatdate(NOW + self.ahead, usegmt=True)
        return response

    def answer(self, request: httpx.Request) -> httpx.Response:
        if self.status != 200:
            return httpx.Response(self.status, json={})
        params = request.url.params
        if "coinbase" in request.url.host:
            asset = request.url.path.split("/")[2].removesuffix("-USD")
            if self.coinbase != 200 or asset not in self.known:
                status = 404 if self.coinbase == 200 else self.coinbase
                return httpx.Response(status, json={"message": "NotFound"})
            secs = int(params["granularity"])
            assert secs in GRAINS and {"start", "end"} <= set(params), "durée inconnue ou demande sans bornes"
            start, end = (time.mktime(time.strptime(params[k], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
                          for k in ("start", "end"))  # fmt: skip
            stamps = range(math.ceil(start / secs) * secs, int(end) + 1, secs)
            assert len(stamps) <= 300, "Coinbase refuse plus de 300 bougies"
            stamps = [ts for ts in stamps if ts <= NOW - self.late]
            rows = [self._row(ts, secs) for ts in stamps]
            if self.bad:
                rows = [row for row in rows if row[0] != self.bad[0]] + [self.bad]
            return httpx.Response(200, json=rows[::-1])
        if self.kraken:
            return httpx.Response(200, json={"error": [self.kraken]})
        pair = params["pair"].removesuffix("USD").replace("XBT", "BTC")
        if pair not in self.known:
            return httpx.Response(200, json={"error": ["EQuery:Unknown asset pair"]})
        secs = int(params["interval"]) * 60
        rows = [self._row(int(NOW // secs) * secs - k * secs, secs) for k in range(720)][::-1]
        rows = [row for row in rows if row[0] <= NOW - self.late]
        data = [[t, str(o), str(h), str(low), str(c), str(c), str(v), 5] for t, low, h, o, c, v in rows]
        return httpx.Response(200, json={"error": [], "result": {"X": data, "last": 1}})

    def _row(self, ts: int, secs: int) -> list[float]:
        o, c = self.price(ts), self.price(min(ts + secs, NOW))
        return [ts, min(o, c) * 0.999, max(o, c) * 1.001, o, c, 100.0]


@pytest.fixture
def lire(monkeypatch):
    import brotrading.net as net
    import brotrading.signals.bourses as bourses

    monkeypatch.setattr(bourses, "NOW", lambda: NOW)

    def _read(symbol: str = "SOLUSDT", interval: str = "1h", exchange: str = "BINANCE", **kwargs):
        double = Bourses(**kwargs)
        monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(double.handle))
        return bourses.fetch(symbol, exchange, "crypto", interval, 3.0), double

    return _read


def test_la_bibliotheque_a_quitte_le_projet():
    for name in ("pyproject.toml", "uv.lock"):
        assert "tradingview-ta" not in (ROOT / name).read_text("utf-8")
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text("utf-8")
        assert "tradingview_ta" not in text and "scanner.tradingview" not in text, path


@pytest.mark.parametrize("interval", ["1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1W", "1M"])
def test_chaque_intervalle_de_la_configuration_est_servi(lire, interval):
    data, double = lire(interval=interval)
    found = data["indicators"]
    assert found["close"] == pytest.approx(double.price(NOW), rel=1e-6), "la bougie en cours est comprise"
    assert found["RSI"] is not None and found["EMA20"] is not None and found["MACD.macd"] is not None
    assert len(double.calls) <= 6 and all("coinbase" in r.url.host for r in double.calls)


def test_indicateurs_egaux_a_nautilus(lire):
    import nautilus_trader.indicators as ni

    data, double = lire(interval="1h")
    last = int(NOW // 3600) * 3600
    rsi = ni.RelativeStrengthIndex(14, ni.MovingAverageType.Wilder)
    ema = ni.ExponentialMovingAverage(20)
    sma = ni.SimpleMovingAverage(50)
    for ts in range(last - 299 * 3600, last + 1, 3600):
        close = double.price(min(ts + 3600, NOW))
        for indicator in (rsi, ema, sma):
            indicator.update_raw(close)
    found = data["indicators"]
    assert found["RSI"] == pytest.approx(rsi.value, abs=0.05)
    assert found["EMA20"] == pytest.approx(ema.value, rel=1e-6)
    assert found["SMA50"] == pytest.approx(sma.value, rel=1e-6)


@pytest.mark.parametrize("trend, words", [(3e-7, ("BUY", "STRONG_BUY")), (-3e-7, ("SELL", "STRONG_SELL"))])
def test_recommandation_suit_la_tendance(lire, trend, words):
    summary = lire(trend=trend)[0]["summary"]
    assert summary["RECOMMENDATION"] in words
    assert summary["BUY"] + summary["SELL"] + summary["NEUTRAL"] >= 15


@pytest.mark.parametrize(
    "score, word",
    [(0.6, "STRONG_BUY"), (0.5, "BUY"), (0.2, "BUY"), (0.1, "NEUTRAL"), (0.0, "NEUTRAL"), (-0.1, "NEUTRAL"),
     (-0.2, "SELL"), (-0.5, "SELL"), (-0.6, "STRONG_SELL")],
)  # fmt: skip
def test_seuils_de_la_note(score, word):
    from brotrading.signals.bourses import rating

    assert rating(score) == word


@pytest.mark.parametrize("symbol", ["SOLUSDT", "SOLUSD", "SOLUSDC", "solusdt", "SOL-USD", "BTCUSD"])
def test_ecritures_courantes_d_un_symbole(lire, symbol):
    _, double = lire(symbol=symbol)
    assert double.calls[0].url.path == f"/products/{symbol[:3].upper()}-USD/candles"


def test_kraken_prend_le_relais_et_peut_etre_impose(lire):
    data, double = lire(symbol="BTCUSDT", coinbase=503)
    assert data["indicators"]["RSI"] is not None and "kraken" in double.calls[-1].url.host
    assert double.calls[-1].url.params["pair"] == "XBTUSD"
    _, double = lire(exchange="KRAKEN")
    assert all("kraken" in r.url.host for r in double.calls)


@pytest.mark.parametrize("symbol, word", [("NOPEUSDT", "NOPE"), ("AAPL", "dollars"), ("SOLEUR", "dollars")])
def test_symbole_inconnu_est_dit_clairement(lire, symbol, word):
    with pytest.raises(Exception, match=word):
        lire(symbol=symbol)


def test_statut_http_transmis_pour_la_pause_commune(lire):
    from brotrading.signals.ta import _http_status

    with pytest.raises(Exception) as info:  # noqa: B017, PT011 - le type est interne
        lire(status=429)
    assert _http_status(info.value) == 429


def test_une_seule_bourse_saturee_ne_suspend_pas_tout(lire):
    """Coinbase en 429 et symbole inconnu de Kraken : les autres symboles restent lisibles chez Kraken."""
    from brotrading.signals.ta import _http_status

    with pytest.raises(Exception, match="429") as info:
        lire(symbol="NOPEUSDT", coinbase=429)
    assert _http_status(info.value) is None


@pytest.mark.parametrize("error", ["EGeneral:Too many requests", "EAPI:Rate limit exceeded", "EService:Busy"])
def test_kraken_sature_en_http_200_suspend_les_lectures(lire, error):
    from brotrading.signals.ta import _http_status

    for kwargs in ({"exchange": "KRAKEN"}, {"coinbase": 503}):
        with pytest.raises(Exception, match="Kraken") as info:
            lire(kraken=error, **kwargs)
        assert _http_status(info.value) in (429, 503)


def test_le_delai_atteint_chaque_demande(lire):
    """F-042 : jamais de demande sans délai."""
    _, double = lire(interval="4h")
    for request in double.calls:
        limits = request.extensions["timeout"]
        assert all(0 < limits[name] <= 3.0 for name in ("connect", "read", "write", "pool")), limits


def test_reponse_au_goutte_a_goutte_coupee(monkeypatch):
    import brotrading.net as net
    import brotrading.signals.bourses as bourses

    class Gouttes(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(100):
                time.sleep(0.1)
                yield b" "

    drip = httpx.MockTransport(lambda _: httpx.Response(200, stream=Gouttes()))
    monkeypatch.setattr(net, "TRANSPORT", drip)
    start = time.monotonic()
    with pytest.raises(bourses.SourceError):
        bourses.fetch("SOLUSDT", "BINANCE", "crypto", "1h", 1.0)
    assert time.monotonic() - start < 2.5


def test_bougies_vieilles_refusees(lire):
    assert lire(interval="1m", late=600)[0]["indicators"]["RSI"] is not None
    with pytest.raises(Exception, match="vieille"):
        lire(interval="1m", late=7200)


def test_bougies_aberrantes_ignorees(lire):
    """Clôture négative, heure impossible : ni l'une ni l'autre n'entre dans le calcul."""
    for bad in ([int(NOW // 3600 - 3) * 3600, 1.0, 2.0, 1.0, -1e6, 5.0], [10**12, 1.0, 1e6, 1.0, 1e6, 5.0]):
        found = lire(bad=bad)[0]["indicators"]
        assert abs(found["EMA20"] / 57 - 1) < 0.01 and abs(found["close"] / 57 - 1) < 0.01, found


def test_horloge_du_pc_fausse_est_dite(lire):
    assert lire(ahead=2)[0]["summary"]["RECOMMENDATION"]
    for ahead in (3600, -3600):
        with pytest.raises(Exception, match="horloge"):
            lire(ahead=ahead)


def test_jeton_d_une_lettre(lire):
    _, double = lire(symbol="WUSDT", known=("W",))
    assert double.calls[0].url.path == "/products/W-USD/candles"


def _hasard(count: int, secs: int, start: int, seed: int = 7) -> list:
    from brotrading.updown.prices import Candle

    rng, price, rows = random.Random(seed), 57.0, []
    for k in range(count):
        o, price = price, price * math.exp(rng.gauss(0, 0.01))
        high, low = max(o, price) * (1 + rng.random() / 200), min(o, price) * (1 - rng.random() / 200)
        rows.append(Candle(start + k * secs, o, high, low, price, rng.random() * 100))
    return rows


def _groupe(interval: str, ts: int):
    day = dt.datetime.fromtimestamp(ts, dt.UTC)
    if interval == "1W":
        return day.isocalendar()[:2]
    if interval == "1M":
        return day.year, day.month
    return day.date(), (day.hour * 60 + day.minute) // {"30m": 30, "2h": 120, "4h": 240}[interval]


@pytest.mark.parametrize(
    "interval, secs", [("30m", 900), ("2h", 3600), ("4h", 3600), ("1W", 86_400), ("1M", 86_400)]
)
def test_bougies_composees_comme_un_calendrier(interval, secs):
    from brotrading.signals.bourses import compose

    rows = _hasard(400, secs, 1_750_032_000 + secs)  # un lundi à 0 h, plus une bougie : début partiel
    groups: dict = {}
    for row in rows:
        groups.setdefault(_groupe(interval, row.ts), []).append(row)
    expected = [
        (g[0].ts, g[0].open, max(c.high for c in g), min(c.low for c in g), g[-1].close,
         pytest.approx(sum(c.volume for c in g)))
        for g in list(groups.values())[1:]
    ]  # fmt: skip
    found = compose(rows[::-1], interval)
    assert [(c.ts, c.open, c.high, c.low, c.close, c.volume) for c in found] == expected


def test_oscillateurs_egaux_a_leur_definition():
    from brotrading.signals.bourses import analyse

    def stoch(rows):
        low, high = min(c.low for c in rows[-14:]), max(c.high for c in rows[-14:])
        return 100 * (rows[-1].close - low) / (high - low)

    def mean(values):
        return sum(values) / len(values)

    for seed in range(20):
        rows = _hasard(60, 3600, 0, seed)
        found = analyse(rows)["indicators"]
        typical = [(c.high + c.low + c.close) / 3 for c in rows[-20:]]
        spread = mean([abs(x - mean(typical)) for x in typical])
        middle = [(c.high + c.low) / 2 for c in rows]
        ks = [mean([stoch(rows[: 60 - j - k]) for k in range(3)]) for j in range(3)]
        expected = {
            "CCI20": (typical[-1] - mean(typical)) / (0.015 * spread),
            "Mom": rows[-1].close - rows[-11].close,
            "W.R": stoch(rows) - 100,
            "Stoch.K": ks[0],
            "Stoch.D": mean(ks),
            "AO": mean(middle[-5:]) - mean(middle[-34:]),
            "VWMA": sum(c.close * c.volume for c in rows[-20:]) / sum(c.volume for c in rows[-20:]),
            "change": (rows[-1].close / rows[-2].close - 1) * 100,
        }
        assert {k: found[k] for k in expected} == pytest.approx(expected, rel=1e-6, abs=1e-9)


@pytest.mark.parametrize("price", [57.13, 0.9999])
def test_prix_fige_ne_vote_pas(price):
    from brotrading.signals.bourses import analyse
    from brotrading.updown.prices import Candle

    summary = analyse([Candle(k * 3600, price, price, price, price, 10.0) for k in range(300)])["summary"]
    assert (summary["RECOMMENDATION"], summary["BUY"], summary["SELL"]) == ("NEUTRAL", 0, 0)


def test_trop_peu_de_bougies_n_est_pas_une_lecture():
    from brotrading.signals.bourses import analyse

    with pytest.raises(ValueError, match="trop peu"):
        analyse(_hasard(9, 3600, 0))
