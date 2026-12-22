"""Registre des stratégies : intégrées (`brotrading.strategies.builtin`) et maison (`strategies/*.py`).

Un fichier maison dont le nom commence par `_` n'est pas une stratégie : il peut servir d'outil
commun (`from ._outils import f`).
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from brotrading.strategies.base import BroParams, BroStrategy

BUILTIN_MODULES = ("demo", "ema_cross", "tv_signal", "threshold", "updown")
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
        own_doc = inspect.cleandoc(self.cls.__dict__.get("__doc__") or "")
        return self.cls.description or own_doc.split("\n")[0]


def _strategy_classes(module) -> list[type[BroStrategy]]:
    return [
        obj for obj in vars(module).values()
        if inspect.isclass(obj) and issubclass(obj, BroStrategy) and obj is not BroStrategy
        and obj.__module__ == module.__name__
    ]


def _entry_name(cls: type[BroStrategy], fallback: str) -> str:
    return cls.name or fallback


def _ensure_user_package(directory: Path) -> None:
    """Paquet parent des stratégies maison : permet `from .outils import x` entre fichiers maison."""
    package = sys.modules.get(USER_PACKAGE)
    if package is None:
        package = types.ModuleType(USER_PACKAGE)
        package.__path__ = []
        sys.modules[USER_PACKAGE] = package
    package.__path__ = [str(directory)]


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


def _user_entries(directory: Path) -> list[tuple[str, StrategyEntry]]:
    """(clé, entrée) pour chaque fichier maison : une classe valide, ou l'erreur du fichier."""
    _ensure_user_package(directory)
    entries: list[tuple[str, StrategyEntry]] = []
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        try:
            module = _load_user_module(path)
        except KeyboardInterrupt:
            raise
        except SystemExit:
            error = "le fichier appelle sys.exit() à l'import"
            entries.append((path.stem, StrategyEntry(path.stem, "maison", path=path, error=error)))
            continue
        except BaseException as exc:  # le code maison peut lever n'importe quoi
            error = f"erreur à l'import : {type(exc).__name__}: {exc}"
            entries.append((path.stem, StrategyEntry(path.stem, "maison", path=path, error=error)))
            continue
        classes = _strategy_classes(module)
        if not classes:
            error = (f"{path.name} : aucune classe qui hérite de BroStrategy "
                     "(`from brotrading.strategies import BroStrategy`)")
            entries.append((path.stem, StrategyEntry(path.stem, "maison", path=path, error=error)))
            continue
        for cls in classes:
            name = _entry_name(cls, path.stem)
            entries.append((name, StrategyEntry(name, "maison", cls, path)))
    return entries


def discover(user_dir: str | Path | None = None) -> dict[str, StrategyEntry]:
    """Toutes les stratégies connues, par nom. Une stratégie maison invalide garde son erreur.

    Une stratégie maison ne remplace jamais une intégrée ; deux stratégies maison du même nom
    sont toutes deux refusées (« nom en double »). Une erreur de fichier dont le nom est déjà
    pris reste listée sous le nom du fichier.
    """
    found: dict[str, StrategyEntry] = {}
    for module_name in BUILTIN_MODULES:
        module = importlib.import_module(f"brotrading.strategies.builtin.{module_name}")
        for cls in _strategy_classes(module):
            name = _entry_name(cls, module_name)
            found[name] = StrategyEntry(name, "intégrée", cls)
    if user_dir is None or not Path(user_dir).is_dir():
        return found
    entries = _user_entries(Path(user_dir))
    files_by_name: dict[str, list[str]] = {}
    for name, entry in entries:
        if entry.cls is not None:
            files_by_name.setdefault(name, []).append(entry.path.name if entry.path else "?")
    for name, entry in entries:
        files = files_by_name.get(name, [])
        if entry.cls is not None and name in found and found[name].origin == "intégrée":
            taken = f"le nom « {name} » est déjà pris par une stratégie intégrée"
            found[f"{entry.path.name if entry.path else name}"] = StrategyEntry(
                name, "maison", path=entry.path, error=taken
            )
        elif entry.cls is not None and len(files) > 1:
            found[name] = StrategyEntry(
                name, "maison", path=entry.path, error=f"nom en double dans {', '.join(files)}"
            )
        elif entry.cls is None and name in found:
            found[entry.path.name if entry.path else name] = entry
        else:
            found[name] = entry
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
