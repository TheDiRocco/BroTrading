"""Scan de secrets des fichiers suivis par git (et de l'index), sans dépendance.

Usage :
    uv run python scripts/secret_scan.py            # fichiers suivis + index
    uv run python scripts/secret_scan.py --staged   # seulement le diff indexé

Sortie : une ligne par constat `fichier:ligne : <type>`, jamais la valeur.
Code retour 0 si rien, 1 sinon.

Un vecteur de test public peut être autorisé ligne par ligne avec le commentaire
`secret-scan: allow` suivi d'une raison.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ALLOW_MARK = "secret-scan: allow"

# Fichiers dont le contenu est fait d'empreintes (hachages), pas de secrets.
SKIP_SUFFIXES = {".lock", ".png", ".jpg", ".ico", ".whl", ".bundle"}
SKIP_NAMES = {"uv.lock", "FEATURES.json"}

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("clé privée PEM", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
    ("clé privée EVM (0x + 64 hex)", re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{64}(?![0-9A-Za-z])")),
    # Clé Solana exportée par Phantom : 64 octets en base58, soit 86 à 88 caractères.
    (
        "clé privée Solana (base58)",
        re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{86,88}(?![1-9A-HJ-NP-Za-km-z])"),
    ),
    # Fichier keypair Solana : tableau JSON de 64 entiers.
    ("keypair Solana (tableau de 64 octets)", re.compile(r"\[(?:\s*\d{1,3}\s*,){63}\s*\d{1,3}\s*\]")),
    (
        "secret affecté en clair",
        re.compile(
            r"(?i)(?:api[_-]?key|api[_-]?secret|passphrase|private[_-]?key|secret)\s*[:=]\s*[\"'][^\"'\s]{16,}[\"']"
        ),
    ),
]

# 64 hex sans 0x : seulement sur une ligne qui parle de clé, pas d'empreinte.
HEX64 = re.compile(r"(?<![0-9A-Za-z])[0-9a-fA-F]{64}(?![0-9A-Za-z])")
KEYISH = re.compile(r"(?i)(?:private|secret|\bpk\b|priv_?key)")
DIGESTISH = re.compile(r"(?i)(?:sha256|sha-256|digest|hash|empreinte|commit)")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def tracked_files() -> list[Path]:
    tracked = set(_git("ls-files", "-z").split("\0"))
    staged = set(_git("diff", "--cached", "--name-only", "-z").split("\0"))
    names = tracked | staged
    return sorted(Path(n) for n in names if n and Path(n).is_file())


def staged_files() -> list[Path]:
    names = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0")
    return sorted(Path(n) for n in names if n and Path(n).is_file())


def scan_text(text: str) -> list[tuple[int, str]]:
    findings: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARK in line:
            continue
        for label, pattern in PATTERNS:
            if pattern.search(line):
                findings.append((lineno, label))
        if HEX64.search(line) and KEYISH.search(line) and not DIGESTISH.search(line):
            findings.append((lineno, "clé privée hexadécimale (64 hex)"))
    return findings


def scan_files(files: list[Path]) -> list[str]:
    out: list[str] = []
    for path in files:
        if path.suffix in SKIP_SUFFIXES or path.name in SKIP_NAMES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, label in scan_text(text):
            out.append(f"{path.as_posix()}:{lineno} : {label}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan de secrets des fichiers suivis par git.")
    parser.add_argument("--staged", action="store_true", help="seulement les fichiers indexés")
    args = parser.parse_args(argv)
    files = staged_files() if args.staged else tracked_files()
    findings = scan_files(files)
    for line in findings:
        print(line)
    print(f"secret_scan : {len(files)} fichiers, {len(findings)} constat(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
