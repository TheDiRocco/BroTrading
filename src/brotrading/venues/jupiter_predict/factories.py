"""Fabriques Nautilus des clients Jupiter Prediction. Réglages par fermeture : ni la clé d'API ni la
clé du wallet n'entrent dans un objet de config Nautilus (qui peut être journalisé)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import DataClientFactory, ExecutionClientFactory
from nautilus_trader.model import AccountId, AccountType, OmsType, Venue

from brotrading.updown.rounds import RoundBoard
from brotrading.venues.jupiter_predict.data import (
    PredictDataClient,
    PredictInstrumentProvider,
    SharedPredictHttp,
)
from brotrading.venues.jupiter_predict.instruments import VENUE

ACCOUNT_ID = f"{VENUE}-001"


def data_factory(
    markets: list[str],
    shared: SharedPredictHttp,
    poll_secs: float,
    board: RoundBoard | None = None,
    depth_usd: float = 10.0,
) -> type:
    class PredictDataClientFactory(DataClientFactory):
        @staticmethod
        def create(*, name: str, config: Any, cache: Any, clock: Any) -> PredictDataClient:
            return PredictDataClient(
                markets=markets,
                shared=shared,
                poll_secs=poll_secs,
                board=board,
                depth_usd=depth_usd,
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                venue=Venue(VENUE),
                instrument_provider=PredictInstrumentProvider(config.instrument_provider, markets, shared),
            )

    return PredictDataClientFactory


def exec_factory(
    markets: list[str],
    shared: SharedPredictHttp,
    keypair: Any,
    rpc_url: str,
    slippage_bps: int,
    fill_timeout_secs: float,
    data_dir: Path,
    poll_secs: float = 1.0,
    max_order_usd: float | None = None,
) -> type:
    from brotrading.venues.jupiter_predict.execution import PredictExecutionClient

    class PredictExecutionClientFactory(ExecutionClientFactory):
        @staticmethod
        def create(
            *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any
        ) -> PredictExecutionClient:
            return PredictExecutionClient(
                markets=markets,
                shared=shared,
                keypair=keypair,
                rpc_url=rpc_url,
                slippage_bps=slippage_bps,
                fill_timeout_secs=fill_timeout_secs,
                data_dir=data_dir,
                poll_secs=poll_secs,
                max_order_usd=max_order_usd,
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                trader_id=trader_id,
                venue=Venue(VENUE),
                account_id=AccountId(ACCOUNT_ID),
                account_type=AccountType.CASH,
                oms_type=OmsType.NETTING,
            )

    return PredictExecutionClientFactory
