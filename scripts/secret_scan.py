"""Scan de secrets des fichiers suivis par git (et de l'index), sans dépendance obligatoire.

Usage :
    uv run python scripts/secret_scan.py            # fichiers suivis + index
    uv run python scripts/secret_scan.py --staged   # seulement le contenu indexé (ce qui sera committé)

Sortie : une ligne par constat `fichier:ligne : <type>`, jamais la valeur.
Code retour 0 si rien, 1 sinon.

Un vecteur de test public peut être autorisé ligne par ligne avec le commentaire
`secret-scan: allow` suivi d'une raison (pour un motif sur plusieurs lignes : sur sa première ligne).
Les fichiers non suivis par git ne sont pas scannés : ils ne partent pas avec un commit.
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

B58 = "1-9A-HJ-NP-Za-km-z"

# Motifs d'une ligne.
LINE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("clé privée PEM ou PGP", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("clé privée EVM (0x + 64 hex)", re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{64}(?![0-9A-Za-z])")),
    # Clé Solana exportée par Phantom : 64 octets en base58, soit 86 à 88 caractères.
    ("clé privée Solana (base58)", re.compile(rf"(?<![{B58}])[{B58}]{{86,88}}(?![{B58}])")),
    # 64 octets en base64 : 86 caractères puis « == ».
    (
        "clé privée (64 octets en base64)",
        re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{86}==(?![A-Za-z0-9+/=])"),
    ),
    (
        "secret affecté en clair",
        re.compile(
            r"(?i)(?:api[_-]?key|api[_-]?secret|passphrase|private[_-]?key|secret)\s*[:=]\s*"
            r"[\"'][^\"'\s]{16,}[\"']"
        ),
    ),
]

# Motifs sur le texte entier (peuvent s'étendre sur plusieurs lignes).
TEXT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # Fichier keypair Solana : tableau JSON de 64 entiers, sur une ou plusieurs lignes.
    ("keypair Solana (tableau de 64 octets)", re.compile(r"\[(?:\s*\d{1,3}\s*,){63}\s*\d{1,3}\s*\]")),
]

# Hexadécimal nu (64 ou 128 caractères) : seulement sur une ligne qui parle de clé, pas d'empreinte.
HEX_BARE = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-fA-F]{128}|[0-9a-fA-F]{64})(?![0-9A-Za-z])")
KEYISH = re.compile(r"(?i)(?:priv|secret|pk|key|wallet|seed|mnemonic)")
DIGESTISH = re.compile(r"(?i)(?:sha256|sha-256|sha512|digest|hash|empreinte|commit|signature|condition_id)")

WORD_RUN = re.compile(r"(?:\b[a-z]{3,8}\b[ ,]+){11,}\b[a-z]{3,8}\b")


def _bip39_words() -> frozenset[str]:
    """Liste BIP39 anglaise, si `eth-account` est installé (sinon ce contrôle est sauté)."""
    try:
        import eth_account

        path = Path(eth_account.__file__).parent / "hdaccount" / "wordlist" / "english.txt"
        return frozenset(path.read_text(encoding="utf-8").split())
    except (ImportError, OSError):
        return frozenset()


BIP39 = _bip39_words()


def _has_mnemonic(line: str) -> bool:
    """12 mots BIP39 consécutifs ou plus : une phrase de récupération (Phantom en a 12 ou 24)."""
    if not BIP39:
        return False
    for run in WORD_RUN.finditer(line):
        streak = 0
        for word in re.split(r"[ ,]+", run.group(0)):
            streak = streak + 1 if word in BIP39 else 0
            if streak >= 12:
                return True
    return False


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def tracked_files() -> list[Path]:
    tracked = set(_git("ls-files", "-z").split("\0"))
    staged = set(_git("diff", "--cached", "--name-only", "-z").split("\0"))
    names = tracked | staged
    return sorted(Path(n) for n in names if n and Path(n).is_file())


def staged_files() -> list[Path]:
    names = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0")
    return sorted(Path(n) for n in names if n)


def scan_text(text: str) -> list[tuple[int, str]]:
    findings: list[tuple[int, str]] = []
    lines = text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        if ALLOW_MARK in line:
            continue
        for label, pattern in LINE_PATTERNS:
            if pattern.search(line):
                findings.append((lineno, label))
        if HEX_BARE.search(line) and KEYISH.search(line) and not DIGESTISH.search(line):
            findings.append((lineno, "clé privée hexadécimale (64 ou 128 hex)"))
        if _has_mnemonic(line):
            findings.append((lineno, "phrase de récupération (12 mots BIP39 ou plus)"))
    for label, pattern in TEXT_PATTERNS:
        for match in pattern.finditer(text):
            lineno = text.count("\n", 0, match.start()) + 1
            if lineno <= len(lines) and ALLOW_MARK in lines[lineno - 1]:
                continue
            if (lineno, label) not in findings:
                findings.append((lineno, label))
    return sorted(findings)


def _read_worktree(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None


def _read_index(path: Path) -> str | None:
    proc = subprocess.run(["git", "show", f":{path.as_posix()}"], capture_output=True, check=False)
    return proc.stdout.decode("utf-8", errors="replace") if proc.returncode == 0 else None


def scan_files(files: list[Path], from_index: bool = False) -> list[str]:
    out: list[str] = []
    for path in files:
        if path.suffix in SKIP_SUFFIXES or path.name in SKIP_NAMES:
            continue
        text = _read_index(path) if from_index else _read_worktree(path)
        if text is None:
            continue
        for lineno, label in scan_text(text):
            out.append(f"{path.as_posix()}:{lineno} : {label}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan de secrets des fichiers suivis par git.")
    parser.add_argument("--staged", action="store_true", help="seulement le contenu indexé")
    args = parser.parse_args(argv)
    files = staged_files() if args.staged else tracked_files()
    findings = scan_files(files, from_index=args.staged)
    for line in findings:
        print(line)
    print(f"secret_scan : {len(files)} fichiers, {len(findings)} constat(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
