# LOT-6 · Polymarket (adaptateur Nautilus et accueil par le SDK officiel)

- **But** : le bot trade Polymarket par l'adaptateur Nautilus ; l'humain l'installe en une commande.
- **Items** : IT-11 et IT-19 (CA-4, lecture D-013, preuve live D-014).
- **Dépend de** : LOT-2. **Risques** : R-001, R-002, R-004 (accès juridique selon le pays).
- **Avant tout code** : écrire puis geler `test_it11_polymarket.py` et `test_it19_polymarket_setup.py` (D-016), vérifiés rouges.

## Fichiers écrits
`src/brotrading/venues/polymarket/{__init__,configs,setup,instruments}.py`, fixtures `tests/fixtures/polymarket/`.

## Critères testables
1. La config produit les configs Nautilus de données et d'exécution :
   - `signature_type` et `funder` ;
   - la clé EVM du wallet ;
   - les identifiants L2 lus depuis le coffre.
   Aucun de ces secrets n'est journalisé.
2. En papier, sur un instrument de fixture avec des soldes en pUSD, le cycle se fait sur la Sandbox : ordre limite, annulation, puis positions.
3. `markets polymarket <recherche>` affiche des `instrument_id` copiables.
4. `brotrading polymarket setup` passe par `polymarket-client==0.20.0`, simulé par une doublure dans les tests :
   - il dérive ou crée les identifiants L2 ;
   - il affiche le funder et l'état des approbations ;
   - il range les identifiants dans le coffre ;
   - il demande une confirmation avant toute écriture distante (déploiement du Deposit Wallet, approbations).

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-11`, puis `--item IT-19`
- `uv run python scripts/verify.py --full`

## Hors périmètre
- Le lancement réel de `polymarket setup` et le premier ordre minuscule : gestes de l'humain (D-014).
- Le relais sans gaz (`relayer`) au-delà de ce que fait le SDK.
