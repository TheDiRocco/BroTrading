"""Classe de base des stratégies BroTrading (au-dessus de `nautilus_trader.trading.Strategy`)."""

from __future__ import annotations

from typing import Any, ClassVar

from nautilus_trader.trading import Strategy
from pydantic import BaseModel, ConfigDict


class BroParams(BaseModel):
    """Paramètres d'une stratégie : validés strictement (un paramètre inconnu est refusé)."""

    model_config = ConfigDict(extra="forbid")


class BroStrategy(Strategy):
    """Base de toute stratégie. Une stratégie maison hérite de cette classe et définit `name`."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    Params: ClassVar[type[BroParams]] = BroParams

    def __new__(cls, config: Any, *args: Any, **kwargs: Any):  # PyO3 : __new__ ne prend que la config
        return super().__new__(cls, config)

    def __init__(self, config: Any, params: BroParams | None = None, services: Any = None) -> None:
        super().__init__(config)
        self.params = params if params is not None else self.Params()
        self.services = services
