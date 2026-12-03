"""Plateforme Kalshi (lot 5, IT-12 et IT-20, D-026).

- Papier : cotations réelles lues en production sans clé ni signature, exécution simulée par le
  Sandbox de Nautilus, au comptant en USD. La grille de prix est vérifiée par la règle de forme comme
  en live ; ce qui n'est pas simulé est dit en WARN au démarrage (D-032, R6).
- Live : hôte de `environment` (démo par défaut), requêtes `/portfolio/*` signées. Identifiant de clé
  par le coffre (`kalshi_api_key_id`), clé privée PEM par `venues.kalshi.private_key_path` ou la
  variable `BROTRADING_KALSHI_PRIVATE_KEY`, jamais par le coffre. Les deux sont masquées dans les
  journaux.
"""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from brotrading.secrets import KALSHI_API_KEY_ID, env_name
from brotrading.venues.kalshi.instruments import VENUE, instrument_id

if TYPE_CHECKING:
    from brotrading.venues import VenueContext

log = logging.getLogger("brotrading.kalshi")
PRIVATE_KEY_ENV = "BROTRADING_KALSHI_PRIVATE_KEY"
PAPER_LIMITS = (
    "Kalshi en papier : exécution simulée en local, sans les frais de Kalshi, sans le statut du marché "
    "(un marché fermé ou suspendu reste ouvert), sans la règle d'un ordre à la fois, sans la profondeur "
    "du carnet au-delà du meilleur niveau, sans le netting oui/non des positions, sans le règlement à "
    "l'échéance ; les cotations viennent de la production, alors que le live vise la démo par défaut. "
    "Seule la grille de prix est vérifiée comme en live."
)


def _secret(ctx: VenueContext, name: str) -> str | None:
    from brotrading.venues.jupiter import _secret as read

    return read(ctx, name)


def private_key_pem(ctx: VenueContext) -> tuple[str | None, str | None]:
    """(PEM de la clé privée, None) ou (None, raison) : fichier de la config, sinon la variable."""
    cfg = ctx.config.venues.kalshi
    if cfg.private_key_path:
        path = Path(os.path.expandvars(cfg.private_key_path)).expanduser()
        if not path.is_file():
            return None, f"clé privée Kalshi introuvable : {path} (venues.kalshi.private_key_path)"
        try:
            return path.read_text(encoding="utf-8"), None
        except (OSError, UnicodeDecodeError) as exc:
            return None, f"clé privée Kalshi illisible : {path} ({type(exc).__name__})"
    value = os.environ.get(PRIVATE_KEY_ENV, "")
    if not value.strip():
        return None, (
            "clé privée Kalshi absente : venues.kalshi.private_key_path (fichier PEM hors du dépôt) "
            f"ou variable {PRIVATE_KEY_ENV}"
        )
    if "\n" not in value and "\\n" in value:  # variable sur une ligne (Windows) : `\n` littéraux
        value = value.replace("\\n", "\n")
    return value, None


def _register(pem: str) -> None:
    from brotrading.logs import register_secret

    register_secret(pem.strip())
    for line in pem.splitlines():
        if line and not line.startswith("-----"):
            register_secret(line.strip())


class KalshiVenueSpec:
    name = "kalshi"
    venue = VENUE

    def missing(self, ctx: VenueContext) -> str | None:
        from brotrading.venues.kalshi.auth import KalshiKeyError, load_private_key

        if not ctx.config.venues.kalshi.markets:
            return (
                "aucun marché déclaré dans venues.kalshi.markets "
                "(`brotrading markets kalshi <recherche>` les donne)"
            )
        if ctx.mode != "live":
            return None  # papier : données publiques, ni clé ni signature
        if not ctx.has_secret(KALSHI_API_KEY_ID):
            return (
                f"identifiant de clé d'API Kalshi absent (variable {env_name(KALSHI_API_KEY_ID)} ou "
                f"`brotrading secret set {KALSHI_API_KEY_ID}`)"
            )
        pem, problem = private_key_pem(ctx)
        if pem is None:
            return problem
        try:
            load_private_key(pem)
        except KalshiKeyError as exc:
            return str(exc)
        return None

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return [
            instrument_id(ticker, is_yes)
            for ticker in ctx.config.venues.kalshi.markets
            for is_yes in (True, False)
        ]

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.config import DataClientConfig, ExecutionClientConfig, InstrumentProviderConfig

        from brotrading.venues.kalshi.auth import KalshiSigner
        from brotrading.venues.kalshi.data import SharedKalshiHttp
        from brotrading.venues.kalshi.factories import data_factory, exec_factory
        from brotrading.venues.kalshi.http import PROD_URL, base_url

        cfg = ctx.config.venues.kalshi
        signer = None
        base = PROD_URL
        if ctx.mode == "live":
            key_id = _secret(ctx, KALSHI_API_KEY_ID)
            pem, problem = private_key_pem(ctx)
            if key_id is None or pem is None:  # vérifié par `missing` ; garde si tout a changé entre-temps
                raise RuntimeError(problem or "identifiant de clé d'API Kalshi absent")
            _register(pem)
            signer = KalshiSigner(key_id, pem)
            base = base_url(cfg.environment)
            if cfg.environment == "production":
                log.warning("Kalshi en production : les ordres engagent de l'argent réel")
            else:
                log.info("Kalshi en démo (%s) : ordres sur le compte de démonstration", base)
        shared = SharedKalshiHttp(base, signer, cfg.max_requests_per_sec)
        builder = builder.add_data_client(
            VENUE,
            data_factory(list(cfg.markets), shared, cfg.poll_secs),
            DataClientConfig(instrument_provider=InstrumentProviderConfig(load_all=True)),
        )
        if ctx.mode == "paper":
            return self._install_sandbox(builder, ctx)
        factory = exec_factory(list(cfg.markets), shared, cfg.poll_secs, ctx.base)
        return builder.add_exec_client(VENUE, factory, ExecutionClientConfig())

    @staticmethod
    def _install_sandbox(builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.adapters.sandbox import (
            SandboxExecutionClientConfig,
            SandboxExecutionClientFactory,
        )
        from nautilus_trader.execution import MakerTakerFeeModel
        from nautilus_trader.model import AccountType, Currency, Money, Venue

        log.warning(PAPER_LIMITS)
        balance = Decimal(str(ctx.config.paper.starting_balance_usd))
        return builder.add_simulated_exec_client(
            VENUE,
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=Venue(VENUE),
                starting_balances=[Money(float(balance), Currency.from_str("USD"))],
                fee_model=MakerTakerFeeModel(maker_rate=Decimal("0"), taker_rate=Decimal("0")),
                account_type=AccountType.CASH,  # au comptant : pas de vente à découvert (O-061)
            ),
        )
