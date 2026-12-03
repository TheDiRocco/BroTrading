"""IT-19 (lot 6, CA-4) : `brotrading polymarket setup` (D-029, O-124 à O-126, O-132, O-133).

Avec le SDK officiel (`polymarket-client`, `SecureClient.create`) et la clé EVM du wallet :
- une seule confirmation (« oui »), avant tout appel : la création des identifiants L2
  (`POST /auth/api-key`, repli `GET /auth/derive-api-key` sur 400) est une écriture distante ;
- identifiants L2 rangés dans le coffre (`polymarket_api_key`, `polymarket_api_secret`,
  `polymarket_passphrase`), jamais affichés ;
- funder (Deposit Wallet par défaut, le signataire en `eoa`) et type affichés avec l'extrait de config ;
- état des approbations lu et affiché ; ni déploiement du Deposit Wallet ni envoi d'approbations
  (aucun `/submit` au relais, aucun appel au RPC Polygon) : polymarket.com s'en charge.

Doublure : `sdk_transport_class` remplace le transport du SDK (aucun réseau réel, aucune vraie clé).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "polymarket"
sys.path.insert(0, str(FIXTURES))

from polymarket_double import (  # noqa: E402
    API_KEY,
    API_PASSPHRASE,
    API_SECRET,
    DERIVED_KEY,
    DERIVED_PASSPHRASE,
    DERIVED_SECRET,
    expect_signer,
    read_journal,
    sdk_transport_class,
)

EVM_KEY = "0x" + "4c" * 32  # clé de test, construite à l'exécution
NAMES = ("polymarket_api_key", "polymarket_api_secret", "polymarket_passphrase")


def _signer() -> str:
    from eth_account import Account

    return Account.from_key(EVM_KEY).address


@pytest.fixture
def setup_env(bro_home, tmp_path, monkeypatch):
    """Installe la doublure du SDK ; rend (journal, lanceur)."""
    import polymarket.clients.secure as secure

    journal = tmp_path / "sdk.jsonl"
    journal.write_text("", encoding="utf-8")
    expect_signer(_signer())

    def _plan(plan: dict | None = None) -> Path:
        monkeypatch.setattr(secure, "SyncTransport", sdk_transport_class(journal, plan or {}))
        return journal

    return _plan


def _with_key(monkeypatch) -> None:
    monkeypatch.setenv("BROTRADING_EVM_PRIVATE_KEY", EVM_KEY)


def _stored() -> dict[str, str | None]:
    from brotrading.secrets import SecretStore

    store = SecretStore()
    values = {}
    for name in NAMES:
        secret = store.get(name)
        values[name] = secret.get_secret_value() if secret else None
    return values


def _calls(journal: Path) -> list[tuple[str, str, str]]:
    return [(e["method"], e["host"], e["path"]) for e in read_journal(journal) if e["kind"] == "sdk"]


def _no_remote_write_beyond_the_key(journal: Path) -> None:
    calls = _calls(journal)
    assert not [c for c in calls if c[2] == "/submit"], calls  # aucun déploiement, aucune approbation
    assert not [c for c in calls if "polygon" in c[1] or "rpc" in c[1]], calls
    writes = [c for c in calls if c[0] not in ("GET", "HEAD")]
    assert all(c[2] == "/auth/api-key" for c in writes), writes


def _no_secret_in(text: str) -> None:
    for value in (
        EVM_KEY,
        EVM_KEY[2:],
        API_KEY,
        API_SECRET,
        API_PASSPHRASE,
        DERIVED_KEY,
        DERIVED_SECRET,
        DERIVED_PASSPHRASE,
    ):
        assert value not in text, "secret affiché"
    assert "Traceback" not in text


def test_setup_without_an_evm_key_stops_before_any_request(setup_env, cli):
    journal = setup_env()
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code != 0, result.text
    assert "wallet import --evm" in result.text
    assert _calls(journal) == []
    assert _stored() == dict.fromkeys(NAMES)


@pytest.mark.parametrize("answer", ["non\n", "\n", ""])
def test_declining_the_confirmation_sends_nothing(setup_env, cli, monkeypatch, answer):
    _with_key(monkeypatch)
    journal = setup_env()
    result = cli("polymarket", "setup", stdin=answer)
    assert result.code != 0, result.text
    assert _signer() in result.text  # la question nomme le signataire
    assert _calls(journal) == []
    assert _stored() == dict.fromkeys(NAMES)
    _no_secret_in(result.text)


def test_confirmed_setup_stores_l2_credentials_and_prints_the_config_snippet(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env()
    beacon, _legacy = expect_signer(_signer())
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code == 0, result.text
    text = result.text

    calls = _calls(journal)
    created = [e for e in read_journal(journal) if e["kind"] == "sdk" and e["path"] == "/auth/api-key"]
    assert len(created) == 1 and created[0]["method"] == "POST", calls
    assert (created[0]["poly_address"] or "").lower() == _signer().lower()
    _no_remote_write_beyond_the_key(journal)

    assert _stored() == {
        "polymarket_api_key": API_KEY,
        "polymarket_api_secret": API_SECRET,
        "polymarket_passphrase": API_PASSPHRASE,
    }
    assert beacon in text  # funder = Deposit Wallet courant
    assert "signature_type: deposit" in text
    assert f'funder: "{beacon}"' in text
    assert "complètes" in text.lower()  # approbations
    _no_secret_in(text)


def test_existing_key_is_derived_after_a_400(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env({"auth": "400"})
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code == 0, result.text
    assert ("GET", "clob.polymarket.com", "/auth/derive-api-key") in _calls(journal)
    assert _stored() == {
        "polymarket_api_key": DERIVED_KEY,
        "polymarket_api_secret": DERIVED_SECRET,
        "polymarket_passphrase": DERIVED_PASSPHRASE,
    }
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


def test_undeployed_deposit_wallet_points_to_polymarket_and_deploys_nothing(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env({"deployed": "none"})
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code != 0, result.text
    assert "polymarket.com" in result.text
    assert _stored() == dict.fromkeys(NAMES)
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


def test_blocked_region_is_reported_and_nothing_is_stored(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env({"auth": "403"})
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code != 0, result.text
    assert "403" in result.text
    assert _stored() == dict.fromkeys(NAMES)
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


def test_missing_approvals_are_listed_and_never_sent(setup_env, cli, monkeypatch):
    from polymarket._internal.actions.relayer.approvals import _required_trading_approvals
    from polymarket.environments import PRODUCTION

    _with_key(monkeypatch)
    journal = setup_env({"approvals": "missing"})
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code == 0, result.text  # les identifiants sont rangés ; les approbations restent à faire
    text = result.text
    assert _stored()["polymarket_api_key"] == API_KEY
    erc20, _ = _required_trading_approvals(PRODUCTION._config)
    for approval in erc20[:2]:
        assert approval.spender.lower() in text.lower(), approval.spender
    assert "manquante" in text.lower()
    assert "polymarket.com" in text
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(text)


def test_unreadable_approvals_do_not_lose_the_credentials(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env({"approvals": "500"})
    result = cli("polymarket", "setup", stdin="oui\n")
    assert result.code == 0, result.text
    assert _stored()["polymarket_api_key"] == API_KEY
    assert "illisible" in result.text.lower()
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(result.text)


def test_eoa_uses_the_signer_as_funder_without_wallet_lookups(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env()
    result = cli("polymarket", "setup", "--signature-type", "eoa", stdin="oui\n")
    assert result.code == 0, result.text
    text = result.text
    assert "signature_type: eoa" in text
    assert _signer() in text
    assert not [c for c in _calls(journal) if c[2] == "/deployed"], _calls(journal)
    assert _stored()["polymarket_api_key"] == API_KEY
    _no_remote_write_beyond_the_key(journal)
    _no_secret_in(text)


def test_proxy_or_safe_without_a_funder_stops_before_any_request(setup_env, cli, monkeypatch):
    _with_key(monkeypatch)
    journal = setup_env()
    for kind in ("proxy", "safe"):
        result = cli("polymarket", "setup", "--signature-type", kind, stdin="oui\n")
        assert result.code != 0, result.text
        assert "--funder" in result.text
    assert _calls(journal) == []
    assert _stored() == dict.fromkeys(NAMES)
