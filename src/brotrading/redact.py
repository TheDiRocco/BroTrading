"""Reconnaissance des valeurs qui ressemblent à des secrets (config, ligne de commande, journaux).

Mêmes motifs que `scripts/secret_scan.py` (O-035) : PEM, hexadécimal de 64 ou 128 caractères
(avec ou sans `0x`), base58 de 86 à 88 caractères (Phantom), base64 de 64 octets, tableau de
64 octets, phrase de récupération BIP39, URL avec identifiants, grands entiers (une clé `0x…`
sans guillemets devient un entier en YAML).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

B58 = "1-9A-HJ-NP-Za-km-z"
MASKED = "<valeur masquée>"

_PATTERNS = [
    re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    # Sauf un identifiant d'instrument Polymarket (`0x<condition_id>-<jeton>.POLYMARKET`) : public.
    re.compile(
        r"(?<![0-9A-Za-z])0[xX][0-9a-fA-F]{64}(?:[0-9a-fA-F]{64})?(?![0-9A-Za-z])"
        r"(?!-[0-9]{1,78}\.POLYMARKET(?![0-9A-Za-z]))"
    ),
    re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-fA-F]{128}|[0-9a-fA-F]{64})(?![0-9A-Za-z])"),
    re.compile(rf"(?<![{B58}])[{B58}]{{86,88}}(?![{B58}])"),
    re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{86}==(?![A-Za-z0-9+/=])"),
    re.compile(r"\[(?:\s*\d{1,3}\s*,){63}\s*\d{1,3}\s*\]"),
    re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
]
# Valeur entière en forme d'identifiant d'instrument : `0x<condition_id>-<jeton>.<PLATEFORME>` (motifs
# glob permis). Le condition_id a la forme d'une clé EVM, mais il est public (O-037) ; un identifiant
# mal formé est refusé par la validation, avec la valeur dans le message.
_INSTRUMENT_LIKE = re.compile(r"^0[xX][0-9a-fA-F]{64}-[-*?\[\]\w]*\.[A-Za-z]+$")
_WORD_RUN = re.compile(r"(?i)(?:\b[a-z]{3,8}\b[\s,]+){11,}\b[a-z]{3,8}\b")
BIG_INT_BITS = 64

SECRET_KEY_NAME = re.compile(
    r"(?i)(private[_-]?key|secret|passphrase|api[_-]?key|password|mnemonic|seed[_-]?phrase)"
)


@lru_cache(maxsize=1)
def _bip39_words() -> frozenset[str]:
    try:
        import eth_account

        path = Path(eth_account.__file__).parent / "hdaccount" / "wordlist" / "english.txt"
        return frozenset(path.read_text(encoding="utf-8").split())
    except (ImportError, OSError):
        return frozenset()


def _has_mnemonic(text: str) -> bool:
    words = _bip39_words()
    if not words:
        return False
    for run in _WORD_RUN.finditer(text):
        streak = 0
        for word in re.split(r"[\s,]+", run.group(0).lower()):
            streak = streak + 1 if word in words else 0
            if streak >= 12:
                return True
    return False


def looks_like_secret(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value.bit_length() > BIG_INT_BITS
    if isinstance(value, list) and len(value) == 64:
        return all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 256 for v in value)
    if not isinstance(value, str):
        return False
    if _INSTRUMENT_LIKE.match(value.strip()):
        return False
    return any(p.search(value) for p in _PATTERNS) or _has_mnemonic(value)


def mask_secrets(text: str) -> str:
    """Remplace chaque fragment qui ressemble à un secret par `<valeur masquée>`."""
    for pattern in _PATTERNS:
        text = pattern.sub(MASKED, text)
    if _has_mnemonic(text):
        text = _WORD_RUN.sub(MASKED, text)
    return text


def is_secret_key_name(name: str) -> bool:
    """Nom de clé de config qui annonce un secret. Permis : `*_path` et `*_file` (un fichier),
    `*_env` (le nom d'une variable d'environnement)."""
    lowered = name.lower()
    if lowered.endswith(("_path", "_file", "_env")):
        return False
    return bool(SECRET_KEY_NAME.search(lowered))
