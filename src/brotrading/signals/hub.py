"""Files bornées entre les threads d'entrée (webhook, recherche) et le thread du nœud.

Aucun appel Nautilus hors du thread du nœud : les producteurs déposent ici, et une minuterie
de la stratégie vide les files (`BroStrategy`, toutes les 0,25 s) pour appeler `on_signal`
et `on_research` sur le bon thread. Une file pleine refuse le dépôt (`put_*` rend False).
"""

from __future__ import annotations

import queue
from typing import Any

DEFAULT_MAXSIZE = 256


def printable(value: object, limit: int = 80) -> str:
    """Valeur reçue de l'extérieur, rendue sûre pour une ligne de journal : sans caractère de
    contrôle (pas de fausse ligne), et coupée à `limit` caractères."""
    text = "".join(ch if ch.isprintable() else "?" for ch in str(value))
    return text if len(text) <= limit else text[: limit - 1] + "…"


class SignalHub:
    def __init__(self, maxsize: int = DEFAULT_MAXSIZE) -> None:
        self._signals: queue.Queue[Any] = queue.Queue(maxsize=maxsize)
        self._research: queue.Queue[Any] = queue.Queue(maxsize=maxsize)

    @staticmethod
    def _put(q: queue.Queue[Any], item: Any) -> bool:
        try:
            q.put_nowait(item)
        except queue.Full:
            return False
        return True

    @staticmethod
    def _drain(q: queue.Queue[Any], limit: int) -> list[Any]:
        items: list[Any] = []
        while len(items) < limit:
            try:
                items.append(q.get_nowait())
            except queue.Empty:
                break
        return items

    def put_signal(self, signal: Any) -> bool:
        return self._put(self._signals, signal)

    def put_research(self, result: Any) -> bool:
        return self._put(self._research, result)

    def drain_signals(self, limit: int = 64) -> list[Any]:
        return self._drain(self._signals, limit)

    def drain_research(self, limit: int = 64) -> list[Any]:
        return self._drain(self._research, limit)
