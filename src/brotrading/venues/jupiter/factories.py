"""Fabriques Nautilus des clients Jupiter. Les réglages passent par fermeture (jamais par la config
Nautilus, qui peut être journalisée) : la clé du wallet n'apparaît dans aucun objet de config."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nautilus_trader.live.clients import DataClientFactory, ExecutionClientFactory
from nautilus_trader.model import AccountId, AccountType, OmsType, Venue

from brotrading.venues.jupiter.data import JupiterDataClient, JupiterInstrumentProvider, SharedHttp
from brotrading.venues.jupiter.instruments import VENUE, Pair

ACCOUNT_ID = f"{VENUE}-001"


def data_factory(pairs: list[Pair], shared: SharedHttp, poll_secs: float, probe_amount: float) -> type:
    class JupiterDataClientFactory(DataClientFactory):
        @staticmethod
        def create(*, name: str, config: Any, cache: Any, clock: Any) -> JupiterDataClient:
            return JupiterDataClient(
                pairs=pairs,
                shared=shared,
                poll_secs=poll_secs,
                probe_amount=probe_amount,
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                venue=Venue(VENUE),
                instrument_provider=JupiterInstrumentProvider(config.instrument_provider, pairs),
            )

    return JupiterDataClientFactory


def exec_factory(
    pairs: list[Pair],
    shared: SharedHttp,
    keypair: Any,
    rpc_url: str,
    slippage_bps: int,
    data_dir: Path,
    extra_programs: frozenset[str] = frozenset(),
) -> type:
    from brotrading.venues.jupiter.execution import JupiterExecutionClient

    class JupiterExecutionClientFactory(ExecutionClientFactory):
        @staticmethod
        def create(
            *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any
        ) -> JupiterExecutionClient:
            return JupiterExecutionClient(
                pairs=pairs,
                shared=shared,
                keypair=keypair,
                rpc_url=rpc_url,
                slippage_bps=slippage_bps,
                data_dir=data_dir,
                extra_programs=extra_programs,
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

    return JupiterExecutionClientFactory
