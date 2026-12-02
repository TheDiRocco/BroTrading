"""Outillage commun des tests BroTrading (gelé avec les oracles).

- `bro_home` : dossier de données isolé (`BROTRADING_HOME`), coffre en mémoire (`BROTRADING_KEYRING=memory`).
- `cli` : lance `brotrading.cli.main` dans le processus et rend (code, stdout, stderr).
- `run_py` : exécute un script Python dans un sous-processus neuf (un nœud Nautilus par processus).
- `uv_cli` : lance la commande `brotrading` installée, dans un sous-processus.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class CliResult:
    code: int
    out: str
    err: str

    @property
    def text(self) -> str:
        return self.out + self.err


@pytest.fixture
def bro_home(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("BROTRADING_HOME", str(home))
    monkeypatch.setenv("BROTRADING_KEYRING", "memory")
    monkeypatch.delenv("BROTRADING_I_UNDERSTAND_LIVE", raising=False)
    for name in list(os.environ):
        if name.startswith("BROTRADING_") and name.endswith(("_KEY", "_SECRET", "_PASSPHRASE")):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return home


@pytest.fixture
def cli(capsys, monkeypatch):
    def _run(*args: str, stdin: str | None = None) -> CliResult:
        from brotrading.cli import main

        if stdin is not None:
            monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        try:
            code = main(list(args))
        except SystemExit as exc:  # argparse
            code = exc.code if isinstance(exc.code, int) else 2
        captured = capsys.readouterr()
        return CliResult(int(code or 0), captured.out, captured.err)

    return _run


@pytest.fixture
def run_py(tmp_path):
    def _run(script: str, env: dict[str, str] | None = None, timeout: int = 120) -> CliResult:
        path = tmp_path / "scenario.py"
        path.write_text(textwrap.dedent(script), encoding="utf-8")
        full_env = dict(os.environ)
        full_env.update({"PYTHONUTF8": "1"})
        if env:
            full_env.update(env)
        proc = subprocess.run(
            [sys.executable, str(path)], cwd=tmp_path, capture_output=True, text=True, timeout=timeout,
            env=full_env, encoding="utf-8", errors="replace",
        )
        return CliResult(proc.returncode, proc.stdout, proc.stderr)

    return _run


@pytest.fixture
def uv_cli(tmp_path):
    def _run(
        *args: str, env: dict[str, str] | None = None, stdin: str | None = None, timeout: int = 180
    ) -> CliResult:
        full_env = dict(os.environ)
        full_env.update({"PYTHONUTF8": "1"})
        if env:
            full_env.update(env)
        exe = Path(sys.executable).with_name("brotrading.exe" if os.name == "nt" else "brotrading")
        cmd = [str(exe), *args] if exe.exists() else [sys.executable, "-m", "brotrading", *args]
        proc = subprocess.run(
            cmd, cwd=tmp_path, capture_output=True, text=True, timeout=timeout, env=full_env, input=stdin,
            encoding="utf-8", errors="replace",
        )
        return CliResult(proc.returncode, proc.stdout, proc.stderr)

    return _run
