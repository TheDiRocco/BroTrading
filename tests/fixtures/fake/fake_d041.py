"""Doublure de la plateforme FAKE pour D-041 (papier, aucun réseau, aucune clé).

Elle s'installe dans le processus du nœud, avant `brotrading.cli.main`, en remplaçant
`FakeVenueSpec.install` ; le code de BroTrading n'est pas touché, et le délai d'après-arrêt que pose
BroTrading en papier est GARDÉ (contrairement à `fake_d040.install_slow_ack`, qui pose le sien).

- `install_slow_cancel(journal, cancel_ack_secs)` : l'exécution FAKE n'est plus le Sandbox mais un client
  qui accepte un ordre tout de suite (`OrderAccepted`) et n'accuse une annulation (`OrderCanceled`) que
  `cancel_ack_secs` secondes après l'avoir reçue, comme une plateforme un peu lente ou une machine chargée.
  Le client note chaque événement dans `journal` (une ligne JSON) :
  `{"kind": "submit"|"cancel"|"cancel_all"|"cancel_ack", "coid": …}` puis, à la déconnexion,
  `{"kind": "final", "pending_ack": [coid, …]}` : les annulations reçues dont l'accusé n'est pas parti.
"""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def _note(journal: Path, **entry: Any) -> None:
    with _LOCK, journal.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def read_journal(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def install_slow_cancel(journal: str | Path, cancel_ack_secs: float) -> None:
    from nautilus_trader.config import DataClientConfig, ExecutionClientConfig, InstrumentProviderConfig
    from nautilus_trader.live.clients import ExecutionClient, ExecutionClientFactory
    from nautilus_trader.model import (
        AccountBalance,
        AccountId,
        AccountType,
        Currency,
        Money,
        OmsType,
        Venue,
        VenueOrderId,
    )

    from brotrading.venues import fake as fake_mod

    journal = Path(journal)

    class SlowCancelExecutionClient(ExecutionClient):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self._orders: dict[str, Any] = {}  # coid -> ordre au repos « chez la plateforme »
            self._pending: set[str] = set()  # annulations reçues, accusé pas encore envoyé
            self._tasks: list[Any] = []

        async def _connect(self) -> None:
            usd = Currency.from_str("USD")
            total = Money(1000, usd)
            self.generate_account_state(
                balances=[AccountBalance(total, Money(0, usd), total)],
                margins=[],
                reported=True,
                ts_event=self.clock.timestamp_ns(),
            )

        async def _disconnect(self) -> None:
            for task in self._tasks:
                task.cancel()
            _note(journal, kind="final", pending_ack=sorted(self._pending))

        @staticmethod
        def _venue_id(order: Any) -> VenueOrderId:
            return VenueOrderId(f"V-{order.client_order_id}")

        async def _submit_order(self, command: Any) -> None:
            order = command.order
            coid = str(order.client_order_id)
            self.generate_order_submitted(order)
            self._orders[coid] = order
            _note(journal, kind="submit", coid=coid)
            self.generate_order_accepted(order, self._venue_id(order), self.clock.timestamp_ns())

        async def _ack_cancel_later(self, order: Any) -> None:
            await asyncio.sleep(cancel_ack_secs)
            coid = str(order.client_order_id)
            self._pending.discard(coid)
            _note(journal, kind="cancel_ack", coid=coid)
            self.generate_order_canceled(order, self._venue_id(order), self.clock.timestamp_ns())

        def _cancel_one(self, order: Any, kind: str) -> None:
            coid = str(order.client_order_id)
            _note(journal, kind=kind, coid=coid)
            if self._orders.pop(coid, None) is not None:
                self._pending.add(coid)
                self._tasks.append(self.create_task(self._ack_cancel_later(order), name=f"cancel-{coid}"))

        async def _cancel_order(self, command: Any) -> None:
            order = self._orders.get(str(command.client_order_id))
            if order is None:
                _note(journal, kind="cancel", coid=str(command.client_order_id))
                return
            self._cancel_one(order, "cancel")

        async def _cancel_all_orders(self, command: Any) -> None:
            for order in list(self._orders.values()):
                self._cancel_one(order, "cancel_all")

        async def _generate_order_status_report(self, command: Any) -> Any:
            return None

        async def _generate_order_status_reports(self, command: Any) -> list:
            return []

        async def _generate_fill_reports(self, command: Any) -> list:
            return []

        async def _generate_position_status_reports(self, command: Any) -> list:
            return []

    class SlowCancelFactory(ExecutionClientFactory):
        @staticmethod
        def create(
            *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any
        ) -> SlowCancelExecutionClient:
            return SlowCancelExecutionClient(
                name=name,
                config=config,
                cache=cache,
                clock=clock,
                trader_id=trader_id,
                venue=Venue("FAKE"),
                account_id=AccountId("FAKE-001"),
                account_type=AccountType.CASH,
                oms_type=OmsType.NETTING,
            )

    def install(self: Any, builder: Any, ctx: Any) -> Any:
        interval_ms = ctx.config.venues.fake.interval_ms
        builder = builder.add_data_client(
            "FAKE",
            fake_mod._factory(interval_ms),
            DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)),
        )
        return builder.add_exec_client("FAKE", SlowCancelFactory(), ExecutionClientConfig())

    fake_mod.FakeVenueSpec.install = install


__all__ = ["install_slow_cancel", "read_journal"]
