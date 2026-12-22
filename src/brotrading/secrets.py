"""Coffre des secrets : variable d'environnement d'abord, puis le coffre du système (keyring).

Sous Windows, le coffre est le Gestionnaire d'identification ; il refuse les secrets longs
(environ 1 280 caractères), d'où `MAX_SECRET_CHARS` : un PEM Kalshi se range dans un fichier.
`BROTRADING_KEYRING=memory` remplace le coffre par un coffre en mémoire (tests).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Protocol

from pydantic import SecretStr

SERVICE = "BroTrading"
KEYRING_ENV = "BROTRADING_KEYRING"
MAX_SECRET_CHARS = 1200

# Noms des secrets dans le coffre (des noms, pas des valeurs).
SOLANA_KEY = "solana_private_key"
EVM_KEY = "evm_private_key"
JUPITER_API_KEY = "jupiter_api_key"
KALSHI_API_KEY_ID = "kalshi_api_key_id"
POLYMARKET_API_KEY = "polymarket_api_key"  # secret-scan: allow nom
POLYMARKET_API_SECRET = "polymarket_api_secret"  # noqa: S105  secret-scan: allow nom
POLYMARKET_PASSPHRASE = "polymarket_passphrase"  # noqa: S105  secret-scan: allow nom
WEBHOOK_SECRET = "tradingview_webhook_secret"  # noqa: S105  secret-scan: allow nom
SOLANA_RPC_URL = "solana_rpc_url"  # URL d'un RPC privé (souvent avec une clé dans l'URL)
AZURE_FOUNDRY_API_KEY = "azure_foundry_api_key"  # secret-scan: allow nom ; ressource Microsoft Foundry
FIRECRAWL_API_KEY = "firecrawl_api_key"  # secret-scan: allow nom ; facultative (Firecrawl local sans auth)

KNOWN_SECRETS = (
    SOLANA_KEY, EVM_KEY, JUPITER_API_KEY, KALSHI_API_KEY_ID,
    POLYMARKET_API_KEY, POLYMARKET_API_SECRET, POLYMARKET_PASSPHRASE, WEBHOOK_SECRET, SOLANA_RPC_URL,
    FIRECRAWL_API_KEY, AZURE_FOUNDRY_API_KEY,
)


class SecretTooLong(ValueError):
    """Secret trop long pour le coffre Windows."""


class SecretStoreError(RuntimeError):
    """Coffre du système indisponible ou en erreur."""


class Backend(Protocol):
    def get_password(self, service: str, name: str) -> str | None: ...
    def set_password(self, service: str, name: str, value: str) -> None: ...
    def delete_password(self, service: str, name: str) -> None: ...


class MemoryBackend:
    """Coffre en mémoire, séparé par dossier de données (un test = un dossier = un coffre)."""

    _vaults: dict[str, dict[tuple[str, str], str]] = {}

    def __init__(self, scope: str) -> None:
        self._data = self._vaults.setdefault(scope, {})

    def get_password(self, service: str, name: str) -> str | None:
        return self._data.get((service, name))

    def set_password(self, service: str, name: str, value: str) -> None:
        self._data[(service, name)] = value

    def delete_password(self, service: str, name: str) -> None:
        self._data.pop((service, name), None)


class KeyringBackend:
    """Coffre du système, via `keyring`. Les erreurs deviennent des `SecretStoreError` en français."""

    def __init__(self) -> None:
        import keyring
        import keyring.errors

        self._keyring = keyring
        self._errors = keyring.errors

    def _call(self, fn, *args):
        try:
            return fn(*args)
        except self._errors.PasswordDeleteError:
            return None
        except self._errors.KeyringError as exc:
            raise SecretStoreError(
                f"coffre du système indisponible ({type(exc).__name__}) : "
                "utilisez les variables d'environnement BROTRADING_<NOM>"
            ) from None

    def get_password(self, service: str, name: str) -> str | None:
        return self._call(self._keyring.get_password, service, name)

    def set_password(self, service: str, name: str, value: str) -> None:
        self._call(self._keyring.set_password, service, name, value)

    def delete_password(self, service: str, name: str) -> None:
        self._call(self._keyring.delete_password, service, name)


def env_name(name: str) -> str:
    return f"BROTRADING_{name.upper()}"


class SecretStore:
    def __init__(self, backend: Backend | None = None, env: Mapping[str, str] | None = None) -> None:
        self._env = os.environ if env is None else env
        if backend is None:
            if self._env.get(KEYRING_ENV, "").lower() == "memory":
                from brotrading.paths import data_dir

                backend = MemoryBackend(str(data_dir(self._env).resolve()))
            else:
                backend = KeyringBackend()
        self._backend = backend

    def __repr__(self) -> str:
        return f"SecretStore(backend={type(self._backend).__name__})"

    def get(self, name: str) -> SecretStr | None:
        value = self._env.get(env_name(name))
        if not value:
            value = self._backend.get_password(SERVICE, name)
        return SecretStr(value) if value else None

    def source(self, name: str) -> str | None:
        """D'où vient le secret : « environnement », « coffre » ou None."""
        if self._env.get(env_name(name)):
            return "environnement"
        return "coffre" if self._backend.get_password(SERVICE, name) else None

    def set(self, name: str, value: str) -> None:
        if len(value) > MAX_SECRET_CHARS:
            raise SecretTooLong(
                f"secret « {name} » trop long pour le coffre ({len(value)} caractères, maximum "
                f"{MAX_SECRET_CHARS}) : rangez-le dans un fichier (par exemple la clé PEM Kalshi) "
                "et indiquez son chemin dans la configuration"
            )
        self._backend.set_password(SERVICE, name, value)

    def delete(self, name: str) -> None:
        self._backend.delete_password(SERVICE, name)
