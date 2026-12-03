"""Trace durable d'un ordre envoyé à une plateforme on-chain, le temps de connaître son issue (D-024, O-096).

Écrite juste avant le premier envoi (`/execute`), effacée dès que l'issue est connue (exécuté, ou
refusé sans rien avoir exécuté). Si le processus s'arrête entre les deux (arrêt, panne, coupure),
la trace reste : au démarrage suivant, l'adaptateur pose le kill switch et alerte (CRITICAL), car un
swap a pu atterrir sans que BroTrading le sache. L'humain vérifie le wallet, supprime la trace, puis
lance `brotrading unkill`.

Fichier : `<données>/inflight/<plateforme>.json`, écrit de façon atomique (fichier temporaire puis
remplacement), sans aucun secret (identifiants publics seulement).
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any


class InflightTrace:
    def __init__(self, data_dir: str | os.PathLike[str], venue: str) -> None:
        self.path = Path(data_dir) / "inflight" / f"{venue}.json"

    def write(self, **fields: Any) -> None:
        payload = {**fields, "at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    def read(self) -> dict[str, Any] | None:
        """La trace laissée par un envoi non résolu, ou None. Illisible = non résolue quand même."""
        if not self.path.exists():
            return None
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"illisible": True}
        return found if isinstance(found, dict) else {"illisible": True}
