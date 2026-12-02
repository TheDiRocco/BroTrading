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
