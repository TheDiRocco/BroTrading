"""Plateformes : prérequis (`missing`), installation dans le nœud (`install`), instruments connus.

Une plateforme activée dont un prérequis manque est exclue avec un WARN, et les autres tournent.
Jupiter Swap (lot 3), Jupiter Prediction (lot 4), Kalshi (lot 5) et Polymarket (lot 6) sont livrés.
`PendingVenueSpec` reste pour une plateforme annoncée mais pas encore livrée.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from brotrading.config import BroConfig
from brotrading.secrets import (
    EVM_KEY,
    SOLANA_KEY,
    SecretStore,
    env_name,
)
from brotrading.venues.fake import FakeVenueSpec
from brotrading.venues.jupiter import JupiterVenueSpec
from brotrading.venues.jupiter_predict import JupiterPredictVenueSpec
from brotrading.venues.kalshi import KalshiVenueSpec
from brotrading.venues.polymarket import PolymarketVenueSpec


@dataclass
class VenueContext:
    config: BroConfig
    mode: str
    base: Path
    store: SecretStore | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    def has_secret(self, name: str) -> bool:
        if self.store is None:  # coffre absent : la variable d'environnement seule (D-038, m10)
            return bool(os.environ.get(env_name(name)))
        try:
            return self.store.get(name) is not None
        except Exception:  # noqa: BLE001 - coffre du système en panne : traité comme absent
            return False


class VenueSpec(Protocol):
    name: str
    venue: str

    def missing(self, ctx: VenueContext) -> str | None: ...
    def known_instruments(self, ctx: VenueContext) -> list[str]: ...
    def install(self, builder: Any, ctx: VenueContext) -> Any: ...


def _secret_hint(name: str) -> str:
    return f"variable {env_name(name)} ou `brotrading secret set {name}`"


@dataclass
class PendingVenueSpec:
    """Plateforme réelle dont l'adaptateur n'est pas encore livré : prérequis vérifiés, puis exclusion."""

    name: str
    venue: str
    lot: int
    requires: tuple[tuple[str, str], ...] = ()  # (nom du secret, libellé)

    def missing(self, ctx: VenueContext) -> str | None:
        for secret, label in self.requires:
            if not ctx.has_secret(secret):
                if secret in (SOLANA_KEY, EVM_KEY):
                    flag = "--solana" if secret == SOLANA_KEY else "--evm"
                    return f"{label} absente (`brotrading wallet import {flag}`)"
                return f"{label} absente ({_secret_hint(secret)})"
        return f"adaptateur pas encore disponible dans cette version (prévu au lot {self.lot})"

    def known_instruments(self, ctx: VenueContext) -> list[str]:
        return []

    def install(self, builder: Any, ctx: VenueContext) -> Any:
        raise RuntimeError(f"plateforme {self.name} non installable")


VENUES: dict[str, VenueSpec] = {
    "fake": FakeVenueSpec(),
    "jupiter": JupiterVenueSpec(),
    "polymarket": PolymarketVenueSpec(),
    "jupiter_predict": JupiterPredictVenueSpec(),
    "kalshi": KalshiVenueSpec(),
}


def preflight(ctx: VenueContext) -> tuple[list[VenueSpec], list[tuple[str, str]]]:
    """Plateformes activées et prêtes, puis exclues avec leur raison."""
    ready: list[VenueSpec] = []
    excluded: list[tuple[str, str]] = []
    for name in ctx.config.venues.enabled():
        spec = VENUES.get(name)
        if spec is None:
            excluded.append((name, "plateforme inconnue"))
            continue
        reason = spec.missing(ctx)
        if reason:
            excluded.append((name, reason))
        else:
            ready.append(spec)
    return ready, excluded
