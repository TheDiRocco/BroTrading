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

    def on_start(self) -> None:
        self._started = False
        if self.watch(self.params.instrument):
            self.every(self.params.interval_secs, "alterne")

    def on_quote(self, quote) -> None:
        if not self._started and str(quote.instrument_id) == self.params.instrument:
            self._started = True
            self.take_usd(self.params.instrument, self.params.amount_usd)

    def on_timer(self, name: str) -> None:
        if not self._started or self.cache.orders_open_count() + self.cache.orders_inflight_count() > 0:
            return
        held = self.position(self.params.instrument)
        if held > 0:
            self.take(self.params.instrument, "SELL", held)
        else:
            self.take_usd(self.params.instrument, self.params.amount_usd)
