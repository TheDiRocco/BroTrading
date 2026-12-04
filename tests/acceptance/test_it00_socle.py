"""IT-00 (lot 0, CA-1) : le projet s'installe, `brotrading --version` répond, le dépôt refuse les secrets."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import brotrading

ROOT = Path(__file__).resolve().parents[2]


def test_version_command_prints_package_version(uv_cli):
    result = uv_cli("--version")
    assert result.code == 0, result.text
    assert f"brotrading {brotrading.__version__}" in result.out


def test_module_entry_point_matches_script(uv_cli):
    result = subprocess.run(
        [sys.executable, "-m", "brotrading", "--version"], capture_output=True, text=True, cwd=ROOT
    )
    assert result.returncode == 0, result.stderr
    assert brotrading.__version__ in result.stdout


def test_pyproject_pins_base_and_python_range():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert "nautilus_trader==2.0.0rc10" in deps
    assert data["project"]["requires-python"] == ">=3.13,<3.16"
    assert data["project"]["scripts"]["brotrading"] == "brotrading.cli:main"
    assert "exclude-newer" in data["tool"]["uv"]


def test_gitignore_covers_secrets_and_local_config():
    for name in ("cle.pem", "kalshi.key", "brotrading.yaml", ".env", ".brotrading/KILL"):
        proc = subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT)
        assert proc.returncode == 0, f"{name} devrait être ignoré par git"


def test_secret_scan_flags_generated_secrets(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import secret_scan
    finally:
        sys.path.pop(0)
    from solders.keypair import Keypair

    kp = Keypair()
    samples = {
        "solana": str(kp),
        "solana_bytes": str(list(bytes(kp))),
        "evm": "0x" + bytes(kp)[:32].hex(),
        "pem": "-----BEGIN RSA " + "PRIVATE KEY-----",  # construit à l'exécution : le dépôt reste propre
    }
    for label, text in samples.items():
        assert secret_scan.scan_text(text), f"{label} non détecté"
    assert not secret_scan.scan_text("sha256: " + "ab" * 32)
    assert not secret_scan.scan_text(str(kp.pubkey()))


def test_secret_scan_is_clean_on_repository():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "secret_scan.py")], cwd=ROOT, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout
