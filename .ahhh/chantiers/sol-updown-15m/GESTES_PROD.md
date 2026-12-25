# Gestes que toi seul peux faire

Aucun n'est urgent. Les quatre premiers suffisent pour essayer, le cinquième vérifie nos calculs ; le dernier engage de l'argent.

| # | Geste | Durée | Retour arrière |
|---|---|---|---|
| 1 | Récupérer la version : `git switch main`, `git pull`, `uv sync --locked`, `uv run brotrading updown init` | 3 min | supprimer `updown.yaml` |
| 2 | Azure : déployer un modèle Claude sur une ressource Foundry (abonnement payant), remplir `llm` dans `updown.yaml`, puis `uv run brotrading secret set azure_foundry_api_key` | 15 min | `brotrading secret forget azure_foundry_api_key`, supprimer le déploiement |
| 3 | `uv run brotrading updown check`, puis `uv run brotrading updown replay --rounds 50 --max-usd 3` | 10 min, 1 à 2 $ | aucun effet durable |
| 4 | Laisser tourner `uv run brotrading run --config updown.yaml` (papier) | en continu, 1 à 4 $ d'Azure par jour | Ctrl+C |
| 5 | Comparer nos formules à ton graphique TradingView : `docs/VALIDATION_TRADINGVIEW.md` | 10 min | aucun effet sur le bot |
| 6 | Réel, seulement si `updown report` dit « porte du réel : OUVERTE » : `docs/UPDOWN.md`, §6 | 20 min | `brotrading kill`, puis `mode: paper` |

Avant le geste 6 : faire le geste 5, vérifier que ton pays autorise ces marchés, et lire les vrais frais avec `updown check --order`.

## Dépôt

La stratégie est fusionnée dans `main` depuis le 2026-12-22 (`0be11de`). Les corrections du 2026-12-23 (U-D11, U-D12) y sont aussi (`32e31d2`). Celles des 24 et 25 décembre (U-D13 à U-D19) sont réunies sur `claude/loving-einstein-ag5cc1` ; tu as accepté le 25 qu'elles rejoignent `main` si leur CI est verte.
