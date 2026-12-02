"""IT-01 (lot 1, CA-1 et CA-2) : `init`, `config check`, schéma strict, aucun secret dans la config."""

from __future__ import annotations

import pytest
import yaml


def test_init_writes_paper_example_and_refuses_overwrite(bro_home, cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    result = cli("init", "--config", str(cfg))
    assert result.code == 0, result.text
    data = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert data["mode"] == "paper"
    assert data["strategy"]
    again = cli("init", "--config", str(cfg))
    assert again.code != 0
    assert "--force" in again.text
    assert cli("init", "--config", str(cfg), "--force").code == 0


def test_example_config_is_valid(bro_home, cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    cli("init", "--config", str(cfg))
    result = cli("config", "check", "--config", str(cfg))
    assert result.code == 0, result.text
    assert "configuration valide" in result.text.lower()


def test_load_config_defaults_to_paper(tmp_path):
    from brotrading.config import load_config

    cfg = tmp_path / "c.yaml"
    cfg.write_text("strategy: demo\n", encoding="utf-8")
    config = load_config(cfg)
    assert config.mode == "paper"
    assert config.strategy == "demo"
    assert config.risk.max_order_usd > 0


@pytest.mark.parametrize(
    "snippet, field",
    [
        ("strategy: demo\nmode: real\n", "mode"),
        ("strategy: demo\nunknown_key: 1\n", "unknown_key"),
        ("strategy: demo\nrisk:\n  max_order_usd: -5\n", "max_order_usd"),
        ("strategy: demo\nvenues:\n  kalshi:\n    enabled: true\n    environment: prod\n", "environment"),
    ],
)
def test_invalid_config_names_the_field_in_french(tmp_path, cli, bro_home, snippet, field):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(snippet, encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0
    assert field in result.text
    assert "invalide" in result.text.lower()


def test_strategy_params_are_validated_strictly(tmp_path, cli, bro_home):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("strategy: demo\nstrategies:\n  demo:\n    amount_usdd: 3\n", encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0
    assert "amount_usdd" in result.text


def test_config_refuses_secrets(tmp_path, cli, bro_home):
    from solders.keypair import Keypair

    cfg = tmp_path / "c.yaml"
    cfg.write_text(f"strategy: demo\ntrader_id: '{Keypair()}'\n", encoding="utf-8")
    result = cli("config", "check", "--config", str(cfg))
    assert result.code != 0
    assert "secret" in result.text.lower()
    cfg.write_text("strategy: demo\nwallet:\n  private_key: abc\n", encoding="utf-8")
    assert cli("config", "check", "--config", str(cfg)).code != 0


def test_run_without_config_suggests_init(tmp_path, cli, bro_home):
    result = cli("run", "--config", str(tmp_path / "absent.yaml"))
    assert result.code != 0
    assert "brotrading init" in result.text
