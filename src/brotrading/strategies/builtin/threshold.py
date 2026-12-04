"""Marché de prédiction : achète sous un seuil, revend au-dessus d'un autre (ordres limites)."""

from __future__ import annotations

from pydantic import Field, model_validator

from brotrading.strategies.base import BroParams, BroStrategy


class ThresholdParams(BroParams):
    instrument: str = "DEMO/USD.FAKE"
    buy_below: float = Field(0.30, gt=0)
    sell_above: float = Field(0.70, gt=0)
    quantity: float = Field(1, gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> ThresholdParams:
        if self.buy_below >= self.sell_above:
            raise ValueError(
                f"buy_below ({self.buy_below}) doit être plus petit que sell_above ({self.sell_above})"
            )
        return self


class Threshold(BroStrategy):
    name = "threshold"
    description = "achète sous buy_below et revend au-dessus de sell_above (marchés de prédiction)"
    Params = ThresholdParams

    def on_start(self) -> None:
        self.watch(self.params.instrument)

    def on_quote(self, quote) -> None:
        instrument = self.params.instrument
        mid = self.last_price(instrument)
        if str(quote.instrument_id) != instrument or mid is None:
            return
        if self.cache.orders_open_count() + self.cache.orders_inflight_count() > 0:
            return  # un ordre ouvert ou encore en vol : on attend sa réponse (O-091)
        held = self.position(instrument)
        if mid <= self.params.buy_below and held <= 0:
            self.take(instrument, "BUY", self.params.quantity)
        elif mid >= self.params.sell_above and held > 0:
            self.take(instrument, "SELL", held)
