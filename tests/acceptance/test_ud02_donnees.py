"""UD-02 : bougies des bourses, indicateurs aux formules de TradingView, juste valeur sur moyenne de 60 s.

- Coinbase d'abord, Kraken en secours, jamais un mélange des deux dans une même lecture.
- Des données vieilles, trouées ou absurdes sont refusées : jamais une valeur devinée.
- Indicateurs comparés à ceux de Nautilus (Wilder), écrits par d'autres.
- Aucune minute postérieure à la décision n'entre dans le calcul.
Aucun appel réseau : doublure `httpx.MockTransport` dans `brotrading.net.TRANSPORT`.
"""

from __future__ import annotations

import math
import random
from email.utils import formatdate

import httpx
import pytest

NOW = 1_797_967_920.0  # 120 s après le début d'un tour (multiple de 900 + 120)
START = 1_797_967_800


def _walk(n: int, secs: int, end: float, seed: int = 7, price: float = 57.0) -> list[list[float]]:
    """`n` bougies closes ou en cours, format Coinbase [temps, bas, haut, ouverture, clôture, volume]."""
    rng = random.Random(seed)
    first = int(end // secs) * secs - (n - 1) * secs
    rows, last = [], price
    for i in range(n):
        o = last
        c = o * math.exp(rng.gauss(0, 0.0004 * math.sqrt(secs / 60)))
        h, low = max(o, c) * 1.0002, min(o, c) * 0.9998
        rows.append([first + i * secs, round(low, 4), round(h, 4), round(o, 4), round(c, 4), 100.0 + i % 7])
        last = c
    return rows


class Bourses:
    """Coinbase et Kraken en doublure ; `down` rend une source muette, `age` vieillit ses bougies, `skew`
    décale l'horloge des bourses. Comme le vrai Coinbase (mesuré le 2026-12-22), une demande de bougies sans
    bornes rend une copie en cache vieille de 250 s."""

    def __init__(
        self, down: tuple[str, ...] = (), age: float = 0.0, hole: int = 0, skew: float = 0.0
    ) -> None:
        self.down, self.age, self.hole, self.skew, self.calls = down, age, hole, skew, []

    def handle(self, request: httpx.Request) -> httpx.Response:
        response = self._answer(request)
        response.headers["Date"] = formatdate(NOW + self.skew, usegmt=True)
        return response

    def _answer(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        self.calls.append((host, path, dict(request.url.params)))
        source = "coinbase" if "coinbase" in host else "kraken"
        if source in self.down:
            return httpx.Response(503, json={"message": "en panne"})
        asset = "BTC" if "BTC" in str(request.url) or "XBT" in str(request.url) else "SOL"
        price = 57.0 if asset == "SOL" else 45_000.0
        if source == "coinbase":
            if path.endswith("/ticker"):
                return httpx.Response(200, json={"price": str(price * 1.001), "time": "2026-12-22T19:32:00Z"})
            secs = int(request.url.params["granularity"])
            bounded = {"start", "end"} <= set(request.url.params)
            rows = _walk(300, secs, NOW - self.age - (0 if bounded else 250), price=price)[::-1]
            if self.hole and secs == 60:
                rows = rows[:2] + rows[2 + self.hole :]
            return httpx.Response(200, json=rows)
        if path.endswith("/Ticker"):
            return httpx.Response(200, json={"error": [], "result": {"X": {"c": [str(price * 1.001), "1"]}}})
        secs = int(request.url.params["interval"]) * 60
        rows = [
            [t, str(o), str(h), str(low), str(c), str(c), str(v), 9]
            for t, low, h, o, c, v in _walk(400, secs, NOW - self.age, price=price)
        ]
        return httpx.Response(200, json={"error": [], "result": {"X": rows, "last": rows[-1][0]}})


@pytest.fixture
def bourses(monkeypatch):
    import brotrading.net as net

    def _use(**kwargs) -> Bourses:
        double = Bourses(**kwargs)
        monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(double.handle))
        return double

    return _use


# --- sources --------------------------------------------------------------------------------------


def test_coinbase_donne_sol_et_btc_sur_quatre_durees(bourses):
    from brotrading.updown.prices import PriceFeed

    double = bourses()
    view = PriceFeed().fetch(NOW)
    assert view.source == "coinbase"
    assert set(view.candles) == {(a, s) for a in ("SOL", "BTC") for s in (60, 300, 900, 3600)}
    first, last = view.candles["SOL", 60][0], view.candles["SOL", 60][-1]
    assert first.ts < last.ts, "bougies dans l'ordre du temps"
    assert last.low <= min(last.open, last.close) and last.high >= max(last.open, last.close)
    assert view.price["SOL"] == pytest.approx(57.057)
    assert all("kraken" not in host for host, _, _ in double.calls)


def test_kraken_prend_le_relais_sans_melange(bourses):
    from brotrading.updown.prices import PriceFeed

    bourses(down=("coinbase",))
    view = PriceFeed().fetch(NOW)
    assert view.source == "kraken"
    assert view.price["SOL"] == pytest.approx(57.057) and len(view.candles["BTC", 3600]) >= 150


def test_aucune_source_est_une_erreur_claire(bourses):
    from brotrading.updown.prices import DataError, PriceFeed

    bourses(down=("coinbase", "kraken"))
    with pytest.raises(DataError) as info:
        PriceFeed().fetch(NOW)
    assert "coinbase" in str(info.value) and "kraken" in str(info.value)


@pytest.mark.parametrize(
    "kwargs", [{"age": 400.0}, {"hole": 12, "down": ("kraken",)}, {"skew": 90.0}, {"skew": -90.0}]
)
def test_donnees_vieilles_ou_trouees_refusees(bourses, kwargs):
    from brotrading.updown.prices import DataError, PriceFeed

    bourses(**kwargs)
    with pytest.raises(DataError):
        PriceFeed().fetch(NOW)


# --- anti-futur -----------------------------------------------------------------------------------


def test_la_minute_en_cours_et_le_futur_sont_ecartes(bourses):
    from brotrading.updown.prices import PriceFeed

    bourses()
    view = PriceFeed().fetch(NOW)
    assert max(c.ts for c in view.candles["SOL", 60]) + 60 <= NOW, "minute en cours écartée"
    for (_, secs), candles in view.candles.items():
        assert all(c.ts < NOW for c in candles), secs


def test_bougies_fraiches_malgre_le_cache_de_coinbase(bourses):
    from brotrading.updown.prices import PriceFeed

    bourses(down=("kraken",))
    assert PriceFeed().fetch(NOW).candles["SOL", 60][-1].ts == NOW - 60


def test_bougie_longue_en_cours_faite_des_seules_minutes_closes():
    """U-O06 : au rejeu, la bougie de 15 min ouverte au début du tour se termine avec l'issue."""
    from brotrading.updown.prices import Candle, assemble

    def rows(secs, last_close):
        found = [Candle(t, o, h, low, c, v) for t, low, h, o, c, v in _walk(300, secs, NOW)]
        return [*found[:-1], Candle(found[-1].ts, found[-1].open, 99.0, 1.0, last_close, 1.0)]

    first, second = (assemble({s: rows(s, x) for s in (60, 300, 900, 3600)}, NOW) for x in (42.0, 77.0))
    assert first == second
    current = first[900][-1]
    assert current.ts == START and current.close == first[60][-1].close and current.high < 60


def test_prix_a_battre_est_la_minute_avant_le_debut(bourses):
    from brotrading.updown.prices import PriceFeed

    bourses()
    view = PriceFeed().fetch(NOW)
    candle = next(c for c in view.candles["SOL", 60] if c.ts == START - 60)
    expected = (candle.open + candle.high + candle.low + candle.close) / 4
    assert view.strike("SOL", START) == pytest.approx(expected)
    assert view.strike("SOL", START + 900) is None, "un tour futur n'a pas de prix à battre"


# --- indicateurs ----------------------------------------------------------------------------------


def _candles(n: int = 300, seed: int = 3):
    from brotrading.updown.prices import Candle

    return [Candle(t, o, h, low, c, v) for t, low, h, o, c, v in _walk(n, 60, NOW, seed=seed)]


def test_rsi_et_atr_egaux_a_nautilus_wilder():
    import nautilus_trader.indicators as ni

    from brotrading.updown.indicators import atr, rsi

    candles = _candles()
    ref_rsi = ni.RelativeStrengthIndex(14, ni.MovingAverageType.Wilder)
    ref_atr = ni.AverageTrueRange(14, ni.MovingAverageType.Wilder)
    for c in candles:
        ref_rsi.update_raw(c.close)
        ref_atr.update_raw(c.high, c.low, c.close)
    assert rsi([c.close for c in candles], 14) == pytest.approx(ref_rsi.value, abs=0.05)
    assert atr(candles, 14) == pytest.approx(ref_atr.value, rel=1e-3)


def test_macd_ema_bollinger_egaux_a_nautilus():
    import nautilus_trader.indicators as ni

    from brotrading.updown.indicators import bollinger, ema, macd

    closes = [c.close for c in _candles()]
    ref = ni.ExponentialMovingAverage(20)
    fast, slow = ni.ExponentialMovingAverage(12), ni.ExponentialMovingAverage(26)
    for x in closes:
        for indicator in (ref, fast, slow):
            indicator.update_raw(x)
    assert ema(closes, 20)[-1] == pytest.approx(ref.value, rel=1e-6)
    line, signal = macd(closes)
    assert line == pytest.approx(fast.value - slow.value, abs=1e-6)
    assert abs(signal) < abs(line) + 1
    mid, width = bollinger(closes, 20, 2.0)
    mean = sum(closes[-20:]) / 20
    std = math.sqrt(sum((x - mean) ** 2 for x in closes[-20:]) / 20)
    assert (mid, width) == (pytest.approx(mean), pytest.approx(2 * std))


def test_adx_monte_en_tendance_et_pas_en_bruit():
    from brotrading.updown.indicators import adx
    from brotrading.updown.prices import Candle

    steps = [50 + i * 0.1 for i in range(200)]
    trend = [Candle(i * 60, p, p + 0.12, p - 0.01, p + 0.1, 1) for i, p in enumerate(steps)]
    value, plus, minus = adx(trend, 14)
    assert value > 60 and plus > minus
    assert adx(_candles(), 14)[0] < 45


def test_trop_peu_de_bougies_donne_rien_pas_un_chiffre():
    from brotrading.updown.indicators import summary

    found = summary(_candles(10))
    assert found["RSI14"] is None and found["ADX14"] is None


# --- juste valeur ---------------------------------------------------------------------------------


def test_juste_valeur_moyenne_de_60_secondes():
    from brotrading.updown.fair import fair_value

    sigma = 0.0001  # par racine de seconde
    assert fair_value(0.0, sigma, 120) == pytest.approx(0.5)
    x = 0.002
    expected = 0.5 * (1 + math.erf(x / (sigma * math.sqrt(860 - 120)) / math.sqrt(2)))
    assert fair_value(x, sigma, 120) == pytest.approx(expected)
    assert fair_value(x, sigma, 600) > fair_value(x, sigma, 120) > 0.5
    assert fair_value(-x, sigma, 120) == pytest.approx(1 - expected)


@pytest.mark.parametrize(
    "args", [(0.0, 0.0, 120), (0.0, 0.0001, 850), (float("nan"), 0.0001, 120), (0.0, 0.0001, -1)]
)
def test_juste_valeur_refuse_ce_qu_elle_ne_sait_pas(args):
    from brotrading.updown.fair import fair_value

    assert fair_value(*args) is None
