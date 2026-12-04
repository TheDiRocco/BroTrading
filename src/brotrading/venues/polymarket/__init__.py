"""Plateforme Polymarket (lot 6, IT-11 et IT-19, D-029), par l'adaptateur de NautilusTrader.

- Instruments : `venues.polymarket.instruments`, identifiants Nautilus `<condition_id>-<jeton>.POLYMARKET`
  (copiés depuis `brotrading markets polymarket`). Le même périmètre (`load_ids`) sert aux données et à
  l'exécution : c'est le seul périmètre de réconciliation.
- Données : client Rust de Nautilus, public et sans clé, en papier comme en live.
- Papier : Sandbox au comptant en pUSD (`paper.starting_balance_usd`), frais `PolymarketFeeModel`.
- Live : client d'exécution de Nautilus, compte `POLYMARKET-001`. Clé EVM du wallet, identifiants L2 du
  coffre (rangés par `brotrading polymarket setup`), `funder` et `signature_type` de la config : chaque
  champ est passé explicitement. Les variables `POLYMARKET_*` sont retirées de l'environnement avant la
  construction du nœud (Nautilus les lirait en silence pour tout champ absent, O-123).

`ENDPOINTS` (`http`, `gamma`, `data_api`, `ws`) remplace les hôtes de production : point d'injection des
tests (faux serveur local), comme `brotrading.net.TRANSPORT`. Vide, Nautilus prend ses hôtes.
"""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from brotrading.secrets import (
    EVM_KEY,
    POLYMARKET_API_KEY,
    POLYMARKET_API_SECRET,
    POLYMARKET_PASSPHRASE,
    env_name,
)

if TYPE_CHECKING:
    from brotrading.venues import VenueContext

log = logging.getLogger("brotrading.polymarket")

VENUE = "POLYMARKET"
ACCOUNT_ID = "POLYMARKET-001"
COLLATERAL = "pUSD"
TIMEOUT_SECS = 30  # déconnexion et délai après l'arrêt (annulations, derniers rapports)
FOREIGN_PREFIX = "POLYMARKET_"
L2_SECRETS = (POLYMARKET_API_KEY, POLYMARKET_API_SECRET, POLYMARKET_PASSPHRASE)
SIGNATURE_TYPES = {"eoa": "Eoa", "proxy": "PolyProxy", "safe": "PolyGnosisSafe", "deposit": "Poly1271"}

# Point d'injection des tests : {"http", "gamma", "data_api", "ws"} → URL.
ENDPOINTS: dict[str, str] = {}


def _secret(ctx: VenueContext, name: str) -> str | None:
    from brotrading.venues.jupiter import _secret as read

    return read(ctx, name)


def signer_address(ctx: VenueContext) -> tuple[str | None, str | None]:
    """(adresse du signataire, None) ou (None, raison) depuis la clé EVM du wallet."""
    from brotrading.wallet import WalletError, evm_address_from_key

    key = _secret(ctx, EVM_KEY)
    if key is None:
        return None, "clé privée EVM absente (`brotrading wallet import --evm`)"
    try:
        return evm_address_from_key(key), None
    except WalletError as exc:
        return None, str(exc)


def funder_problem(signature_type: str, funder: str | None, signer: str) -> str | None:
    """Cohérence du funder avec le type de signature (`execution/mod.rs:279-310`), ou None."""
    same = funder is not None and funder.lower() == signer.lower()
    if signature_type == "eoa":
        if funder is not None and not same:
            return (
                "venues.polymarket.funder : en `signature_type: eoa`, le funder est absent ou égal au "
                f"signataire ({signer})"
            )
        return None
    if funder is None:
        return (
            f"venues.polymarket.funder absent (exigé en `signature_type: {signature_type}`) : "
            "`brotrading polymarket setup` le donne"
        )
    if same:
        return (
            f"venues.polymarket.funder égal au signataire : en `signature_type: {signature_type}`, le "
            "funder est le portefeuille Polymarket, distinct de la clé (sinon `signature_type: eoa`)"
        )
    return None


def drop_foreign_variables() -> list[str]:
    """Retire les variables `POLYMARKET_*` de l'environnement du processus (nommées, jamais recopiées)."""
    dropped = sorted(name for name in os.environ if name.upper().startswith(FOREIGN_PREFIX))
    for name in dropped:
        os.environ.pop(name, None)
        log.warning(
            "variable %s retirée de l'environnement : BroTrading passe ses propres valeurs à Nautilus, "
            "qui la lirait sinon en silence",
            name,
        )
    return dropped


def _endpoint_kwargs(keys: tuple[str, ...]) -> dict[str, str]:
    names = {
        "http": "base_url_http",
        "gamma": "base_url_gamma",
        "data_api": "base_url_data_api",
        "ws": "base_url_ws",
    }
    return {names[key]: ENDPOINTS[key] for key in keys if ENDPOINTS.get(key)}


