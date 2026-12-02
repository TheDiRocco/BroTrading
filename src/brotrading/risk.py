"""Garde de risque : kill switch (fichier `KILL` du dossier de données)."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from brotrading.paths import kill_path


class KillSwitch:
    """Fichier `<données>/KILL` (JSON : raison, liquidation, heure). Lu à chaque ordre et par le nœud."""

    def __init__(self, data_dir: str | os.PathLike[str]) -> None:
        self.path = kill_path(Path(data_dir))

    def engage(self, reason: str = "manuel", flatten: bool = False) -> None:
        now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
        payload = {"reason": reason, "flatten": flatten, "at": now}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def release(self) -> None:
        self.path.unlink(missing_ok=True)

    @property
    def engaged(self) -> bool:
        return self.path.exists()

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def reason(self) -> str | None:
        return self._read().get("reason") if self.engaged else None

    @property
    def flatten(self) -> bool:
        return bool(self._read().get("flatten")) if self.engaged else False
