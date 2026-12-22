"""Instantané d'un tour : tout ce que le LLM reçoit, et rien d'autre.

Des nombres seulement, relatifs au prix à battre (points de base) : ni date, ni prix absolu, ni texte venu
du réseau. Le LLM ne peut donc ni reconnaître une période rejouée, ni recevoir une instruction cachée.
Changer cet instantané ou la consigne change `PROMPT_VERSION`, et remet la preuve à zéro (`proof.py`).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

from brotrading.signals.hub import printable
from brotrading.updown.fair import fair_value
from brotrading.updown.indicators import summary, variance_per_sec, volume_ratio, vwap
from brotrading.updown.prices import ASSETS, DataError, MarketView
from brotrading.updown.rounds import Quotes

PROMPT_VERSION = "1"
FRAME_NAMES = {60: "1m", 300: "5m", 900: "15m", 3600: "60m"}
BARS = 150  # bougies utilisées par durée : le même nombre en direct et au rejeu
CLOSES = {60: 30, 300: 12, 900: 12, 3600: 12}
# Mélange des variances sur 5, 15, 60, 240 et 1 440 minutes, réglé sur août-octobre 2026 (e05).
VARIANCE_MIX = ((60, 5, 0.15), (60, 15, 0.35), (60, 60, 0.25), (60, 240, 0.15), (300, 288, 0.10))

SYSTEM = """\
Tu es un prévisionniste de probabilités. Un marché binaire « Up ou Down » porte sur SOL/USD, par tours de \
15 minutes.

Règle du tour
- Up gagne si la moyenne du prix sur les 60 secondes qui précèdent la fin du tour est supérieure ou égale \
au prix à battre, moyenne des 60 secondes qui précèdent son début. Sinon Down gagne.
- Tu estimes, à l'instant donné, la probabilité que Up gagne.

Ce que disent les données de 12 743 tours passés
- Le prix du marché est le meilleur prévisionniste connu : il bat une formule de volatilité et des modèles \
statistiques nourris des mêmes indicateurs. Pars de `marche.prix_milieu_Up`.
- `juste_valeur_Up` est la probabilité d'une marche aléatoire sans dérive ; elle est bien calibrée mais \
moins précise que le marché.
- Les signaux de tendance et de retournement usuels n'ont pas d'avantage démontré après coûts.
- S'écarter du marché de plus de 3 points est rare et demande plusieurs éléments indépendants et \
concordants. L'écart retenu est plafonné.

Lecture de l'instantané (JSON)
- Le prix à battre est estimé depuis une bourse : comptez 1 pb d'incertitude, parfois 5.
- `pb` = points de base (1 pb = 0,01 %). Les clôtures sont des écarts au prix courant, de la plus ancienne \
à la plus récente.
- `ecart_en_ecarts_types` = écart au prix à battre divisé par le mouvement typique d'ici la fin.
- `volume_x_moy20` compare la dernière bougie terminée à la moyenne des 20 précédentes.
- `profondeur_*_usd` = dollars offerts au meilleur prix.
- `null` = valeur inconnue.

Réponse
- `p_up` : ta probabilité, entre 0,01 et 0,99, au point près ou plus fin. Si rien ne justifie un écart, \
rends le prix du marché : l'abstention est la réponse normale.
- `confiance` : faible, moyenne ou forte, sur ton écart au marché.
- `raisons` : une à trois phrases courtes en français, chacune appuyée sur un nombre de l'instantané."""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "p_up": {"type": "number", "description": "Probabilité que Up gagne, entre 0.01 et 0.99."},
        "confiance": {"type": "string", "enum": ["faible", "moyenne", "forte"]},
        "raisons": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["p_up", "confiance", "raisons"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Forecast:
    p_up: float
    confidence: str
    reasons: tuple[str, ...]


def read_forecast(data: dict[str, Any]) -> Forecast | None:
    """La réponse du LLM, relue strictement ; None si elle n'est pas exploitable."""
    p, confidence, reasons = data.get("p_up"), data.get("confiance"), data.get("raisons")
    if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0.01 <= p <= 0.99:
        return None
    if confidence not in SCHEMA["properties"]["confiance"]["enum"] or not isinstance(reasons, list):
        return None
    return Forecast(float(p), confidence, tuple(printable(reason, 240) for reason in reasons[:3]))


@dataclass(frozen=True)
class Snapshot:
    data: dict[str, Any]
    market: float
    fair: float
    hour_move: float | None

    def text(self) -> str:
        return json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))


