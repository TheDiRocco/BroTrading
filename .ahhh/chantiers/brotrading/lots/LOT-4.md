# LOT-4 · Jupiter Prediction (données et exécution)

- **But** : le bot lit les marchés de prédiction Jupiter, achète, vend en partie, ferme, et suit ses positions.
- **Items** : IT-09 et IT-10 (CA-6).
- **Dépend de** : LOT-3 (client HTTP et signature Solana partagés). **Risques** : R-001, R-003.
- **Avant tout code** : écrire puis geler `test_it09_jupiter_predict_data.py` et `test_it10_jupiter_predict_exec.py` (D-016), vérifiés rouges.

## Fichiers écrits
`src/brotrading/venues/jupiter_predict/{__init__,data,execution,instruments,factories}.py`, fixtures `tests/fixtures/jupiter_predict/` (spec `prediction` de `jup-ag/docs`).

## Critères testables
1. Avec `x-api-key`, les marchés configurés deviennent des BinaryOption `<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED`, cotés depuis `pricing` et `orderbook`. Sans clé : plateforme exclue avec un WARN (déjà vérifié par IT-06).
2. `markets jupiter-predict <recherche>` liste événements et marchés (`/events`, `/events/search`).
3. Les ordres :
   - Achat : `POST /orders`, puis signature, `POST /execute` et `GET /orders/status/{orderPubkey}`.
   - Vente partielle : `POST /orders` avec `isBuy:false`, `positionPubkey` et `contractsMicro`.
   - Tout fermer : `DELETE /positions/{pubkey}`.
4. Un achat de moins de 5 USD, ou un écart de prix au-delà de `risk.max_slippage_bps`, est refusé localement, sans appel HTTP.
5. `/execute` ambigu : relecture du statut avant tout nouvel ordre. Statut illisible : kill switch (I4).
6. Positions et réconciliation par `GET /positions`.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-09`, puis `--item IT-10`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- Premier achat réel de 5 USD : geste de l'humain (`_verification_humaine` CA-6).
- Création de marchés et liquidité.
