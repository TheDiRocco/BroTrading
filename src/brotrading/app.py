"""Préparation d'un lancement : config validée, stratégie choisie et ses paramètres validés."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from brotrading.config import BroConfig, ConfigError, load_config, strategies_dir
from brotrading.strategies.base import BroParams
from brotrading.strategies.registry import StrategyEntry, StrategyError, get, validate_params


@dataclass
class Prepared:
    config: BroConfig
    config_path: Path
    strategy: StrategyEntry
    params: BroParams


def prepare(config_path: str | Path, strategy_override: str | None = None) -> Prepared:
    """Charge la config et résout la stratégie (`--strategy` l'emporte sur `strategy:`)."""
    path = Path(config_path)
    config = load_config(path)
    name = strategy_override or config.strategy
    try:
        entry = get(name, strategies_dir(config, path))
        params = validate_params(entry, config.strategies.get(name))
    except StrategyError as exc:
        raise ConfigError(f"configuration invalide : {exc}") from None
    return Prepared(config, path, entry, params)