def _variance(view: MarketView, asset: str) -> float | None:
    """Variance par seconde ; None s'il manque une fenêtre."""
    total = 0.0
    for secs, count, weight in VARIANCE_MIX:
        found = variance_per_sec(view.candles.get((asset, secs), ()), secs, count)
        if found is None:
            return None
        total += weight * found
    return total if total > 0 else None


def _hour_sigma(view: MarketView, asset: str) -> float | None:
    parts = [(60, 60, 0.4), (60, 240, 0.3), (300, 288, 0.3)]
    values = [variance_per_sec(view.candles.get((asset, secs), ()), secs, count) for secs, count, _ in parts]
    if any(v is None for v in values):
        return None
    total = sum(v * weight for v, (_, _, weight) in zip(values, parts, strict=True) if v is not None)
    return math.sqrt(total) if total > 0 else None


def _move(view: MarketView, asset: str, minutes: int, sigma: float | None) -> float | None:
    """Mouvement des `minutes` dernières minutes, en écarts types."""
    closed = view.candles.get((asset, 60), ())
    target = closed[-1].ts - 60 * minutes if closed else 0
    past = next((c for c in reversed(closed) if c.ts <= target), None)
    if past is None or sigma is None or past.ts < target - 300:
        return None
    return round(math.log(closed[-1].close / past.close) / (sigma * math.sqrt(60 * minutes)), 2)


def _asset(view: MarketView, asset: str) -> dict[str, Any]:
    price, sigma = view.price[asset], _hour_sigma(view, asset)
    block: dict[str, Any] = {
        "mouvement_15min_en_ecarts_types": _move(view, asset, 15, sigma),
        "mouvement_60min_en_ecarts_types": _move(view, asset, 60, sigma),
    }
    average = vwap(view.candles.get((asset, 300), ()))
    block["vs_VWAP_jour_pb"] = None if not average else round((price / average - 1) * 1e4, 1)
    for secs, name in FRAME_NAMES.items():
        rows = view.candles[asset, secs][-BARS:]
        if not rows:
            raise DataError(f"{asset} : aucune bougie de {name}")
        closes = [round((c.close / price - 1) * 1e4, 1) for c in rows[-CLOSES[secs] :]]
        done = [c for c in rows if c.ts + secs <= view.at]
        block[name] = {**summary(rows), "volume_x_moy20": volume_ratio(done), "dernieres_clotures_pb": closes}
    return block


def build(start: int, now: float, view: MarketView, quotes: Quotes, fee_rate: float) -> Snapshot:
    """Instantané du tour commencé à `start`. Lève `DataError` si l'essentiel manque."""
    elapsed = now - start
    strike, variance = view.strike("SOL", start), _variance(view, "SOL")
    if strike is None:
        raise DataError("prix à battre inconnu : la minute avant le début du tour manque")
    if variance is None:
        raise DataError("volatilité inconnue : historique trop court")
    x, sigma = math.log(view.price["SOL"] / strike), math.sqrt(variance)
    fair = fair_value(x, sigma, elapsed)
    if fair is None:
        raise DataError(f"juste valeur inconnue à {elapsed:.0f} s du début")
    sol = _asset(view, "SOL")
    data = {
        "tour": {
            "ecoule_s": round(elapsed),
            "reste_s": round(900 - elapsed),
            "ecart_au_prix_a_battre_pb": round(x * 1e4, 2),
            "ecart_en_ecarts_types": round(x / (sigma * math.sqrt(860 - elapsed)), 2),
        },
        "marche": {
            "achat_Up": quotes.bid,
            "vente_Up": quotes.ask,
            "prix_milieu_Up": round(quotes.mid, 4),
            "vente_Down": quotes.ask_down,
            "profondeur_Up_usd": round(quotes.top_up),
            "profondeur_Down_usd": round(quotes.top_down),
            "frais_par_contrat": round(fee_rate * quotes.mid * (1 - quotes.mid), 4),
        },
        "juste_valeur_Up": round(fair, 3),
        "volatilite_1min_pb": round(sigma * math.sqrt(60) * 1e4, 2),
        "SOL": sol,
        "BTC": _asset(view, "BTC"),
    }
    assert set(ASSETS) <= set(data)
    return Snapshot(data, quotes.mid, fair, sol["mouvement_60min_en_ecarts_types"])
