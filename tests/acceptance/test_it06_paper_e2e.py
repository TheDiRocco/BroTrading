"""IT-06 (lot 2, CA-1) : `brotrading run` en papier, sans aucune clé, de bout en bout."""

from __future__ import annotations

import time

from solders.keypair import Keypair


def test_paper_run_from_init(bro_home, uv_cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    assert uv_cli("init", "--config", str(cfg)).code == 0
    kp = Keypair()
    secret = str(kp)
    t0 = time.monotonic()
    env = {"BROTRADING_SOLANA_PRIVATE_KEY": secret}
    result = uv_cli("run", "--config", str(cfg), "--duration", "8", env=env)
    elapsed = time.monotonic() - t0
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    for marker in ("mode papier", "stratégie : demo", "ordre simulé", "ordre rempli", "arrêt propre"):
        assert marker in low, marker
    assert secret not in result.text
    assert elapsed < 8 + 30
    log_file = bro_home / "logs" / "brotrading.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "arrêt propre" in content.lower()
    assert secret not in content


def test_venue_without_prerequisites_is_excluded_with_warning(bro_home, uv_cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(
        "mode: paper\nstrategy: demo\nvenues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"
        "  jupiter_predict:\n    enabled: true\n",
        encoding="utf-8",
    )
    result = uv_cli("run", "--config", str(cfg), "--duration", "5")
    assert result.code == 0, result.text[-3000:]
    low = result.text.lower()
    assert "jupiter_predict" in low
    assert "exclue" in low
    assert "warn" in low
    assert "ordre simulé" in low


def test_no_enabled_venue_is_a_clear_error(bro_home, uv_cli, tmp_path):
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text("mode: paper\nstrategy: demo\nvenues:\n  fake:\n    enabled: false\n", encoding="utf-8")
    result = uv_cli("run", "--config", str(cfg), "--duration", "3")
    assert result.code != 0
    assert "aucune plateforme" in result.text.lower()
