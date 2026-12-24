"""Verrou d'instance : un seul `brotrading run` à la fois par dossier de données (et par wallet en live)."""

from __future__ import annotations

import errno
import os
import tempfile
from pathlib import Path

# Codes d'erreur d'un verrou déjà tenu : flock (EAGAIN, EWOULDBLOCK), msvcrt.locking (EACCES, EDEADLK).
_HELD = {errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, getattr(errno, "EDEADLK", -1),
         getattr(errno, "EDEADLOCK", -1)}


def wallet_lock_path(address: str) -> Path:
    """Verrou d'un wallet en live, commun à tous les dossiers de données de la machine (O-041).

    Hors Windows, il vit dans le dossier personnel : macOS efface chaque nuit les fichiers temporaires de
    plus de 3 jours, et un second bot réel poserait alors son verrou sur un fichier neuf (U-D13). Windows
    n'efface pas un fichier verrouillé.
    """
    name = f"brotrading-wallet-{address}.lock"
    if os.name == "nt":
        return Path(tempfile.gettempdir()) / name
    return Path.home() / ".brotrading" / "wallets" / name


class LockError(RuntimeError):
    """Verrou impossible à poser (droits, disque…)."""


class AlreadyRunning(LockError):
    """Une autre instance tient le verrou."""


class InstanceLock:
    def __init__(self, path: str | os.PathLike[str], what: str = "ce dossier de données") -> None:
        self.path = Path(path)
        self.what = what
        self._fh = None

    def acquire(self) -> InstanceLock:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fh = open(self.path, "a+b")  # noqa: SIM115 - gardé ouvert tant que le verrou est tenu
        except OSError as exc:
            raise LockError(f"verrou impossible à créer ({self.path}) : {exc.strerror or exc}") from None
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.close()
            if exc.errno not in _HELD:
                raise LockError(f"verrou impossible à poser ({self.path}) : {exc.strerror or exc}") from None
            raise AlreadyRunning(
                f"BroTrading tourne déjà avec {self.what} (verrou {self.path}) : "
                "arrêtez l'autre instance d'abord"
            ) from None
        self._fh = fh
        return self

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None

    def __enter__(self) -> InstanceLock:
        return self.acquire()

    def __exit__(self, *exc: object) -> None:
        self.release()
