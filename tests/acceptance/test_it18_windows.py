"""IT-18 (lot 0, CA-1) : CI Windows + Linux présente, actions épinglées par SHA.

La résolution du lock pour Windows est prouvée par les commandes `uv export` / `uv pip compile`
de la vérification de l'item (FEATURES.json) ; ce fichier vérifie le workflow.
Renforcé par D-019 : la matrice doit servir au `runs-on`, et les étapes exigées sont des `run:`
exacts, sans `if` ni `continue-on-error`.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
REQUIRED_RUNS = (
    "uv sync --locked",
    "uv run python scripts/secret_scan.py",
    "uv run python scripts/verify.py --fast",
    "uv run python scripts/verify.py --e2e",
)


def _load():
    assert WORKFLOW.exists(), "workflow CI absent"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job_runners(job) -> set[str]:
    runs_on = job.get("runs-on")
    if isinstance(runs_on, str) and "${{" not in runs_on:
        return {runs_on}
    if isinstance(runs_on, str) and re.fullmatch(r"\$\{\{\s*matrix\.os\s*\}\}", runs_on.strip()):
        return set(job.get("strategy", {}).get("matrix", {}).get("os", []))
    return set()


def _verifying_jobs(doc):
    return [job for job in doc["jobs"].values() if any(s.get("run") for s in job.get("steps", []))]


def test_ci_runs_on_windows_and_linux():
    jobs = _verifying_jobs(_load())
    assert jobs, "aucun job qui lance des commandes"
    for job in jobs:
        runners = _job_runners(job)
        assert {"windows-latest", "ubuntu-latest"} <= runners, f"runners effectifs : {runners}"


def test_ci_actions_pinned_by_sha():
    text = WORKFLOW.read_text(encoding="utf-8")
    uses = re.findall(r"uses:\s*([^\s#]+)", text)
    assert uses, "aucune action"
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"action non épinglée par SHA : {ref}"


def test_ci_runs_required_steps_unconditionally():
    for job in _verifying_jobs(_load()):
        assert "if" not in job and "continue-on-error" not in job
        steps = {str(s.get("run", "")).strip(): s for s in job["steps"] if s.get("run")}
        for command in REQUIRED_RUNS:
            assert command in steps, f"étape absente : {command}"
            step = steps[command]
            assert "if" not in step, f"étape conditionnelle : {command}"
            assert not step.get("continue-on-error"), f"échec toléré : {command}"
