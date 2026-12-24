# Gestes que toi seul peux faire

Aucun n'est urgent. Les quatre premiers suffisent pour essayer ; le dernier engage de l'argent.

| # | Geste | Durée | Retour arrière |
|---|---|---|---|
| 1 | Récupérer la version : `git switch main`, `git pull`, `uv sync --locked`, `uv run brotrading updown init` | 3 min | supprimer `updown.yaml` |
| 2 | Azure : déployer un modèle Claude sur une ressource Foundry (abonnement payant), remplir `llm` dans `updown.yaml`, puis `uv run brotrading secret set azure_foundry_api_key` | 15 min | `brotrading secret forget azure_foundry_api_key`, supprimer le déploiement |
| 3 | `uv run brotrading updown check`, puis `uv run brotrading updown replay --rounds 50 --max-usd 3` | 10 min, 1 à 2 $ | aucun effet durable |
| 4 | Laisser tourner `uv run brotrading run --config updown.yaml` (papier) | en continu, 1 à 4 $ d'Azure par jour | Ctrl+C |
| 5 | Réel, seulement si `updown report` dit « porte du réel : OUVERTE » : `docs/UPDOWN.md`, §6 | 20 min | `brotrading kill`, puis `mode: paper` |

Avant le geste 5 : vérifier que ton pays autorise ces marchés, et lire les vrais frais avec `updown check --order`.

## Dépôt

La stratégie est fusionnée dans `main` depuis le 2026-12-22 (`0be11de`). Les corrections du 2026-12-23 (U-D11, U-D12) y sont aussi (`32e31d2`). Celles du 2026-12-24 (U-D13, U-D14) sont sur `claude/macos`, à fusionner sur ton accord.
