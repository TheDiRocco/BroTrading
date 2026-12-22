"""Juste valeur d'un tour : probabilité que la moyenne finale de 60 s dépasse le prix à battre.

Marche aléatoire sans dérive. À `elapsed` secondes du début, il reste `840 - elapsed` secondes avant la
minute de règlement ; la moyenne d'une minute ajoute l'équivalent de 20 s de variance, d'où `860 - elapsed`.
Vérifié sur 4 850 tours (`etude/e05_calibration.py`) : bien calibré, mais moins bon que le prix du marché.
"""

from __future__ import annotations

import math

SETTLE_START = 840  # la minute de règlement commence ici : au-delà, une autre formule serait nécessaire


def fair_value(x: float, sigma: float, elapsed: float) -> float | None:
    """`x` : log(prix / prix à battre). `sigma` : volatilité par racine de seconde. None si inconnu."""
    if not (math.isfinite(x) and math.isfinite(sigma) and sigma > 0 and 0 <= elapsed <= SETTLE_START):
        return None
    return 0.5 * (1 + math.erf(x / (sigma * math.sqrt(860 - elapsed)) / math.sqrt(2)))
