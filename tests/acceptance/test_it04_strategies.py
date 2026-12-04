"""IT-04 (lot 2, CA-2) : changer de stratégie = changer un nom ; stratégies maison ; Params validés."""

from __future__ import annotations

import textwrap

BUILTINS = ("demo", "ema_cross", "tv_signal", "threshold")

MA_STRAT = textwrap.dedent('''
    import os
    from pathlib import Path

    from brotrading.strategies import BroStrategy


    class MaStrat(BroStrategy):
        name = "ma_strat"
        description = "stratégie maison de l'oracle"

        class Params(BroStrategy.Params):
            mot: str = "bonjour"

        def on_start(self):
            Path(os.environ["BROTRADING_HOME"], "started.txt").write_text(self.params.mot, encoding="utf-8")
''')

PAS_BRO = textwrap.dedent('''
    class PasBro:
        name = "pas_bro"
''')

FAKE_ONLY = "venues:\n  fake:\n    enabled: true\n    interval_ms: 200\n"


def _project(tmp_path, strategy: str, extra: str = "") -> str:
    (tmp_path / "strategies").mkdir(exist_ok=True)
    (tmp_path / "strategies" / "ma_strat.py").write_text(MA_STRAT, encoding="utf-8")
    (tmp_path / "strategies" / "pas_bro.py").write_text(PAS_BRO, encoding="utf-8")
    cfg = tmp_path / "brotrading.yaml"
    cfg.write_text(f"mode: paper\nstrategy: {strategy}\n{FAKE_ONLY}{extra}", encoding="utf-8")
    return str(cfg)


def test_list_shows_builtin_and_user_strategies(bro_home, cli, tmp_path):
    cfg = _project(tmp_path, "demo")
    result = cli("strategies", "list", "--config", cfg)
    assert result.code == 0, result.text
    for name in BUILTINS:
        assert name in result.text
    assert "ma_strat" in result.text
    assert "intégrée" in result.text.lower()
    assert "maison" in result.text.lower()


def test_registry_discovers_and_creates(tmp_path):
    from brotrading.strategies import BroStrategy
    from brotrading.strategies.registry import StrategyError, discover

    _project(tmp_path, "demo")
    found = discover(tmp_path / "strategies")
    for name in (*BUILTINS, "ma_strat"):
        assert name in found
        assert issubclass(found[name].cls, BroStrategy)
    assert found["ma_strat"].origin == "maison"
    assert found["demo"].origin == "intégrée"
    assert found["pas_bro"].error and "BroStrategy" in found["pas_bro"].error
    params = found["ma_strat"].cls.Params(mot="salut")
    assert params.mot == "salut"
    try:
        found["ma_strat"].cls.Params(mot="x", inconnu=1)
    except Exception as exc:  # pydantic.ValidationError
        assert "inconnu" in str(exc)
    else:
        raise AssertionError("un paramètre inconnu doit être refusé")
    assert issubclass(StrategyError, Exception)


def test_switching_is_a_name_change_in_config(bro_home, cli, tmp_path):
    for name in ("demo", "ema_cross", "threshold", "tv_signal", "ma_strat"):
        cfg = _project(tmp_path, name)
        result = cli("config", "check", "--config", cfg)
        assert result.code == 0, f"{name} : {result.text}"


def test_class_not_inheriting_brostrategy_is_refused(bro_home, cli, tmp_path):
    cfg = _project(tmp_path, "pas_bro")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert "BroStrategy" in result.text


def test_unknown_strategy_lists_available_ones(bro_home, cli, tmp_path):
    cfg = _project(tmp_path, "inexistante")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert "inexistante" in result.text
    assert "demo" in result.text


def test_builtin_params_are_validated(bro_home, cli, tmp_path):
    cfg = _project(tmp_path, "ema_cross", "strategies:\n  ema_cross:\n    fast: 30\n    slow: 10\n")
    result = cli("config", "check", "--config", cfg)
    assert result.code != 0
    assert "fast" in result.text or "slow" in result.text


def test_run_uses_config_name_then_cli_override(bro_home, uv_cli, tmp_path):
    started = bro_home / "started.txt"
    cfg = _project(tmp_path, "ma_strat", "strategies:\n  ma_strat:\n    mot: salut\n")
    result = uv_cli("run", "--config", cfg, "--duration", "3")
    assert result.code == 0, result.text[-3000:]
    assert started.read_text(encoding="utf-8") == "salut"
    assert "stratégie : ma_strat" in result.text.lower()

    started.unlink()
    cfg = _project(tmp_path, "demo", "strategies:\n  ma_strat:\n    mot: override\n")
    result = uv_cli("run", "--config", cfg, "--strategy", "ma_strat", "--duration", "3")
    assert result.code == 0, result.text[-3000:]
    assert started.read_text(encoding="utf-8") == "override"
    assert "stratégie : ma_strat" in result.text.lower()

    result = uv_cli("run", "--config", cfg, "--strategy", "inexistante", "--duration", "3")
    assert result.code != 0
    assert "inexistante" in result.text
