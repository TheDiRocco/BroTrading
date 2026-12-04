# LOT-8 · Docs, installation Windows, matrice API > CLI > MCP

- **But** : l'humain installe et lance BroTrading sur Windows en suivant le README seul.
- **Items** : IT-17 (CA-11, CA-12).
- **Dépend de** : tous les lots.
- **Avant tout code** : écrire puis geler `test_it17_docs.py` (D-016), vérifié rouge.

## Fichiers écrits
`README.md` (français), `docs/MATRICE.md` ou section du README, `scripts/install.ps1`, `brotrading.example.yaml` si utile.

## Critères testables
1. README en français :
   - installation Windows avec `scripts/install.ps1` (uv, Python 3.13, `uv sync --locked`) ;
   - papier ;
   - changer de stratégie ;
   - wallet Phantom (export de la clé d'un compte dédié) ;
   - passage en live (triple consentement) ;
   - kill switch ;
   - limites connues (plafond moteur sur les instruments découverts, R-006, R-007).
2. Matrice API > CLI > MCP par plateforme : l'API est retenue ; la CLI `jup` et le MCP `mcp.jup.ag` sont cités, avec la raison du choix.
3. Renvoi à l'audit open source (`AUDIT_FONDATION.md`) et à la base retenue (NautilusTrader, D-004).
4. L'exemple de config est en `mode: paper` et passe `config check`.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-17`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- La signature de code de `install.ps1`, et la publication sur un registre.
