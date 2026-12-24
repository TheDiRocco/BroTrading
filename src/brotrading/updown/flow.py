"""Flux d'achat et de vente de SOL chez Jupiter (`/tokens/v2/search`), enregistrés à chaque tour pour étude.

Jupiter n'en donne pas d'historique : ce qui n'est pas noté est perdu. Rien ici n'entre dans une décision, ni
dans ce que lit le LLM (U-D15). Le fichier est à part (`updown/flux.jsonl`) : une panne n'y touche ni le grand
livre, ni la preuve. Une ligne par tour, à joindre au grand livre par `round`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from brotrading.signals.hub import printable
from brotrading.venues.jupiter.rpc import SOL_MINT

PERIODS = ("5m", "1h", "6h", "24h")
NEEDED = ("buyVolume", "sellVolume")
FIELDS = (
    *NEEDED, "buyOrganicVolume", "sellOrganicVolume", "numBuys", "numSells", "numTraders", "numOrganicBuyers",
    "numNetBuyers", "priceChange", "volumeChange", "liquidityChange",
)  # fmt: skip


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def _stats(found: Any) -> dict[str, float]:
    if not isinstance(found, dict):
        return {}
    numbers = {name: _number(found.get(name)) for name in FIELDS}
    return {name: value for name, value in numbers.items() if value is not None}


def read_flow(token: Any) -> dict[str, Any] | None:
    """Les nombres connus du jeton SOL ; None sans les volumes acheté et vendu des 5 dernières minutes."""
    if not isinstance(token, dict) or token.get("id") != SOL_MINT:
        return None
    stats = {period: _stats(token.get(f"stats{period}")) for period in PERIODS}
    if any(stats["5m"].get(name, -1) < 0 for name in NEEDED):
        return None
    updated = token.get("updatedAt")
    return {
        "updated_at": printable(updated, 40) if isinstance(updated, str) else None,  # heure de Jupiter
        "price": _number(token.get("usdPrice")),
        "stats": {period: values for period, values in stats.items() if values},
    }


def flow_path(base: Path) -> Path:
    return base / "updown" / "flux.jsonl"


def save_flow(path: Path, start: int, at: float, flow: dict[str, Any]) -> None:
    """Ajoute la ligne du tour. Lève `OSError` si le disque refuse."""
    line = json.dumps({"round": start, "at": round(at, 1), **flow}, separators=(",", ":"), allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        # Une coupure en pleine écriture laisse une ligne ouverte : la suivante ne doit pas s'y coller.
        ragged = False
        if handle.seek(0, 2):
            handle.seek(-1, 2)
            ragged = handle.read(1) != b"\n"
        handle.write((b"\n" if ragged else b"") + line.encode() + b"\n")


def recorded(path: Path, rounds: Iterable[int]) -> int:
    """Combien de ces tours ont leurs flux. Une ligne illisible est ignorée."""
    found: set[int] = set()
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0
    for line in lines:
        try:
            found.add(int(json.loads(line)["round"]))
        except (ValueError, KeyError, TypeError):
            continue
    return len(found & set(rounds))
