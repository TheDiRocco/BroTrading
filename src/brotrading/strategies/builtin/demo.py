"""Stratégie de démonstration : achète puis revend une petite somme à intervalle régulier."""

from __future__ import annotations

from pydantic import Field

from brotrading.strategies.base import BroParams, BroStrategy


class DemoParams(BroParams):
    instrument: str = "DEMO/USD.FAKE"
    amount_usd: float = Field(2, gt=0)
    interval_secs: float = Field(2, ge=0.5)


class Demo(BroStrategy):
    """Achète `amount_usd` puis revend la position, en alternance, toutes les `interval_secs` secondes."""

    name = "demo"
    description = "achète puis revend une petite somme à intervalle régulier (essai du mode papier)"
    Params = DemoParams
