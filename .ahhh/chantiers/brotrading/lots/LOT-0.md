# LOT-0 · Socle : projet, lock, harnais, scan de secrets, résolution Windows, CI

- **But** : un projet qui s'installe, se vérifie et refuse les secrets, sur Linux et Windows.
- **Pourquoi d'abord** : c'est le filet des lots suivants (CADRAGE §1).
- **Items** : IT-00, IT-18 (CA-1).
- **Dépend de** : rien. **Risques** : R-005 (Nautilus en release candidate).
- **Oracles gelés** : `tests/acceptance/test_it00_socle.py`, `tests/acceptance/test_it18_windows.py`, `tests/conftest.py`.

## Fichiers écrits
`pyproject.toml`, `uv.lock`, `.gitignore`, `src/brotrading/{__init__,__main__,cli}.py`, `scripts/{verify,secret_scan}.py`, `.github/workflows/ci.yml`.

## Critères testables
1. `brotrading --version` et `python -m brotrading --version` affichent `brotrading <version>`.
2. `pyproject.toml` épingle `nautilus_trader==2.0.0rc10`, `requires-python = ">=3.13,<3.16"`, le script `brotrading` et `exclude-newer` ; `uv lock --check` passe.
3. `.gitignore` couvre `*.pem`, `*.key`, `brotrading.yaml`, `.env`, `.brotrading/`.
4. `scripts/secret_scan.py` détecte une clé Solana (base58 et tableau JSON), une clé EVM et un PEM, ignore un sha256 et une adresse publique, et le dépôt est propre.
5. Le lock s'exporte et se résout pour `x86_64-pc-windows-msvc` / Python 3.13 en roues binaires seulement.
6. `.github/workflows/ci.yml` : `ubuntu-latest` et `windows-latest`, chaque `uses:` épinglé par SHA de 40 caractères, `uv sync --locked`, `scripts/verify.py --fast` et `--e2e`.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-00`
- `uv run python scripts/verify.py --item IT-18`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- Lancer la CI : c'est une écriture distante, et le push est bloqué (D-006). Le workflow est vérifié statiquement ; sa première exécution est un geste de l'humain.
- `scripts/install.ps1` (lot 8).
