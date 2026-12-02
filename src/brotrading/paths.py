"""Emplacements des fichiers de BroTrading (dossier de données, journaux, verrou, kill switch)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

HOME_ENV = "BROTRADING_HOME"
DEFAULT_CONFIG = "brotrading.yaml"


def data_dir(env: os._Environ[str] | dict[str, str] | None = None, create: bool = True) -> Path:
    """Dossier de données.

    `BROTRADING_HOME`, sinon `%LOCALAPPDATA%\\BroTrading` sous Windows, sinon `~/.brotrading`.
    """
    env = os.environ if env is None else env
    if env.get(HOME_ENV):
        path = Path(env[HOME_ENV]).expanduser()
    elif sys.platform == "win32" and env.get("LOCALAPPDATA"):
        path = Path(env["LOCALAPPDATA"]) / "BroTrading"
    else:
        path = Path.home() / ".brotrading"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def lock_path(base: Path) -> Path:
    return base / "brotrading.lock"


def kill_path(base: Path) -> Path:
    return base / "KILL"


def logs_dir(base: Path) -> Path:
    path = base / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path
