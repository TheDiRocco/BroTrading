"""Fabriques Nautilus des clients Kalshi. Réglages par fermeture : ni l'identifiant de clé ni la clé
privée n'entrent dans un objet de config Nautilus (qui peut être journalisé)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import DataClientFactory, ExecutionClientFactory
from nautilus_trader.model import AccountId, AccountType, OmsType, Venue

from brotrading.venues.kalshi.data import KalshiDataClient, KalshiInstrumentProvider, SharedKalshiHttp
from brotrading.venues.kalshi.instruments import VENUE

ACCOUNT_ID = f"{VENUE}-001"


def data_factory(markets: list[str], shared: SharedKalshiHttp, poll_secs: float) -> type:
    class KalshiDataClientFactory(DataClientFactory):
        @staticmethod
        def create(*, name: str, config: Any, cache: Any, clock: Any) -> KalshiDataClient:
            return KalshiDataClient(
                markets=markets,
                shared=shared,
                poll_secs=poll_secs,
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                venue=Venue(VENUE),
                instrument_provider=KalshiInstrumentProvider(config.instrument_provider, markets, shared),
            )

    return KalshiDataClientFactory


def exec_factory(markets: list[str], shared: SharedKalshiHttp, poll_secs: float, data_dir: Path) -> type:
    from brotrading.venues.kalshi.execution import KalshiExecutionClient

    class KalshiExecutionClientFactory(ExecutionClientFactory):
        @staticmethod
        def create(
            *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any
        ) -> KalshiExecutionClient:
            return KalshiExecutionClient(
                markets=markets,
                shared=shared,
                poll_secs=poll_secs,
                data_dir=data_dir,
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

    return KalshiExecutionClientFactory
