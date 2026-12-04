"""D-020 : renfort des oracles du lot 1 (IT-01, IT-02, IT-03) et de IT-18, après la relecture du lot 1.

La relecture a montré que 10 versions fausses du code passaient les oracles d'origine. Ce fichier
ajoute des tests ; il ne retire ni n'affaiblit aucun test existant. Toute valeur qui ressemble à un
secret est produite à l'exécution : le dépôt reste propre.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FAKE = "venues:\n  fake:\n    enabled: true\n"


def _config(tmp_path: Path, body: str, name: str = "brotrading.yaml") -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return str(path)


# --- IT-03 : le live depuis la ligne de commande ---------------------------------------------------


@pytest.fixture
def captured_mode(monkeypatch):
    import brotrading.node as node

    seen: dict[str, str] = {}

    def fake_run_node(prepared, decision, base, duration=None):
        seen["mode"] = decision.mode
        return 0

    monkeypatch.setattr(node, "run_node", fake_run_node)
    return seen


def test_cli_run_stays_paper_without_every_consent(bro_home, cli, tmp_path, captured_mode, monkeypatch):
    live_cfg = _config(tmp_path, f"mode: live\nstrategy: demo\n{FAKE}")
    paper_cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\n{FAKE}", "papier.yaml")

    assert cli("run", "--config", live_cfg).code == 0
    assert captured_mode["mode"] == "paper"

    # « LIVE » arrive sur une entrée qui n'est pas un terminal : ce n'est pas une confirmation.
    assert cli("run", "--config", live_cfg, "--live", stdin="LIVE\n").code == 0
    assert captured_mode["mode"] == "paper"

    monkeypatch.setenv("BROTRADING_I_UNDERSTAND_LIVE", "yes")
    assert cli("run", "--config", paper_cfg, "--live").code == 0
    assert captured_mode["mode"] == "paper"

    assert cli("run", "--config", live_cfg, "--live").code == 0
    assert captured_mode["mode"] == "live"


def test_kill_writes_flatten_flag(bro_home, cli):
    from brotrading.risk import KillSwitch

    assert cli("kill", "--flatten").code == 0
    assert KillSwitch(bro_home).flatten is True
    assert cli("unkill").code == 0
    assert cli("kill").code == 0
    kill = KillSwitch(bro_home)
    assert kill.engaged and kill.flatten is False


# --- IT-02 : coffre, variable d'environnement, wallet ----------------------------------------------


def test_environment_wins_over_vault():
    from brotrading.secrets import JUPITER_API_KEY, SERVICE, MemoryBackend, SecretStore, env_name

    backend = MemoryBackend("d020-priorite")
    backend.set_password(SERVICE, JUPITER_API_KEY, "valeur-du-coffre-" + os.urandom(4).hex())
    from_env = "valeur-de-env-" + os.urandom(4).hex()
    store = SecretStore(backend=backend, env={env_name(JUPITER_API_KEY): from_env})
    assert store.get(JUPITER_API_KEY).get_secret_value() == from_env
    assert store.source(JUPITER_API_KEY) == "environnement"


def test_secret_length_limit_is_exactly_1200():
    from brotrading.secrets import JUPITER_API_KEY, MemoryBackend, SecretStore, SecretTooLong

    store = SecretStore(backend=MemoryBackend("d020-longueur"), env={})
    store.set(JUPITER_API_KEY, "a" * 1200)
    with pytest.raises(SecretTooLong):
        store.set(JUPITER_API_KEY, "a" * 1201)


def test_wallet_show_never_echoes_an_unreadable_key(bro_home, cli, monkeypatch):
    from brotrading.secrets import SERVICE, SOLANA_KEY, SecretStore

    garbage = "illisible-" + os.urandom(12).hex()
    SecretStore()._backend.set_password(SERVICE, SOLANA_KEY, garbage)
    result = cli("wallet", "show")
    assert result.code == 0, result.text
    assert garbage not in result.text
    assert "illisible" in result.text.lower()

    monkeypatch.setenv("BROTRADING_SOLANA_PRIVATE_KEY", garbage + "-env")
    result = cli("wallet", "show")
    assert garbage not in result.text
    assert "BROTRADING_SOLANA_PRIVATE_KEY" in result.text


def test_argument_errors_never_echo_a_key(bro_home, cli):
    from solders.keypair import Keypair

    secret = str(Keypair())
    result = cli("wallet", "import", "--solana", secret)
    assert result.code == 2
    assert secret not in result.text


# --- IT-01 : la configuration refuse les secrets et parle français ----------------------------------


def _secret_samples() -> dict[str, str]:
    import eth_account
    from solders.keypair import Keypair

    wordlist = Path(eth_account.__file__).parent / "hdaccount" / "wordlist" / "english.txt"
    key = os.urandom(32).hex()
    words = " ".join(sorted(wordlist.read_text(encoding="utf-8").split())[:12])
    return {
        "hex 0x entre guillemets": f"strategies:\n  demo:\n    note: '0x{key}'\n",
        "hex 0x sans guillemets (entier YAML)": f"risk:\n  max_order_usd: 0x{key}\n",
        "hex 0X majuscule": f"strategies:\n  demo:\n    note: '0X{key}'\n",
        "hex de 128 caractères": f"strategies:\n  demo:\n    note: '{os.urandom(64).hex()}'\n",
        "tableau de 64 octets": f"strategies:\n  demo:\n    note: {list(os.urandom(64))}\n",
        "tableau de 64 octets en texte": f"strategies:\n  demo:\n    note: '{list(os.urandom(64))}'\n",
        "phrase de récupération": f"strategies:\n  demo:\n    note: '{words}'\n",
        "URL avec identifiants": (
            "research:\n  firecrawl_url: http://admin:" + os.urandom(6).hex() + "@localhost:3002\n"
        ),
        "clé en nom de clé": f"{Keypair()}: 1\n",
        "hex en nom de clé": f"0x{key}: 1\n",
    }


@pytest.mark.parametrize("label", list(_secret_samples()))
def test_config_refuses_secret_shapes_without_echoing_them(bro_home, cli, tmp_path, label):
    body = _secret_samples()[label]
    cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\n{FAKE}{body}")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0, label
    assert "secret" in result.text.lower(), result.text
    for token in re.findall(r"[0-9A-Za-z]{40,}", body):
        assert token not in result.text, label
        if re.fullmatch(r"0[xX][0-9a-fA-F]+", token):
            assert str(int(token, 16)) not in result.text, label
    assert "abandon ability" not in result.text.lower()


def test_secret_key_names_are_checked_inside_free_sections(bro_home, cli, tmp_path):
    cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\n{FAKE}strategies:\n  demo:\n    api_key: abc\n")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert "nom de clé réservé" in result.text


def test_polymarket_condition_id_is_not_a_secret(bro_home, cli, tmp_path):
    instrument = f"0x{os.urandom(32).hex()}-*.POLYMARKET"
    cfg = _config(tmp_path, f"mode: paper\nstrategy: demo\n{FAKE}risk:\n  whitelist: ['{instrument}']\n")
    result = cli("config", "check", "--config", cfg)
    assert result.code == 0, result.text


def test_config_errors_are_in_french(bro_home, cli, tmp_path):
    cfg = _config(
        tmp_path,
        f"mode: paper\nstrategy: demo\n{FAKE}risk:\n  max_order_usd: abc\n  max_strategy_errors: 2.5\n"
        "  max_daily_loss_usd: .inf\ninconnue: 1\n",
    )
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    text = result.text
    assert "nombre attendu" in text
    assert "entier" in text
    assert "fini" in text
    assert "clé inconnue" in text
    for english in ("Input should", "Extra inputs", "Field required", "should be"):
        assert english not in text


def test_unreadable_config_is_a_clear_error(bro_home, cli, tmp_path):
    folder = tmp_path / "dossier.yaml"
    folder.mkdir()
    result = cli("config", "check", "--config", str(folder))
    assert result.code != 0
    assert "Traceback" not in result.text
    cp1252 = tmp_path / "cp1252.yaml"
    cp1252.write_bytes("mode: paper\nstrategy: démo\n".encode("cp1252"))
    result = cli("config", "check", "--config", str(cp1252))
    assert result.code != 0
    assert "UTF-8" in result.text


def test_duplicate_user_strategy_names_are_refused(bro_home, cli, tmp_path):
    (tmp_path / "strategies").mkdir()
    source = "from brotrading.strategies import BroStrategy\n\nclass X(BroStrategy):\n    name = 'doublon'\n"
    for stem in ("un", "deux"):
        (tmp_path / "strategies" / f"{stem}.py").write_text(source, encoding="utf-8")
    cfg = _config(tmp_path, f"mode: paper\nstrategy: doublon\n{FAKE}")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert "double" in result.text


# --- IT-18 : la CI se déclenche à chaque push et garde Windows -------------------------------------


def test_ci_runs_on_push_and_pull_request_without_narrowing_the_matrix():
    doc = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    triggers = doc.get("on", doc.get(True))  # YAML 1.1 lit la clé `on` comme le booléen True
    assert isinstance(triggers, dict)
    assert "push" in triggers and "pull_request" in triggers
    for job in doc["jobs"].values():
        matrix = job.get("strategy", {}).get("matrix", {})
        assert "exclude" not in matrix and "include" not in matrix