class PolymarketVenueSpec:
    name = "polymarket"
    venue = VENUE

    def missing(self, ctx: VenueContext) -> str | None:
        cfg = ctx.config.venues.polymarket
        if not cfg.instruments:
            return (
                "aucun instrument déclaré dans venues.polymarket.instruments "
                "(`brotrading markets polymarket <recherche>` les donne)"
            )
        if ctx.mode != "live":
            return None  # papier : données publiques, aucune clé
        signer, problem = signer_address(ctx)
        if signer is None:
            return problem
        absent = [name for name in L2_SECRETS if not ctx.has_secret(name)]
        if absent:
            variables = ", ".join(env_name(name) for name in absent)
            return (
                f"identifiants L2 Polymarket absents : lancez `brotrading polymarket setup` (ou {variables})"
            )
        return funder_problem(cfg.signature_type, cfg.funder, signer)

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return list(ctx.config.venues.polymarket.instruments)

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.adapters.polymarket import (
            PolymarketDataClientConfig,
            PolymarketDataClientFactory,
            PolymarketInstrumentProviderConfig,
        )
        from nautilus_trader.model import InstrumentId

        drop_foreign_variables()
        cfg = ctx.config.venues.polymarket
        scope = PolymarketInstrumentProviderConfig(
            load_ids=[InstrumentId.from_str(instrument) for instrument in cfg.instruments]
        )
        data_config = PolymarketDataClientConfig(
            instrument_config=scope, **_endpoint_kwargs(("http", "gamma", "data_api", "ws"))
        )
        builder = builder.add_data_client(None, PolymarketDataClientFactory(), data_config)
        if ctx.mode == "paper":
            return self._install_sandbox(builder, ctx)
        return self._install_live(builder, ctx, scope)

    @staticmethod
    def _install_sandbox(builder: Any, ctx: VenueContext) -> Any:
        from nautilus_trader.adapters.polymarket import PolymarketFeeModel
        from nautilus_trader.adapters.sandbox import (
            SandboxExecutionClientConfig,
            SandboxExecutionClientFactory,
        )
        from nautilus_trader.model import AccountType, Currency, Money, Venue

        balance = Decimal(str(ctx.config.paper.starting_balance_usd))
        return builder.add_simulated_exec_client(
            VENUE,
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=Venue(VENUE),
                starting_balances=[Money(float(balance), Currency.from_str(COLLATERAL))],
                fee_model=PolymarketFeeModel(),  # frais tirés de l'instrument, comme en live
                account_type=AccountType.CASH,  # au comptant : pas de vente à découvert
            ),
        )

    @staticmethod
    def _install_live(builder: Any, ctx: VenueContext, scope: Any) -> Any:
        from nautilus_trader.adapters.polymarket import (
            PolymarketExecutionClientConfig,
            PolymarketExecutionClientFactory,
            PolymarketSignatureType,
        )

        from brotrading.logs import register_secret
        from brotrading.wallet import normalize_evm_key

        cfg = ctx.config.venues.polymarket
        signer, problem = signer_address(ctx)
        key = _secret(ctx, EVM_KEY)
        l2 = {name: _secret(ctx, name) for name in L2_SECRETS}
        if signer is None or key is None or not all(l2.values()):  # vérifié par `missing` ; garde
            raise RuntimeError(
                problem or "identifiants L2 Polymarket absents (`brotrading polymarket setup`)"
            )
        trouble = funder_problem(cfg.signature_type, cfg.funder, signer)
        if trouble:
            raise RuntimeError(trouble)
        private_key = "0x" + normalize_evm_key(key)
        for value in (key, private_key, private_key[2:], *l2.values()):
            register_secret(value)
        funder = cfg.funder if cfg.signature_type != "eoa" else signer
        exec_config = PolymarketExecutionClientConfig(
            account_id=ACCOUNT_ID,
            private_key=private_key,
            api_key=l2[POLYMARKET_API_KEY],
            api_secret=l2[POLYMARKET_API_SECRET],
            passphrase=l2[POLYMARKET_PASSPHRASE],
            funder=funder,
            signature_type=getattr(PolymarketSignatureType, SIGNATURE_TYPES[cfg.signature_type]),
            instrument_config=scope,
            **_endpoint_kwargs(("http", "gamma", "data_api")),
        )
        log.warning(
            "Polymarket en live (signature %s, funder %s) : les ordres engagent de l'argent réel",
            cfg.signature_type,
            funder,
        )
        builder = builder.add_exec_client(None, PolymarketExecutionClientFactory(), exec_config)
        return builder.with_timeout_disconnection_secs(TIMEOUT_SECS).with_delay_post_stop_secs(TIMEOUT_SECS)
