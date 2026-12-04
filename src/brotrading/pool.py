"""Petit pool de threads démons, pour le travail réseau fait hors du thread du nœud (analyse
technique, recherche web).

Pourquoi pas `ThreadPoolExecutor` : ses threads ne sont pas démons et l'interpréteur les attend à la
sortie. Une source bloquée (un appel tiers qui ne rend pas la main) retiendrait alors l'arrêt du bot.
Ici, `close()` n'attend que `join_secs`, et un thread encore bloqué meurt avec le processus.

Si un thread ne peut pas être lancé (`Thread.start()` qui échoue quand le processus manque de
threads), `submit` rend False sans lever : l'appelant le dit à la stratégie, et un nouvel essai
relance les threads manquants. `close()` ne joint que les threads lancés.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

log = logging.getLogger("brotrading")

_STOP = object()


class DaemonPool:
    def __init__(self, workers: int, name: str) -> None:
        if workers < 1:
            raise ValueError("au moins un thread")
        self._jobs: queue.Queue[object] = queue.Queue()
        self._threads: list[threading.Thread] = []
        self._workers = workers
        self._name = name
        self._started = 0
        self._lock = threading.Lock()
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    def submit(self, job: Callable[[], None]) -> bool:
        """Met `job` en file ; False si le pool est fermé ou si aucun thread n'a pu être lancé. Une
        exception du travail est journalisée (DEBUG) sans tuer le thread."""
        with self._lock:
            if self._closed:
                return False
            self._grow()
            if not self._threads:
                return False
            self._jobs.put(job)
        return True

    def _grow(self) -> None:
        """Lance les threads manquants : au premier travail (aucun coût si rien n'est demandé), ou après
        un lancement raté."""
        while len(self._threads) < self._workers:
            self._started += 1
            thread = threading.Thread(target=self._loop, name=f"{self._name}-{self._started}", daemon=True)
            try:
                thread.start()
            except RuntimeError as exc:
                log.debug("thread %s impossible à lancer : %s", thread.name, exc)
                return
            self._threads.append(thread)

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is _STOP:
                return
            try:
                job()  # type: ignore[operator]
            except Exception:  # noqa: BLE001 - un travail raté ne tue pas le thread
                log.debug("travail de fond en échec (%s)", self._name, exc_info=True)

    def close(self, join_secs: float = 0.5) -> None:
        """Refuse les nouveaux travaux, abandonne ceux en file, et laisse finir ceux en cours. Ne lève pas."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            while True:
                try:
                    self._jobs.get_nowait()
                except queue.Empty:
                    break
            threads = list(self._threads)
            for _ in threads:
                self._jobs.put(_STOP)
        per_thread = join_secs / max(1, len(threads))
        for thread in threads:
            thread.join(timeout=per_thread)
