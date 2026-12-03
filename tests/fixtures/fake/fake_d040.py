"""Doublures de la plateforme FAKE pour D-040 (papier, aucun réseau, aucune clé).

Elles s'installent dans le processus du nœud, avant `brotrading.cli.main`, en remplaçant
`FakeVenueSpec.install` ; le code de BroTrading n'est pas touché.

- `install_stop_delays(delay_post_stop, disconnection, slow_disconnect)` (M-4) : le nœud reçoit les délais
  d'arrêt que pose Polymarket en live (délai d'après-arrêt et délai de déconnexion, en secondes), et le
  client de données FAKE met `slow_disconnect` secondes à se déconnecter (sous le délai de déconnexion :
  Nautilus l'attend jusqu'au bout).
- `install_slow_ack(journal, ack_secs, post_stop)` (m-7) : l'exécution FAKE n'est plus le Sandbox mais un
  client d'exécution qui accuse réception d'un ordre (`OrderAccepted`) seulement `ack_secs` secondes après
  sa soumission : pendant ce temps l'ordre est « en vol » (SUBMITTED), comme un ordre Polymarket dont
  l'accusé n'est pas encore arrivé. Comme en live, le nœud garde un délai d'après-arrêt (`post_stop`
  secondes, Polymarket en pose 30) : les commandes émises à l'arrêt ont le temps d'atteindre le client.
  Le client note chaque événement dans `journal` (une ligne JSON) :
  `{"kind": "submit"|"accept"|"cancel"|"cancel_all", "coid": …}` puis, à la déconnexion,
  `{"kind": "final", "working": [coid, …]}` : les ordres que la « plateforme » garde encore au repos ou
  en cours de prise en compte (ni annulés, ni remplis).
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


def install_stop_delays(delay_post_stop: int, disconnection: int, slow_disconnect: float) -> None:
    from brotrading.venues import fake as fake_mod

    original_install = fake_mod.FakeVenueSpec.install
    original_disconnect = fake_mod.FakeDataClient._disconnect

    def install(self: Any, builder: Any, ctx: Any) -> Any:
        built = original_install(self, builder, ctx)
        return built.with_delay_post_stop_secs(int(delay_post_stop)).with_timeout_disconnection_secs(
            int(disconnection)
        )

    async def disconnect(self: Any) -> None:
        print("DOUBLURE deconnexion lente", slow_disconnect, flush=True)
        await asyncio.sleep(slow_disconnect)
        await original_disconnect(self)
        print("DOUBLURE deconnexion finie", flush=True)

    fake_mod.FakeVenueSpec.install = install
    fake_mod.FakeDataClient._disconnect = disconnect


def install_slow_ack(journal: str | Path, ack_secs: float, post_stop: int = 2) -> None:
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

    class SlowAckExecutionClient(ExecutionClient):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self._orders: dict[str, Any] = {}  # coid -> ordre encore « chez la plateforme »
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
            _note(journal, kind="final", working=sorted(self._orders))

        @staticmethod
        def _venue_id(order: Any) -> VenueOrderId:
            return VenueOrderId(f"V-{order.client_order_id}")

        async def _ack_later(self, order: Any) -> None:
            await asyncio.sleep(ack_secs)
            coid = str(order.client_order_id)
            if coid in self._orders:
                _note(journal, kind="accept", coid=coid)
                self.generate_order_accepted(order, self._venue_id(order), self.clock.timestamp_ns())

        async def _submit_order(self, command: Any) -> None:
            order = command.order
            coid = str(order.client_order_id)
            self.generate_order_submitted(order)
            self._orders[coid] = order
            _note(journal, kind="submit", coid=coid)
            print("DOUBLURE soumis", coid, flush=True)
            self._tasks.append(self.create_task(self._ack_later(order), name=f"ack-{coid}"))

        def _cancel_one(self, order: Any, kind: str) -> None:
            coid = str(order.client_order_id)
            _note(journal, kind=kind, coid=coid)
            if self._orders.pop(coid, None) is not None:
                self.generate_order_canceled(order, self._venue_id(order), self.clock.timestamp_ns())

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

    class SlowAckFactory(ExecutionClientFactory):
        @staticmethod
        def create(
            *, name: str, config: Any, cache: Any, clock: Any, trader_id: Any
        ) -> SlowAckExecutionClient:
            return SlowAckExecutionClient(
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
        builder = builder.add_exec_client("FAKE", SlowAckFactory(), ExecutionClientConfig())
        return builder.with_delay_post_stop_secs(int(post_stop))

    fake_mod.FakeVenueSpec.install = install


__all__ = ["install_slow_ack", "install_stop_delays", "read_journal"]
