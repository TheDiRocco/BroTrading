"""Exécute les alertes TradingView reçues par le webhook (buy, sell, close)."""

from __future__ import annotations

from pydantic import Field

from brotrading.strategies.base import BroParams, BroStrategy


class TvSignalParams(BroParams):
    amount_usd: float = Field(5, gt=0)
    symbols: list[str] = Field(default_factory=list)  # vide = tout instrument de la liste blanche


class TvSignal(BroStrategy):
    name = "tv_signal"
    description = "passe les ordres demandés par les alertes TradingView (webhook)"
    Params = TvSignalParams
