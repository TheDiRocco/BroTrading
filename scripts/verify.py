"""Harnais de vérification de BroTrading, en trois niveaux.

    uv run python scripts/verify.py --fast        # oracles des items passing + tests unitaires
    uv run python scripts/verify.py --full        # lock, lint, scan de secrets, tout ce qui précède,
                                                  # et contrôle que les oracles des items failing sont rouges
    uv run python scripts/verify.py --e2e         # parcours réel : `brotrading run` en papier (FAKE)
    uv run python scripts/verify.py --item IT-05  # les commandes de vérification d'un item

« Vert » = aucune régression par rapport au T0 (0 test) et oracles des items `passing` verts.
Les oracles gelés (sha256 dans `FEATURES.json`) sont contrôlés à chaque niveau sauf `--e2e`.
Les oracles des items `failing` et `blocked` sont attendus rouges.

La sortie complète va dans `.ahhh/run/verify/<horodatage>-<niveau>.log` ; l'écran ne montre
qu'un résumé, avec une ligne `ERROR: <cause>` par échec.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FEATURES = ROOT / ".ahhh" / "chantiers" / "brotrading" / "FEATURES.json"
LOG_DIR = ROOT / ".ahhh" / "run" / "verify"
PYTEST_SUMMARY = re.compile(r"(\d+) (passed|failed|error|errors|skipped|deselected|xfailed|xpassed)")


@dataclass
class Step:
    name: str
    ok: bool
    detail: str
    expected_red: bool = False


@dataclass
class Report:
    level: str
    steps: list[Step] = field(default_factory=list)
    log_lines: list[str] = field(default_factory=list)

    def add(self, step: Step, output: str) -> None:
        self.steps.append(step)
        self.log_lines.append(f"===== {step.name} : {'OK' if step.ok else 'ÉCHEC'} ({step.detail})")
        self.log_lines.append(output)


# Délai par commande : la plus longue des suites (test_d032_renfort) dure environ 16 min sur 4 cœurs.
COMMAND_TIMEOUT_SECS = 1800


def run_split(
    cmd: list[str], env: dict[str, str] | None = None, timeout: int = COMMAND_TIMEOUT_SECS
) -> tuple[int, str, str]:
    """Lance une commande ; rend (code, stdout, stderr). `UV_LOCKED=1` : uv ne réécrit jamais le lock."""
    full_env = dict(os.environ)
    full_env.setdefault("PYTHONUTF8", "1")
    # uv refuse `UV_LOCKED` avec `--frozen` ou `UV_FROZEN`, même hérités de l'environnement de lancement.
    if "--frozen" in cmd:  # `--frozen` lit déjà le lock tel quel
        full_env.pop("UV_LOCKED", None)
    else:
        full_env.pop("UV_FROZEN", None)
        full_env["UV_LOCKED"] = "1"
    if env:
        full_env.update(env)
    try:
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, env=full_env, timeout=timeout, encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        return 124, "", f"timeout après {timeout} s : {exc}"
    except FileNotFoundError as exc:
        return 127, "", f"commande introuvable : {exc}"
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def run(
    cmd: list[str], env: dict[str, str] | None = None, timeout: int = COMMAND_TIMEOUT_SECS
) -> tuple[int, str]:
    rc, out, err = run_split(cmd, env, timeout)
    return rc, out + err


def pytest_counts(output: str) -> dict[str, int]:
    """Compteurs de la ligne de résumé de pytest (sur stdout seul : uv écrit sur stderr)."""
    counts: dict[str, int] = {}
    tail = "\n".join(output.strip().splitlines()[-5:])
    for number, kind in PYTEST_SUMMARY.findall(tail):
        key = "error" if kind.startswith("error") else kind
        counts[key] = counts.get(key, 0) + int(number)
    return counts


def judge_pytest(rc: int, output: str) -> tuple[bool, str]:
    """Un oracle passe si pytest rapporte N passés, 0 échec, 0 erreur, N > 0 (rc 5 = aucun test = échec)."""
    counts = pytest_counts(output)
    passed, failed, errors = counts.get("passed", 0), counts.get("failed", 0), counts.get("error", 0)
    detail = f"rc={rc}, {passed} passés, {failed} échecs, {errors} erreurs"
    if rc == 5:
        return False, detail + " (aucun test collecté)"
    return rc == 0 and passed > 0 and failed == 0 and errors == 0, detail


def run_command(cmd: str) -> tuple[bool, str, str]:
    argv = shlex.split(cmd)
    rc, out, err = run_split(argv)
    if "pytest" in argv:
        ok, detail = judge_pytest(rc, out)
    else:
        ok, detail = rc == 0, f"rc={rc}"
    return ok, detail, out + err


def load_features(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def item_by_id(features: dict, item_id: str) -> dict:
    for item in features["items"]:
        if item["id"] == item_id:
            return item
    raise SystemExit(f"ERROR: item inconnu : {item_id}")


def verify_item(report: Report, item: dict, expect_red: bool = False) -> None:
    all_ok = True
    details: list[str] = []
    outputs: list[str] = []
    for cmd in item["verification"]:
        ok, detail, output = run_command(cmd)
        details.append(f"`{cmd}` → {detail}")
        outputs.append(f"$ {cmd}\n{output}")
        if not ok:
            all_ok = False
            break
    name = f"{item['id']} ({item['statut']})"
    if expect_red:
        # Attendu rouge : un oracle qui passe avant l'implémentation est suspect.
        step = Step(name, ok=not all_ok, detail="; ".join(details), expected_red=True)
        if all_ok:
            step.detail += " — SUSPECT : passe alors que l'item n'est pas fait"
    else:
        step = Step(name, ok=all_ok, detail="; ".join(details))
    report.add(step, "\n".join(outputs))


def oracle_digest(path: Path) -> str:
    """sha256 du fichier en fins de ligne LF : une extraction Windows (CRLF) donne la même empreinte."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def frozen_oracles(report: Report, features: dict) -> None:
    """Un oracle gelé (sha256 renseigné dans FEATURES.json) ne change plus : sinon c'est un échec."""
    changed: list[str] = []
    frozen = 0
    for entry in features.get("oracles", []):
        digest = entry.get("sha256")
        if not digest:
            continue
        frozen += 1
        path = ROOT / entry["chemin"]
        actual = oracle_digest(path) if path.is_file() else "absent"
        if actual != digest:
            changed.append(f"{entry['chemin']} ({entry['item']})")
    detail = f"{frozen} oracle(s) gelé(s), " + (f"modifiés : {', '.join(changed)}" if changed else "intacts")
    report.add(Step("oracles gelés", not changed, detail), "")


