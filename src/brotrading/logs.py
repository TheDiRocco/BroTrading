"""Journal de BroTrading : console (stdout) et fichier tournant `<données>/logs/brotrading.log`.

Toute valeur de secret enregistrée par `register_secret` est masquée dans les deux sorties.

Les deux sorties sont branchées sur le logger racine : le journal d'une stratégie maison
(`logging.getLogger(__name__)`) passe par le même masque et arrive aussi dans le fichier (O-068).
Le journal Rust de Nautilus (`self.log`) n'est pas du `logging` Python : il n'est pas masqué.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path

from brotrading.paths import logs_dir

LOGGER = "brotrading"
LOG_FILE = "brotrading.log"
FORMAT = "%(asctime)s %(levelname)-8s %(message)s"
MASK = "***"
MIN_SECRET_CHARS = 8

_secrets: set[str] = set()


def register_secret(value: str | None) -> None:
    """Ajoute une valeur à masquer (clé privée, clé d'API). Les valeurs très courtes sont ignorées."""
    if value and len(value) >= MIN_SECRET_CHARS:
        _secrets.add(value)


def mask(text: str) -> str:
    for value in _secrets:
        if value in text:
            text = text.replace(value, MASK)
    return text


class SecretFilter(logging.Filter):
    """Remplace dans chaque message (arguments compris) les valeurs des secrets par `***`."""

    def filter(self, record: logging.LogRecord) -> bool:
        if _secrets:
            message = mask(record.getMessage())
            record.msg, record.args = message, None
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = mask(record.exc_text)
        return True


# Bibliothèques bavardes au niveau INFO (requêtes HTTP, boucle asyncio) : avertissements seulement.
QUIET_LOGGERS = ("httpx", "httpcore", "asyncio", "urllib3", "keyring", "hpack", "websockets")


class _Stdout(logging.StreamHandler):
    """Console qui écrit toujours sur le `sys.stdout` du moment (utile quand il est remplacé)."""

    def __init__(self) -> None:
        super().__init__(sys.stdout)

    @property  # type: ignore[override]
    def stream(self):  # noqa: ANN201 - même type que StreamHandler.stream
        return sys.stdout

    @stream.setter
    def stream(self, _value) -> None:  # noqa: ANN001 - StreamHandler.__init__ l'affecte
        pass


def setup_logging(base: str | os.PathLike[str], level: str = "INFO") -> logging.Logger:
    """Branche la console et le fichier sur le logger racine (idempotent) ; `brotrading` y remonte."""
    root = logging.getLogger()
    for owner in (root, logging.getLogger(LOGGER)):
        for handler in list(owner.handlers):
            if getattr(handler, "_brotrading", False) or owner is not root:
                owner.removeHandler(handler)
                handler.close()
    root.setLevel(logging.INFO)
    logger = logging.getLogger(LOGGER)
    logger.setLevel(logging.DEBUG)
    logger.propagate = True
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    formatter = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    secret_filter = SecretFilter()

    console = _Stdout()
    console.setLevel(getattr(logging, level, logging.INFO))
    console.setFormatter(formatter)
    console.addFilter(secret_filter)
    console._brotrading = True  # type: ignore[attr-defined]
    root.addHandler(console)

    directory = logs_dir(Path(base))
    directory.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        directory / LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(secret_filter)
    file_handler._brotrading = True  # type: ignore[attr-defined]
    root.addHandler(file_handler)
    return logger
