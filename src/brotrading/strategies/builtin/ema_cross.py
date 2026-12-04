"""Croisement de moyennes mobiles exponentielles sur le prix médian des cotations."""

from __future__ import annotations

from pydantic import Field, model_validator

from brotrading.strategies.base import BroParams, BroStrategy


class EmaCrossParams(BroParams):
    instrument: str = "SOL/USDC.JUPITER"
    fast: int = Field(10, ge=2)
    slow: int = Field(30, ge=3)
    amount_usd: float = Field(5, gt=0)

    @model_validator(mode="after")
    def _fast_below_slow(self) -> EmaCrossParams:
        if self.fast >= self.slow:
            raise ValueError(f"fast ({self.fast}) doit être plus petit que slow ({self.slow})")
        return self


class EmaCross(BroStrategy):
    name = "ema_cross"
    description = "achète quand la moyenne rapide passe au-dessus de la lente, revend au croisement inverse"
    Params = EmaCrossParams

    def on_start(self) -> None:
        self._fast: float | None = None
        self._slow: float | None = None
        self._samples = 0
        self._above: bool | None = None
        self.watch(self.params.instrument)

    def on_quote(self, quote) -> None:
        instrument = self.params.instrument
        mid = self.last_price(instrument)
        if str(quote.instrument_id) != instrument or mid is None:
            return
        fast_k, slow_k = 2 / (self.params.fast + 1), 2 / (self.params.slow + 1)
        self._fast = mid if self._fast is None else self._fast + fast_k * (mid - self._fast)
        self._slow = mid if self._slow is None else self._slow + slow_k * (mid - self._slow)
        self._samples += 1
        if self._samples < self.params.slow:
            return
        above = self._fast > self._slow
        idle = self.cache.orders_open_count() + self.cache.orders_inflight_count() == 0  # O-091
        if self._above is not None and above != self._above and idle:
            held = self.position(instrument)
            if above and held <= 0:
                self.take_usd(instrument, self.params.amount_usd)
            elif not above and held > 0:
                self.take(instrument, "SELL", held)
        self._above = above
