"""Heure des tours, en secondes Unix. Un seul endroit la lit ; les tests y branchent une horloge accélérée."""

from __future__ import annotations

import time
from collections.abc import Callable

SOURCE: Callable[[], float] = time.time


def now() -> float:
    return SOURCE()
