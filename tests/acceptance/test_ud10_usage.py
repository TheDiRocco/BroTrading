"""UD-10 : l'usage chez l'humain : `doctor`, mode d'emploi, README.

- `doctor` contrôle la série de tours et, si la stratégie est `updown`, le modèle Foundry (sans l'appeler ;
  `--deep` l'appelle une fois).
- `docs/UPDOWN.md` va de l'installation au premier tour en papier sous Windows ; ses commandes existent.
- Le README présente la stratégie, dit qu'aucun avantage n'est prouvé, et l'avertissement TradingView.
"""

from __future__ import annotations

import os
import re
import shlex
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "updown"
KEY = "cle-doublure-" + os.urandom(12).hex()


@pytest.fixture
def doctor(bro_home, run_py, tmp_path, cli):
    assert cli("updown", "init", "--config", str(tmp_path / "updown.yaml")).code == 0
    path = tmp_path / "updown.yaml"

    def _run(*extra: str, plan: dict | None = None, resource: str = "ma-ressource", key: str = KEY):
        text = path.read_text("utf-8")
        text = re.sub(r"resource: \S+", f"resource: {resource}" if resource else 'resource: ""', text)
        path.write_text(re.sub(r"deployment: \S+", "deployment: mon-claude", text), encoding="utf-8")
        script = (
            f"import sys\nsys.path.insert(0, {str(FIXTURES)!r})\nfrom updown_double import install\n"
            f"install({str(tmp_path / 'j')!r}, {plan or {}!r}, 1.0)\nfrom brotrading.cli import main\n"
            f"sys.exit(main(['doctor', '--config', 'updown.yaml', *{list(extra)!r}]))\n"
        )
        return run_py(script, env={"BROTRADING_AZURE_FOUNDRY_API_KEY": key} if key else {}, timeout=60)

    return _run


def test_doctor_tout_pret(doctor):
    text = doctor().text
    assert re.search(r"\[OK\] jupiter_predict : tour SOL", text), text
    assert re.search(r"\[OK\] llm : mon-claude", text) and KEY not in text


def test_doctor_deep_appelle_le_modele_une_fois(doctor):
    text = doctor("--deep", plan={"llm": 0.5}).text
    assert re.search(r"\[OK\] llm \(appel réel\) : claude-doublure .*\$", text), text


@pytest.mark.parametrize(
    "kwargs, word", [({"key": ""}, "azure_foundry_api_key"), ({"resource": ""}, "llm.resource")]
)
def test_doctor_dit_ce_qui_manque_au_llm(doctor, kwargs, word):
    result = doctor(**kwargs)
    assert result.code == 1 and word in result.text


def _guide() -> str:
    return (ROOT / "docs" / "UPDOWN.md").read_text("utf-8")


def test_les_commandes_du_mode_d_emploi_existent():
    from brotrading.cli import build_parser

    lines = re.findall(r"^(?:uv run )?(brotrading .+)$", _guide(), re.M)
    assert len(lines) >= 8
    for line in lines:
        words = shlex.split(line.split(" #")[0])[1:]
        build_parser().parse_args(words)


def test_le_mode_d_emploi_est_complet_et_franc():
    text = _guide()
    for piece in ("uv sync --locked", "azure_foundry_api_key", "essai gratuit", "updown replay",
                  "updown check", "require_proof", "aucun avantage", "kill", "pays",
                  "TradingView"):  # fmt: skip
        assert piece in text, piece


def test_le_readme_presente_la_strategie():
    text = (ROOT / "README.md").read_text("utf-8")
    assert "docs/UPDOWN.md" in text and "docs/STRATEGIE_UPDOWN.md" in text
    assert re.search(r"TradingView.{0,400}conditions", text, re.S), (
        "l'avertissement sur le trading automatisé"
    )


def test_version_et_config_d_exemple_a_jour():
    sys.path.insert(0, str(ROOT / "src"))
    from brotrading.config import EXAMPLE_YAML

    assert "series" in EXAMPLE_YAML and "llm:" in EXAMPLE_YAML
