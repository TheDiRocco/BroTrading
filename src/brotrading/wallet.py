"""Wallet Phantom : clé Solana (base58 ou tableau JSON) et clé EVM (Polymarket), jamais affichées."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from pydantic import SecretStr
from solders.keypair import Keypair

from brotrading.secrets import EVM_KEY, SOLANA_KEY, SecretStore

HEX64 = re.compile(r"[0-9a-fA-F]{64}")


class WalletError(ValueError):
    """Clé invalide. Le message ne contient jamais la valeur fournie."""


def _guard(fn, message: str):
    try:
        return fn()
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:  # solders peut lever une PanicException (BaseException)
        raise WalletError(message) from None


def parse_solana_secret(text: str) -> Keypair:
    """Clé exportée de Phantom (base58, 64 octets) ou fichier keypair (tableau JSON de 64 entiers)."""
    raw = text.strip()
    if raw.startswith("["):
        def from_array() -> Keypair:
            values = json.loads(raw)
            if not isinstance(values, list) or len(values) != 64:
                raise ValueError
            if not all(isinstance(v, int) for v in values):
                raise ValueError
            return Keypair.from_bytes(bytes(values))

        return _guard(from_array, "clé Solana invalide : tableau JSON de 64 octets attendu")
    return _guard(
        lambda: Keypair.from_base58_string(raw),
        "clé Solana invalide : clé privée exportée de Phantom attendue (base58, 64 octets)",
    )


def normalize_evm_key(text: str) -> str:
    raw = text.strip()
    if raw.lower().startswith("0x"):
        raw = raw[2:]
    if not HEX64.fullmatch(raw):
        raise WalletError("clé EVM invalide : 64 caractères hexadécimaux attendus (avec ou sans 0x)")
    return raw.lower()


def evm_address_from_key(text: str) -> str:
    from eth_account import Account

    key = normalize_evm_key(text)
    return _guard(lambda: Account.from_key(bytes.fromhex(key)).address, "clé EVM invalide")


@dataclass(frozen=True)
class Wallet:
    """Adresses publiques et accès explicite aux clés. `repr` et `str` ne montrent que les adresses."""

    solana_address: str | None = None
    evm_address: str | None = None
    _solana_secret: SecretStr | None = field(default=None, repr=False)
    _evm_secret: SecretStr | None = field(default=None, repr=False)

    def __repr__(self) -> str:
        return f"Wallet(solana={self.solana_address or '-'}, evm={self.evm_address or '-'})"

    __str__ = __repr__

    def solana_keypair(self) -> Keypair:
        if self._solana_secret is None:
            raise WalletError("aucune clé Solana : lancez `brotrading wallet import --solana`")
        return parse_solana_secret(self._solana_secret.get_secret_value())

    def evm_private_key(self) -> str:
        if self._evm_secret is None:
            raise WalletError("aucune clé EVM : lancez `brotrading wallet import --evm`")
        return "0x" + normalize_evm_key(self._evm_secret.get_secret_value())


def load_wallet(store: SecretStore) -> Wallet:
    """Lit les clés du coffre (ou de l'environnement). Une clé illisible lève `WalletError`."""
    solana_secret = store.get(SOLANA_KEY)
    evm_secret = store.get(EVM_KEY)
    solana_address = evm_address = None
    if solana_secret is not None:
        solana_address = str(parse_solana_secret(solana_secret.get_secret_value()).pubkey())
    if evm_secret is not None:
        evm_address = evm_address_from_key(evm_secret.get_secret_value())
    return Wallet(solana_address, evm_address, solana_secret, evm_secret)
