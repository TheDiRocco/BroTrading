# LOT-3 · Jupiter Swap (données et exécution signée)

- **But** : le bot cote et échange des jetons sur Jupiter avec la clé Phantom ; aucune exécution ambiguë ne donne de double ordre.
- **Items** : IT-07 et IT-08 (CA-3).
- **Dépend de** : LOT-2.
- **Risques** : R-001, R-002, R-003 (doublures ≠ API réelle) ; c'est le lot le plus risqué (tier L).
- **Avant tout code** :
  1. Refaire le pré-mortem (PLANNING §13 bis).
  2. Écrire puis geler `test_it07_jupiter_data.py` et `test_it08_jupiter_exec.py` (D-016), vérifiés rouges.

## Fichiers écrits
`src/brotrading/venues/jupiter/{__init__,http,data,execution,instruments,factories}.py`, `src/brotrading/markets.py` (commande `markets`), fixtures `tests/fixtures/jupiter/`.

## Critères testables (doublures `httpx.MockTransport` tirées de `jup-ag/docs` swap v2 et tokens v2)
1. Les paires déclarées par mint et décimales deviennent des instruments `<BASE>/<QUOTE>.JUPITER`, cotés par `GET /swap/v2/order` sans taker.
2. Sur un 429, le client attend (`Retry-After` ou recul exponentiel borné) et ne fait jamais de rafale ; il reprend après une erreur réseau.
3. `markets jupiter <recherche>` (Tokens V2 `/search`) affiche le symbole, le mint et les décimales.
4. Exécution live, dans l'ordre :
   1. MARKET (achat en quote, vente en base) ;
   2. `/order` avec taker = wallet ;
   3. signature partielle (`VersionedTransaction.populate`) d'une fixture à 2 signataires ;
   4. `/execute` ;
   5. fill aux montants réels, ou rejet.
5. `/execute` ambigu (timeout, 5xx, statut inconnu) : une seule resoumission des mêmes octets. S'il reste ambigu : statut inconnu, kill switch, CRITICAL. Jamais de second `/order` (Q1, I4).
6. État de compte par RPC Solana public en lecture (soldes) ; rapports de réconciliation.
7. La clé API Jupiter (`x-api-key`) et la clé privée n'apparaissent dans aucun journal.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-07`, puis `--item IT-08`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- Tout appel réel à `api.jup.ag` : le proxy de cette machine le refuse, et ce serait de toute façon une écriture. La preuve réelle passe par `doctor --deep` puis un petit swap, gestes de l'humain (GESTES_PROD).
- Les ordres LIMIT et DCA de Jupiter (Trigger, Recurring).
