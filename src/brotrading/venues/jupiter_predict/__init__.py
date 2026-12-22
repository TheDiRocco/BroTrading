"""Plateforme Jupiter Prediction (lot 4, IT-09 et IT-10, D-023).

- Clé d'API Jupiter exigée, sauf pour suivre en papier une série de tours (`series`), sans autre marché.
- Papier : cotations réelles, exécution simulée par le Sandbox de Nautilus, au comptant en USDC. Les frais
  de Jupiter ne sont simulés que pour une série de tours (grille de sa doc : 0,07 × p × (1 − p) par contrat).
- Live : ordres signés par le wallet Phantom (clé Solana du coffre), solde USDC par RPC.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from brotrading.secrets import JUPITER_API_KEY, SOLANA_KEY, SOLANA_RPC_URL, env_name
from brotrading.updown.rounds import RoundBoard
from brotrading.venues.jupiter_predict.instruments import VENUE, instrument_id

if TYPE_CHECKING:
    from brotrading.venues import VenueContext

log = logging.getLogger("brotrading.jupiter_predict")

FEE_RATE = 0.07  # developers.jup.ag/docs/prediction, tableau « Fees », lu le 2026-12-22


def _secret(ctx: VenueContext, name: str) -> str | None:
    from brotrading.venues.jupiter import _secret as read

    return read(ctx, name)


class JupiterPredictVenueSpec:
    name = "jupiter_predict"
    venue = VENUE

    def missing(self, ctx: VenueContext) -> str | None:
        cfg = ctx.config.venues.jupiter_predict
        if not cfg.markets and not cfg.series:
            return (
                "aucun marché déclaré dans venues.jupiter_predict.markets "
                "(`brotrading markets jupiter-predict <recherche>` les donne)"
            )
        keyless = ctx.mode == "paper" and cfg.series and not cfg.markets
        if not keyless and not ctx.has_secret(JUPITER_API_KEY):
            return (
                f"clé d'API Jupiter absente (variable {env_name(JUPITER_API_KEY)} ou "
                f"`brotrading secret set {JUPITER_API_KEY}` ; clé gratuite sur portal.jup.ag)"
            )
        if ctx.mode == "live" and not ctx.has_secret(SOLANA_KEY):
            return "clé du wallet Solana absente (`brotrading wallet import --solana`)"
        return None

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return [
            instrument_id(market, is_yes)
            for market in ctx.config.venues.jupiter_predict.markets
            for is_yes in (True, False)
        ]

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.config import DataClientConfig, ExecutionClientConfig, InstrumentProviderConfig

        from brotrading.venues.jupiter.instruments import currency
        from brotrading.venues.jupiter_predict.data import SharedPredictHttp
        from brotrading.venues.jupiter_predict.factories import data_factory, exec_factory
        from brotrading.venues.jupiter_predict.instruments import USDC

        cfg = ctx.config.venues.jupiter_predict
        currency(USDC)  # USDC à 6 décimales, avant tout solde ou instrument
        api_key = _secret(ctx, JUPITER_API_KEY)
        if api_key is None and self.missing(ctx):  # garde si le coffre a changé entre-temps
            raise RuntimeError("clé d'API Jupiter absente")
        shared = SharedPredictHttp(api_key, cfg.max_requests_per_sec)
        board = ctx.extras.setdefault("rounds", RoundBoard()) if cfg.series else None
        builder = builder.add_data_client(
            VENUE,
            data_factory(list(cfg.markets), shared, cfg.poll_secs, board, ctx.config.risk.max_order_usd),
            DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)),
        )
        if ctx.mode == "paper":
            return self._install_sandbox(builder, ctx)

        from brotrading.wallet import load_wallet

        keypair = load_wallet(ctx.store).solana_keypair()
        rpc_url = _secret(ctx, SOLANA_RPC_URL) or cfg.rpc_url
        factory = exec_factory(
            list(cfg.markets),
            shared,
            keypair,
            rpc_url,
            ctx.config.risk.max_slippage_bps,
            cfg.fill_timeout_secs,
            ctx.base,
            poll_secs=cfg.poll_secs,  # âge maximal d'une cotation de référence (D-027, m9)
            max_order_usd=ctx.config.risk.max_order_usd,
        )
        return builder.add_exec_client(VENUE, factory, ExecutionClientConfig())

    @staticmethod
    def _install_sandbox(builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.adapters.sandbox import (
            SandboxExecutionClientConfig,
            SandboxExecutionClientFactory,
        )
        from nautilus_trader.execution import MakerTakerFeeModel, ProbabilityPriceFeeModel
        from nautilus_trader.model import AccountType, Money, Venue

        from brotrading.venues.jupiter.instruments import currency
        from brotrading.venues.jupiter_predict.instruments import USDC

        balance = Decimal(str(ctx.config.paper.starting_balance_usd))
        zero = Decimal("0")
        fees = MakerTakerFeeModel(maker_rate=zero, taker_rate=zero)
        if ctx.config.venues.jupiter_predict.series:
            fees = ProbabilityPriceFeeModel(maker_rate=zero, taker_rate=Decimal(str(FEE_RATE)))
        return builder.add_simulated_exec_client(
            VENUE,
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=Venue(VENUE),
                starting_balances=[Money(float(balance), currency(USDC))],
                fee_model=fees,
                account_type=AccountType.CASH,  # au comptant : pas de vente à découvert (O-061)
            ),
        )
