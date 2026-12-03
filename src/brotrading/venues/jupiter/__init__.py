"""Plateforme Jupiter Swap (lot 3, IT-07 et IT-08).

- Papier : cotations réelles de Jupiter (sans clé), exécution simulée par le Sandbox de Nautilus,
  crédité dans la monnaie de cotation des paires (O-060), si elle compte comme un dollar
  (`brotrading.risk.USD_LIKE`, la seule liste, D-040 m-5) : sinon le solde de départ est nul.
- Live : exécution signée par le wallet Phantom (clé Solana du coffre), état du compte par RPC.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from brotrading.risk import USD_LIKE
from brotrading.secrets import JUPITER_API_KEY, SOLANA_KEY, SOLANA_RPC_URL
from brotrading.venues.jupiter.instruments import VENUE, pairs

if TYPE_CHECKING:
    from brotrading.venues import VenueContext

log = logging.getLogger("brotrading.jupiter")


def _secret(ctx: VenueContext, name: str) -> str | None:
    if ctx.store is None:
        return None
    try:
        value = ctx.store.get(name)
    except Exception:  # noqa: BLE001 - coffre en panne : secret traité comme absent
        return None
    return value.get_secret_value() if value is not None else None


class JupiterVenueSpec:
    name = "jupiter"
    venue = VENUE

    def missing(self, ctx: VenueContext) -> str | None:
        if not ctx.config.venues.jupiter.pairs:
            return 'aucune paire déclarée dans venues.jupiter.pairs (par exemple ["SOL/USDC"])'
        if ctx.mode == "live" and not ctx.has_secret(SOLANA_KEY):
            return "clé du wallet Solana absente (`brotrading wallet import --solana`)"
        return None

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return [pair.instrument_id for pair in pairs(ctx.config.venues.jupiter)]

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.config import DataClientConfig, ExecutionClientConfig, InstrumentProviderConfig

        from brotrading.venues.jupiter.data import SharedHttp
        from brotrading.venues.jupiter.factories import data_factory, exec_factory
        from brotrading.venues.jupiter.instruments import currency

        cfg = ctx.config.venues.jupiter
        declared = pairs(cfg)
        for pair in declared:  # devises aux décimales on-chain, avant tout solde ou instrument
            currency(pair.base)
            currency(pair.quote)
        api_key = _secret(ctx, JUPITER_API_KEY)
        asked = cfg.max_requests_per_sec
        if api_key is None:
            extra = f" ; vous en demandez {asked:g}/s : attendez-vous à des refus (429)" if asked else ""
            log.warning(
                "Jupiter sans clé d'API : 0,5 requête/s au plus%s. Clé gratuite sur portal.jup.ag, puis "
                "`brotrading secret set jupiter_api_key`",
                extra,
            )
        elif asked and asked > 1:
            log.warning(
                "Jupiter : %g requêtes/s demandées ; la clé gratuite en donne 1/s, au-delà il faut un "
                "forfait "
                "payant, sinon attendez-vous à des refus (429)",
                asked,
            )
        shared = SharedHttp(api_key, cfg.max_requests_per_sec)
        builder = builder.add_data_client(
            VENUE,
            data_factory(declared, shared, cfg.poll_secs, cfg.probe_amount),
            DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)),
        )
        if ctx.mode == "paper":
            return self._install_sandbox(builder, ctx, declared)

        from brotrading.wallet import load_wallet

        keypair = load_wallet(ctx.store).solana_keypair()
        rpc_url = _secret(ctx, SOLANA_RPC_URL) or cfg.rpc_url
        factory = exec_factory(
            declared,
            shared,
            keypair,
            rpc_url,
            ctx.config.risk.max_slippage_bps,
            ctx.base,
            frozenset(cfg.extra_programs),
        )
        return builder.add_exec_client(VENUE, factory, ExecutionClientConfig())

    @staticmethod
    def _install_sandbox(builder: Any, ctx: VenueContext, declared: list) -> Any:
        from nautilus_trader.adapters.sandbox import (
            SandboxExecutionClientConfig,
            SandboxExecutionClientFactory,
        )
        from nautilus_trader.execution import MakerTakerFeeModel
        from nautilus_trader.model import AccountType, Money, Venue

        from brotrading.venues.jupiter.instruments import currency

        balance = Decimal(str(ctx.config.paper.starting_balance_usd))
        balances: dict[str, Any] = {}
        for pair in declared:
            for token in (pair.base, pair.quote):
                if token.symbol in balances:
                    continue
                dollar = token is pair.quote and token.symbol.upper() in USD_LIKE
                amount = balance if dollar else Decimal(0)
                balances[token.symbol] = Money(float(amount), currency(token))
        return builder.add_simulated_exec_client(
            VENUE,
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=Venue(VENUE),
                starting_balances=list(balances.values()),
                fee_model=MakerTakerFeeModel(maker_rate=Decimal("0"), taker_rate=Decimal("0")),
                account_type=AccountType.CASH,  # au comptant : pas de vente à découvert (O-061)
            ),
        )
