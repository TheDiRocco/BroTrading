"""IT-03 (lot 1, CA-10) : triple consentement du live, kill switch, verrou d'instance."""

from __future__ import annotations

import subprocess
import sys
import textwrap

import pytest
from brotrading.modes import resolve_mode


def test_paper_is_the_default():
    decision = resolve_mode("paper", live_flag=False, env={}, confirm=None)
    assert decision.mode == "paper"
    assert decision.warnings == []


@pytest.mark.parametrize(
    "config_mode, flag, env",
    [
        ("live", False, {"BROTRADING_I_UNDERSTAND_LIVE": "yes"}),
        ("paper", True, {"BROTRADING_I_UNDERSTAND_LIVE": "yes"}),
        ("live", True, {}),
        ("live", True, {"BROTRADING_I_UNDERSTAND_LIVE": "oui"}),
    ],
)
def test_live_needs_all_three_consents(config_mode, flag, env):
    decision = resolve_mode(config_mode, live_flag=flag, env=env, confirm=None)
    assert decision.mode == "paper"
    assert decision.warnings, "un refus du live doit être expliqué"


def test_live_with_env_consent():
    decision = resolve_mode("live", live_flag=True, env={"BROTRADING_I_UNDERSTAND_LIVE": "yes"}, confirm=None)
    assert decision.mode == "live"


def test_live_with_interactive_confirmation_sees_banner():
    seen: list[str] = []

    def confirm(banner: str) -> bool:
        seen.append(banner)
        return True

    decision = resolve_mode("live", live_flag=True, env={}, confirm=confirm, banner="Plateformes : jupiter")
    assert decision.mode == "live"
    assert seen and "jupiter" in seen[0] and "ARGENT RÉEL" in seen[0]
    refused = resolve_mode("live", live_flag=True, env={}, confirm=lambda banner: False)
    assert refused.mode == "paper"


def test_kill_and_unkill_commands(bro_home, cli):
    from brotrading.risk import KillSwitch

    result = cli("kill", "--reason", "test")
    assert result.code == 0
    assert "kill switch posé" in result.text.lower()
    assert KillSwitch(bro_home).engaged
    assert KillSwitch(bro_home).reason == "test"
    assert cli("unkill").code == 0
    assert not KillSwitch(bro_home).engaged


def test_instance_lock_in_same_process(tmp_path):
    from brotrading.lock import AlreadyRunning, InstanceLock

    first = InstanceLock(tmp_path / "brotrading.lock")
    first.acquire()
    try:
        with pytest.raises(AlreadyRunning):
            InstanceLock(tmp_path / "brotrading.lock").acquire()
    finally:
        first.release()
    with InstanceLock(tmp_path / "brotrading.lock"):
        pass


def test_instance_lock_across_processes(tmp_path):
    from brotrading.lock import InstanceLock

    lock_path = tmp_path / "brotrading.lock"
    script = textwrap.dedent(f"""
        from brotrading.lock import InstanceLock, AlreadyRunning
        try:
            InstanceLock(r"{lock_path}").acquire()
            print("ACQUIS")
        except AlreadyRunning as exc:
            print("REFUS", exc)
    """)
    with InstanceLock(lock_path):
        proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert "REFUS" in proc.stdout, proc.stdout + proc.stderr
    assert "déjà" in proc.stdout


def test_second_run_is_refused_by_the_lock(bro_home, cli, tmp_path):
    from brotrading.lock import InstanceLock

    cfg = tmp_path / "brotrading.yaml"
    assert cli("init", "--config", str(cfg)).code == 0
    with InstanceLock(bro_home / "brotrading.lock"):
        result = cli("run", "--config", str(cfg), "--duration", "1")
    assert result.code != 0
    assert "déjà" in result.text