def unit_tests(report: Report) -> None:
    unit_dir = ROOT / "tests" / "unit"
    if not any(unit_dir.glob("test_*.py")):
        report.add(Step("tests unitaires", True, "aucun test unitaire pour l'instant"), "")
        return
    rc, out, err = run_split(["uv", "run", "pytest", "tests/unit", "-q"])
    ok, detail = judge_pytest(rc, out)
    report.add(Step("tests unitaires", ok, detail), out + err)


def simple(report: Report, name: str, cmd: list[str]) -> None:
    rc, output = run(cmd)
    report.add(Step(name, rc == 0, f"rc={rc}"), output)


def level_fast(report: Report, features: dict) -> None:
    frozen_oracles(report, features)
    for item in features["items"]:
        if item["statut"] == "passing":
            verify_item(report, item)
    unit_tests(report)


def level_full(report: Report, features: dict) -> None:
    simple(report, "uv lock --check", ["uv", "lock", "--check"])
    simple(report, "ruff check", ["uv", "run", "ruff", "check", "src", "tests", "scripts"])
    simple(report, "compileall", ["uv", "run", "python", "-m", "compileall", "-q", "src", "scripts"])
    simple(report, "scan de secrets", ["uv", "run", "python", "scripts/secret_scan.py"])
    level_fast(report, features)
    for item in features["items"]:
        if item["statut"] in ("failing", "blocked"):
            verify_item(report, item, expect_red=True)


def level_e2e(report: Report, features: dict) -> None:
    """Parcours réel. Non applicable tant que l'item du parcours papier (IT-06) n'est pas `passing`."""
    e2e_item = item_by_id(features, "IT-06")
    if e2e_item["statut"] != "passing":
        report.add(Step("e2e", True, f"non applicable : IT-06 est {e2e_item['statut']}"), "")
        return
    with tempfile.TemporaryDirectory(prefix="brotrading-e2e-") as tmp:
        home = Path(tmp)
        env = {"BROTRADING_HOME": str(home), "BROTRADING_KEYRING": "memory"}
        cfg = home / "brotrading.yaml"
        rc, out_init = run(["uv", "run", "brotrading", "init", "--config", str(cfg)], env=env, timeout=120)
        if rc != 0:
            report.add(Step("e2e : brotrading init", False, f"rc={rc}"), out_init)
            return
        rc, output = run(
            ["uv", "run", "brotrading", "run", "--config", str(cfg), "--duration", "8"], env=env, timeout=180
        )
        markers = ["mode papier", "ordre simulé", "arrêt propre"]
        missing = [m for m in markers if m not in output.lower()]
        ok = rc == 0 and not missing
        detail = f"rc={rc}" + (f", marqueurs absents : {missing}" if missing else "")
        report.add(Step("e2e : brotrading run (papier, FAKE)", ok, detail), out_init + "\n" + output)


def write_log(report: Report) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    path = LOG_DIR / f"{stamp}-{report.level}.log"
    path.write_text("\n".join(report.log_lines), encoding="utf-8")
    return path


def summarize(report: Report, log_path: Path) -> int:
    regressions = [s for s in report.steps if not s.ok and not s.expected_red]
    suspects = [s for s in report.steps if s.expected_red and not s.ok]
    expected_red = [s for s in report.steps if s.expected_red and s.ok]
    green = [s for s in report.steps if s.ok and not s.expected_red]
    print(f"verify --{report.level} : {len(green)} vert(s), {len(expected_red)} rouge(s) attendu(s), "
          f"{len(regressions)} échec(s), {len(suspects)} suspect(s)")
    for s in regressions:
        print(f"ERROR: {s.name} : {s.detail}")
    for s in suspects:
        print(f"ERROR: {s.name} : {s.detail}")
    print(f"journal complet : {log_path.relative_to(ROOT)}")
    verdict = "VERT" if not regressions and not suspects else "ROUGE"
    print(f"verdict : {verdict}")
    return 0 if verdict == "VERT" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harnais de vérification de BroTrading.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fast", action="store_true")
    group.add_argument("--full", action="store_true")
    group.add_argument("--e2e", action="store_true")
    group.add_argument("--item", metavar="IT-NN")
    parser.add_argument("--features", type=Path, default=DEFAULT_FEATURES)
    args = parser.parse_args(argv)
    features = load_features(args.features)

    if args.item:
        report = Report(level=f"item-{args.item}")
        frozen_oracles(report, features)
        verify_item(report, item_by_id(features, args.item))
    elif args.fast:
        report = Report(level="fast")
        level_fast(report, features)
    elif args.full:
        report = Report(level="full")
        level_full(report, features)
    else:
        report = Report(level="e2e")
        level_e2e(report, features)
    return summarize(report, write_log(report))


if __name__ == "__main__":
    sys.exit(main())
