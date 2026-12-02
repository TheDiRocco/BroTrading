"""Journal de BroTrading : console (stdout) et fichier tournant `<données>/logs/brotrading.log`.

Toute valeur de secret enregistrée par `register_secret` est masquée dans les deux sorties.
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


def setup_logging(base: str | os.PathLike[str], level: str = "INFO") -> logging.Logger:
    """Branche la console et le fichier sur le logger `brotrading` (idempotent)."""
    logger = logging.getLogger(LOGGER)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    formatter = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    secret_filter = SecretFilter()

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(getattr(logging, level, logging.INFO))
    console.setFormatter(formatter)
    console.addFilter(secret_filter)
    logger.addHandler(console)

    directory = logs_dir(Path(base))
    directory.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        directory / LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(secret_filter)
    logger.addHandler(file_handler)
    return logger
