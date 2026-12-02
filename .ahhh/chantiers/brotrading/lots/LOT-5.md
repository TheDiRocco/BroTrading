# LOT-5 · Kalshi (adaptateur BroTrading, D-012)

- **But** : le bot lit Kalshi sans clé, signe ses requêtes, et place ou annule des ordres LIMIT en démo puis en production explicite.
- **Items** : IT-12 et IT-20 (CA-5).
- **Dépend de** : LOT-2.
- **Risques** : R-001, R-003, R-007 (API V2 connue par le code Nautilus seulement).
- **Avant tout code** : écrire puis geler `test_it12_kalshi_data.py` et `test_it20_kalshi_exec.py` (D-016), vérifiés rouges. Les doublures sont tirées des modèles Rust de Nautilus (commit `c448352`), lus et jamais recopiés.

## Fichiers écrits
`src/brotrading/venues/kalshi/{__init__,auth,http,data,execution,instruments,factories}.py`, fixtures `tests/fixtures/kalshi/`.

## Critères testables
1. Le REST public sans clé (`/markets`, `/markets/{ticker}/orderbook`) produit les instruments `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI`. La cotation NO est dérivée du carnet YES (achat NO à p = vente YES à 1 − p).
2. Signature : RSA-PSS SHA-256 de `timestamp_ms + METHOD + chemin sans query`, vérifiée par la clé publique sur des vecteurs générés (clé de test créée à la volée, jamais committée).
3. Environnement : démo (`external-api.demo.kalshi.co`) par défaut ; production (`external-api.kalshi.com`) seulement avec `mode: live` et `environment: production`. Le PEM est lu depuis un fichier, jamais depuis le coffre (O-009).
4. `markets kalshi <recherche>` liste les tickers copiables.
5. Ordres LIMIT seulement :
   - `POST /portfolio/events/orders` : bid ou ask sur le carnet YES, prix en dollars à 4 décimales, `client_order_id` ;
   - annulation : `DELETE /portfolio/events/orders/{id}` ;
   - suivi par `GET /portfolio/orders` et `/fills` ;
   - positions et solde ;
   - rapports de réconciliation.
6. Ouvrir le côté opposé d'une position existante (YES contre NO) est refusé par les règles, en papier comme en live.
7. Une réponse inconnue est un rejet explicite. L'identifiant de clé et le PEM n'apparaissent dans aucun journal.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-12`, puis `--item IT-20`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- WebSocket Kalshi : le REST est interrogé à intervalle (D-012).
- Ordres au marché : non disponibles.
- La sonde réelle en démo (`probe kalshi`, lot 7), lancée par l'humain.
