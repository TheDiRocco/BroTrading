"""UD-03 : l'instantané donné au LLM.

Des nombres seulement, relatifs au prix à battre ; aucune date, aucun texte extérieur, aucune donnée
postérieure à la décision ; le même code sert en direct et au rejeu.
"""

from __future__ import annotations

import json
import math

import pytest
from test_ud02_donnees import NOW, START, _walk  # mêmes bougies


def _view(**changes):
    from brotrading.updown.prices import Candle, MarketView, assemble

    candles = {}
    for asset, price in (("SOL", 57.0), ("BTC", 45_000.0)):
        frames = {
            secs: [Candle(t, o, h, low, c, v) for t, low, h, o, c, v in _walk(300, secs, NOW, price=price)]
            for secs in (60, 300, 900, 3600)
        }
        candles.update({(asset, secs): rows for secs, rows in assemble(frames, NOW).items()})
    price = {a: candles[a, 60][-1].close for a in ("SOL", "BTC")}
    return MarketView(**{"source": "coinbase", "at": NOW, "candles": candles, "price": price, **changes})


def _top(**changes):
    from brotrading.updown.snapshot import Quotes

    base = {"bid": 0.52, "ask": 0.54, "ask_up": 0.54, "ask_down": 0.48, "depth_up": 80.0, "depth_down": 60.0}
    base |= {"top_up": 12.0, "top_down": 9.0}
    return Quotes(**{**base, **changes})


def test_instantane_complet_et_numerique():
    from brotrading.updown.snapshot import build

    snap = build(START, NOW, _view(), _top(), fee_rate=0.07)
    data = snap.data
    assert data["tour"]["ecoule_s"] == 120 and data["tour"]["reste_s"] == 780
    assert data["marche"]["prix_milieu_Up"] == pytest.approx(0.53)
    assert 0 < data["juste_valeur_Up"] < 1 and snap.market == pytest.approx(0.53)
    assert snap.fair == pytest.approx(data["juste_valeur_Up"], abs=1e-3)
    for asset in ("SOL", "BTC"):
        for frame in ("1m", "5m", "15m", "60m"):
            block = data[asset][frame]
            assert {"RSI14", "MACD_hist_pb", "vs_EMA20_pb", "ATR14_pb", "ADX14", "BB_pos"} <= set(block)
    assert len(data["SOL"]["1m"]["dernieres_clotures_pb"]) >= 20

    def leaves(node):
        for value in node.values() if isinstance(node, dict) else node:
            yield from leaves(value) if isinstance(value, (dict, list)) else [value]

    assert all(v is None or isinstance(v, (int, float)) for v in leaves(data)), "nombres seulement"
    assert all(math.isfinite(v) for v in leaves(data) if v is not None)
    text = snap.text()
    assert json.loads(text) == json.loads(json.dumps(data))
    assert len(text) < 9_000, "environ 3 000 jetons au plus"


def test_ni_date_ni_prix_absolu():
    """Le modèle ne doit pas pouvoir reconnaître la période rejouée : multiplier tous les prix par 3 et
    décaler le temps d'un nombre entier de jours ne change pas un octet."""
    from brotrading.updown.prices import Candle
    from brotrading.updown.snapshot import build

    view, shift = _view(), 40 * 86_400
    moved = {
        key: tuple(
            Candle(c.ts + shift, 3 * c.open, 3 * c.high, 3 * c.low, 3 * c.close, c.volume) for c in rows
        )
        for key, rows in view.candles.items()
    }
    other = _view(candles=moved, price={a: 3 * p for a, p in view.price.items()}, at=NOW + shift)
    masked = build(START + shift, NOW + shift, other, _top(), 0.07)
    assert masked.text() == build(START, NOW, view, _top(), 0.07).text()


def test_aucune_donnee_future():
    """Ajouter des bougies postérieures à la décision ne change pas un octet de l'instantané."""
    from brotrading.updown.prices import Candle, assemble
    from brotrading.updown.snapshot import build

    view, later = _view(), {}
    for asset in ("SOL", "BTC"):
        frames = {
            secs: [
                *view.candles[asset, secs],
                *(Candle(int(NOW) + secs * k, 99, 99, 99, 99, 1) for k in range(30)),
            ]
            for secs in (60, 300, 900, 3600)
        }
        later.update({(asset, secs): rows for secs, rows in assemble(frames, NOW).items()})
    with_future = build(START, NOW, _view(candles=later), _top(), 0.07)
    assert with_future.text() == build(START, NOW, view, _top(), 0.07).text()


def test_retour_a_la_moyenne_mesure_en_ecarts_types():
    from brotrading.updown.snapshot import build

    snap = build(START, NOW, _view(), _top(), fee_rate=0.07)
    assert snap.hour_move is not None and abs(snap.hour_move) < 6
    assert snap.data["SOL"]["mouvement_60min_en_ecarts_types"] == pytest.approx(snap.hour_move, abs=0.01)


def test_sans_prix_a_battre_pas_d_instantane():
    from brotrading.updown.prices import DataError
    from brotrading.updown.snapshot import build

    with pytest.raises(DataError):
        build(START + 900, NOW, _view(), _top(), fee_rate=0.07)


def test_la_consigne_dit_les_regles_et_rien_de_secret():
    from brotrading.updown.snapshot import PROMPT_VERSION, SYSTEM

    for word in ("60 secondes", "Up", "Down", "prix du marché", "abst"):
        assert word in SYSTEM
    assert PROMPT_VERSION and len(SYSTEM) < 6_000
