"""Reconnaissance des valeurs qui ressemblent à des secrets (config, journaux)."""

from __future__ import annotations

import re

_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{64}(?![0-9A-Za-z])"),
    re.compile(r"(?<![0-9A-Za-z])[0-9a-fA-F]{64}(?![0-9A-Za-z])"),
    re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{86,88}(?![1-9A-HJ-NP-Za-km-z])"),
]
SECRET_KEY_NAME = re.compile(
    r"(?i)(private[_-]?key|secret|passphrase|api[_-]?key|password|mnemonic|seed[_-]?phrase)"
)


def looks_like_secret(value: object) -> bool:
    if isinstance(value, list) and len(value) == 64:
        return all(isinstance(v, int) and 0 <= v < 256 for v in value)
    if not isinstance(value, str):
        return False
    return any(p.search(value) for p in _PATTERNS)


def is_secret_key_name(name: str) -> bool:
    """Nom de clé de config qui annonce un secret (`*_path` et `*_file` désignent un fichier, permis)."""
    lowered = name.lower()
    if lowered.endswith(("_path", "_file")):
        return False
    return bool(SECRET_KEY_NAME.search(lowered))
