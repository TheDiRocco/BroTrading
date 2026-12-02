"""Registre des stratégies : intégrées (`brotrading.strategies.builtin`) et maison (`strategies/*.py`)."""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from brotrading.strategies.base import BroParams, BroStrategy

BUILTIN_MODULES = ("demo", "ema_cross", "tv_signal", "threshold")
USER_PACKAGE = "brotrading_strategies_maison"


class StrategyError(ValueError):
    """Stratégie introuvable, invalide, ou paramètres refusés (message en français)."""


@dataclass
class StrategyEntry:
    name: str
    origin: str  # « intégrée » ou « maison »
    cls: type[BroStrategy] | None = None
    path: Path | None = None
    error: str | None = None

    @property
    def description(self) -> str:
        if self.cls is None:
            return ""
        return self.cls.description or (inspect.getdoc(self.cls) or "").split("\n")[0]


def _strategy_classes(module) -> list[type[BroStrategy]]:
    return [
        obj for obj in vars(module).values()
        if inspect.isclass(obj) and issubclass(obj, BroStrategy) and obj is not BroStrategy
        and obj.__module__ == module.__name__
    ]


def _entry_name(cls: type[BroStrategy], fallback: str) -> str:
    return cls.name or fallback


def _load_user_module(path: Path):
    module_name = f"{USER_PACKAGE}.{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"fichier illisible : {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def discover(user_dir: str | Path | None = None) -> dict[str, StrategyEntry]:
    """Toutes les stratégies connues, par nom. Une stratégie maison invalide garde son erreur."""
    found: dict[str, StrategyEntry] = {}
    for module_name in BUILTIN_MODULES:
        module = importlib.import_module(f"brotrading.strategies.builtin.{module_name}")
        for cls in _strategy_classes(module):
            name = _entry_name(cls, module_name)
            found[name] = StrategyEntry(name, "intégrée", cls)
    if user_dir is None:
        return found
    directory = Path(user_dir)
    if not directory.is_dir():
        return found
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        try:
            module = _load_user_module(path)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:  # le code maison peut lever n'importe quoi
            found.setdefault(path.stem, StrategyEntry(
                path.stem, "maison", path=path, error=f"erreur à l'import : {type(exc).__name__}: {exc}"
            ))
            continue
        classes = _strategy_classes(module)
        if not classes:
            found.setdefault(path.stem, StrategyEntry(
                path.stem, "maison", path=path,
                error=f"{path.name} : aucune classe qui hérite de BroStrategy "
                "(`from brotrading.strategies import BroStrategy`)",
            ))
            continue
        for cls in classes:
            name = _entry_name(cls, path.stem)
            if name in found and found[name].origin == "intégrée":
                taken = f"le nom « {name} » est déjà pris par une stratégie intégrée"
                found[f"{path.stem}:{name}"] = StrategyEntry(name, "maison", path=path, error=taken)
                continue
            found[name] = StrategyEntry(name, "maison", cls, path)
    return found


def get(name: str, user_dir: str | Path | None = None) -> StrategyEntry:
    found = discover(user_dir)
    entry = found.get(name)
    if entry is None:
        available = ", ".join(sorted(n for n, e in found.items() if e.error is None))
        raise StrategyError(f"stratégie inconnue : « {name} » (disponibles : {available})")
    if entry.error is not None:
        raise StrategyError(f"stratégie « {name} » refusée : {entry.error}")
    return entry


def validate_params(entry: StrategyEntry, raw: dict[str, Any] | None) -> BroParams:
    from brotrading.config import format_validation_error

    assert entry.cls is not None
    try:
        return entry.cls.Params.model_validate(raw or {})
    except ValidationError as exc:
        details = format_validation_error(exc, prefix=f"strategies.{entry.name}")
        raise StrategyError(f"paramètres de la stratégie « {entry.name} » invalides :\n{details}") from None
