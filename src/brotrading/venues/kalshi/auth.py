"""Signature des requêtes privées de Kalshi (`/portfolio/*`), D-026.

En-têtes : `KALSHI-ACCESS-KEY` (identifiant de clé), `KALSHI-ACCESS-TIMESTAMP` (Unix, millisecondes)
et `KALSHI-ACCESS-SIGNATURE` (Base64) sur `horodatage + MÉTHODE + chemin complet` : préfixe
`/trade-api/v2` compris, query exclue. RSA (PKCS#1 ou PKCS#8) en PSS, SHA-256, MGF1-SHA-256, sel de la
taille du condensat ; ou Ed25519.

La clé privée PEM vient d'un fichier (`venues.kalshi.private_key_path`) ou de la variable
`BROTRADING_KALSHI_PRIVATE_KEY`, jamais du coffre. Une clé chiffrée, EC, illisible ou vide est refusée
par `KalshiKeyError`, dont le message ne reprend jamais la clé. Ni l'identifiant ni la clé
n'apparaissent dans `repr` ou `str`.
"""

from __future__ import annotations

import base64
import time
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

KEY_HEADER = "KALSHI-ACCESS-KEY"
TIMESTAMP_HEADER = "KALSHI-ACCESS-TIMESTAMP"
SIGNATURE_HEADER = "KALSHI-ACCESS-SIGNATURE"


class KalshiKeyError(ValueError):
    """Clé Kalshi inutilisable ; le message ne contient jamais la clé."""


def load_private_key(pem: str) -> rsa.RSAPrivateKey | ed25519.Ed25519PrivateKey:
    """Clé privée RSA ou Ed25519 lue d'un texte PEM, ou `KalshiKeyError`."""
    text = (pem or "").strip()
    if not text:
        raise KalshiKeyError("clé privée Kalshi vide")
    if "ENCRYPTED" in text:
        raise KalshiKeyError(
            "clé privée Kalshi chiffrée (protégée par un mot de passe) : non prise en charge ; "
            "exportez-la sans mot de passe (`openssl pkey -in clé.pem -out clé-claire.pem`)"
        )
    try:
        key = serialization.load_pem_private_key(text.encode(), password=None)
    except TypeError:  # la bibliothèque réclame un mot de passe
        raise KalshiKeyError(
            "clé privée Kalshi chiffrée (protégée par un mot de passe) : non prise en charge"
        ) from None
    except Exception:  # noqa: BLE001 - PEM illisible ; le détail pourrait citer la clé
        raise KalshiKeyError("clé privée Kalshi illisible (PEM RSA ou Ed25519 attendu)") from None
    if isinstance(key, rsa.RSAPrivateKey | ed25519.Ed25519PrivateKey):
        return key
    raise KalshiKeyError(f"clé privée Kalshi de type {type(key).__name__} : RSA ou Ed25519 attendu")


class KalshiSigner:
    def __init__(self, key_id: str, private_key_pem: str) -> None:
        if not key_id or not key_id.strip():
            raise KalshiKeyError("identifiant de clé d'API Kalshi vide")
        self._key_id = key_id.strip()
        self._key = load_private_key(private_key_pem)

    def __repr__(self) -> str:  # jamais l'identifiant ni la clé
        kind = "RSA" if isinstance(self._key, rsa.RSAPrivateKey) else "Ed25519"
        return f"KalshiSigner({kind})"

    __str__ = __repr__

    def sign(self, message: bytes) -> str:
        if isinstance(self._key, rsa.RSAPrivateKey):
            raw = self._key.sign(
                message,
                padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
                hashes.SHA256(),
            )
        else:
            raw = self._key.sign(message)
        return base64.b64encode(raw).decode()

    def headers(self, method: str, path: str, now_ms: int | None = None) -> dict[str, str]:
        """En-têtes signés pour `METHOD` et le chemin complet (la query est retirée)."""
        stamp = str(int(time.time() * 1000) if now_ms is None else int(now_ms))
        clean = urlsplit(path).path
        message = f"{stamp}{method.upper()}{clean}".encode()
        return {
            KEY_HEADER: self._key_id,
            TIMESTAMP_HEADER: stamp,
            SIGNATURE_HEADER: self.sign(message),
        }
