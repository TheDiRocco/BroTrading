"""IT-18 (lot 0, CA-1) : CI Windows + Linux présente, actions épinglées par SHA.

La résolution du lock pour Windows est prouvée par les commandes `uv export` / `uv pip compile`
de la vérification de l'item (FEATURES.json) ; ce fichier vérifie le workflow.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _load():
    assert WORKFLOW.exists(), "workflow CI absent"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _runners(doc) -> set[str]:
    runners: set[str] = set()
    for job in doc["jobs"].values():
        runs_on = job.get("runs-on")
        if isinstance(runs_on, str) and "${{" not in runs_on:
            runners.add(runs_on)
        matrix = job.get("strategy", {}).get("matrix", {})
        for value in matrix.get("os", []):
            runners.add(value)
    return runners


def test_ci_runs_on_windows_and_linux():
    runners = _runners(_load())
    assert "windows-latest" in runners
    assert "ubuntu-latest" in runners


def test_ci_actions_pinned_by_sha():
    text = WORKFLOW.read_text(encoding="utf-8")
    uses = re.findall(r"uses:\s*([^\s#]+)", text)
    assert uses, "aucune action"
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"action non épinglée par SHA : {ref}"


def test_ci_runs_fast_verification_and_e2e():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "scripts/verify.py --fast" in text
    assert "scripts/verify.py --e2e" in text
    assert "uv sync --locked" in text
