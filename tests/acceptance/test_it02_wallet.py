"""IT-02 (lot 1, CA-8) : clé Phantom importée, adresses seulement affichées, aucun secret qui fuit."""

from __future__ import annotations

import json
import logging

import pytest
from solders.keypair import Keypair

# Vecteur public de la documentation eth-account (jamais un vrai fonds).
EVM_KEY = "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"  # secret-scan: allow doc
EVM_ADDR = "0x2c7536E3605D9C16a7a3D7b1898e529396a65c23"


def test_import_solana_base58_shows_address_only(bro_home, cli):
    kp = Keypair()
    result = cli("wallet", "import", "--solana", stdin=str(kp) + "\n")
    assert result.code == 0, result.text
    assert str(kp.pubkey()) in result.text
    assert str(kp) not in result.text
    shown = cli("wallet", "show")
    assert str(kp.pubkey()) in shown.text
    assert str(kp) not in shown.text


def test_import_solana_json_array(bro_home, cli):
    kp = Keypair()
    result = cli("wallet", "import", "--solana", stdin=json.dumps(list(bytes(kp))) + "\n")
    assert result.code == 0, result.text
    assert str(kp.pubkey()) in result.text


def test_import_evm_hex_with_or_without_prefix(bro_home, cli):
    for text in (EVM_KEY, "0x" + EVM_KEY):
        result = cli("wallet", "import", "--evm", stdin=text + "\n")
        assert result.code == 0, result.text
        assert EVM_ADDR in result.text
        assert EVM_KEY not in result.text


def test_invalid_key_is_refused_without_echo(bro_home, cli):
    bad = "x" * 70
    result = cli("wallet", "import", "--solana", stdin=bad + "\n")
    assert result.code != 0
    assert bad not in result.text


def test_wallet_show_when_empty_and_forget(bro_home, cli):
    shown = cli("wallet", "show")
    assert shown.code == 0
    assert "non configur" in shown.text.lower()
    kp = Keypair()
    cli("wallet", "import", "--solana", stdin=str(kp) + "\n")
    assert cli("wallet", "forget", "--solana").code == 0
    assert str(kp.pubkey()) not in cli("wallet", "show").text


def test_env_variable_overrides_keyring(bro_home, cli, monkeypatch):
    kp = Keypair()
    monkeypatch.setenv("BROTRADING_SOLANA_PRIVATE_KEY", str(kp))
    assert str(kp.pubkey()) in cli("wallet", "show").text


def test_wallet_object_never_reveals_secrets(bro_home, caplog):
    from brotrading.secrets import EVM_KEY as EVM_NAME
    from brotrading.secrets import SOLANA_KEY, SecretStore
    from brotrading.wallet import load_wallet

    kp = Keypair()
    store = SecretStore()
    store.set(SOLANA_KEY, str(kp))
    store.set(EVM_NAME, EVM_KEY)
    wallet = load_wallet(store)
    assert wallet.solana_address == str(kp.pubkey())
    assert wallet.evm_address == EVM_ADDR
    caplog.set_level(logging.DEBUG)
    logging.getLogger("brotrading").info("wallet=%s %r", wallet, wallet)
    for text in (repr(wallet), str(wallet), caplog.text, repr(store.get(SOLANA_KEY))):
        assert str(kp) not in text
        assert EVM_KEY not in text
    assert wallet.solana_keypair().pubkey() == kp.pubkey()


def test_secret_too_long_for_windows_vault_is_refused(bro_home):
    from brotrading.secrets import SecretStore, SecretTooLong

    with pytest.raises(SecretTooLong) as excinfo:
        SecretStore().set("kalshi_api_key_id", "A" * 2000)
    assert "fichier" in str(excinfo.value).lower()
