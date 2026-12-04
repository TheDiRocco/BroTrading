"""Files bornées entre les threads d'entrée (webhook, recherche) et le thread du nœud.

Aucun appel Nautilus hors du thread du nœud : les producteurs déposent ici, et une minuterie
de la stratégie vide les files (`BroStrategy`, toutes les 0,25 s) pour appeler `on_signal`
et `on_research` sur le bon thread. Une file pleine refuse le dépôt (`put_*` rend False).
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Any

DEFAULT_MAXSIZE = 256
WARN_WINDOW_SECS = 10.0


def printable(value: object, limit: int = 80) -> str:
    """Valeur reçue de l'extérieur, rendue sûre pour une ligne de journal : sans caractère de
    contrôle (pas de fausse ligne), et coupée à `limit` caractères."""
    text = "".join(ch if ch.isprintable() else "?" for ch in str(value))
    return text if len(text) <= limit else text[: limit - 1] + "…"


class WarnWindow:
    """WARN répétés, regroupés : le premier part tout de suite, puis un au plus par fenêtre de
    `window` secondes, qui donne le nombre de cas tus depuis le message précédent. Un flot (refus en
    rafale, source en panne) ne noie donc pas le journal ni n'en chasse les lignes utiles.

    `label` nomme les cas comptés, par exemple « refus HTTP 401 ». Sûr entre threads.
    """

    def __init__(self, logger: logging.Logger, label: str, window: float = WARN_WINDOW_SECS) -> None:
        self._log = logger
        self.label = label
        self.window = window
        self._lock = threading.Lock()
        self._last: float | None = None
        self._silenced = 0

    def warn(self, message: str, *args: object) -> None:
        with self._lock:
            now = time.monotonic()
            if self._last is not None and now - self._last < self.window:
                self._silenced += 1
                return
            silenced, self._silenced, self._last = self._silenced, 0, now
        if silenced:
            message += " (et %d autre(s) %s depuis le message précédent)"
            args = (*args, silenced, self.label)
        self._log.warning(message, *args)

    def flush(self) -> None:
        """Écrit le nombre de cas encore tus (à l'arrêt), s'il y en a."""
        with self._lock:
            silenced, self._silenced = self._silenced, 0
        if silenced:
            self._log.warning("%d %s de plus depuis le message précédent", silenced, self.label)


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

    def pending_signals(self) -> int:
        """Nombre de signaux déposés et pas encore livrés à la stratégie."""
        return self._signals.qsize()
