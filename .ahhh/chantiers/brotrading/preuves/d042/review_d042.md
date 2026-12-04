# Relecture isolée de D-042 (diff des tests seul) — 2026-12-04

Relecteur : sous-agent neuf, lecture seule ; il a reçu le seul diff de `tests/acceptance/test_d027_renfort.py` (`test_m8`), le code testé (`src/brotrading/risk.py`, `src/brotrading/venues/inflight.py`) et le fait de la CI (Windows rouge, Linux vert). Rapport rendu vers 16:11Z ; résumé fidèle ci-dessous.

## Verdict : non affaibli, correct

Le diff ne change rien sous Linux. Sous Windows, il remplace une attente que le code ne pouvait pas satisfaire par l'attente juste. Rien de bloquant ; un renforcement facultatif proposé.

## Points

1. **POSIX** : `dir_sync` vaut `True`, l'assertion revient exactement à l'ancienne. Un code qui ne synchronise plus le dossier reste détecté (mutant rouge). Les parenthèses de `(True in synced)` sont nécessaires (sans elles, comparaison enchaînée) et présentes.
2. **Windows** : le test vérifie qu'un fichier est synchronisé et qu'aucun dossier ne l'est ; c'est la bonne attente (`risk.py:35-40` ; `os.open` d'un dossier lève `PermissionError` sous Windows). L'ancien test était rouge sous Windows quel que soit le code.
   **Renforcement proposé** (permis par la règle, valable sur les deux systèmes) : espionner aussi `os.replace` et vérifier l'ordre exact `fichier, remplacement[, dossier]`. Il attrape deux mutants qui passaient avant comme après le diff : « dossier synchronisé avant le remplacement » et « fichier synchronisé après le remplacement ». Sous Windows, la synchronisation du fichier avant le remplacement est la seule garantie qui reste. Limite : l'égalité exacte casserait si le code ajoutait une synchronisation.
   Condition : `hasattr(os, "O_DIRECTORY")` reprend celle du code ; `os.name != "nt"` suivrait la convention du dépôt. Même résultat sur la CI ; mineur.
3. **Mauvaise raison** : non. `False in synced` rejette une liste vide ; espion non appelé → liste vide → rouge ; `synced.clear()` isole le second cas. Deux trous antérieurs au diff : ordre non vérifié, n'importe quel fichier synchronisé suffit.
4. **Autres** : ligne de 104 caractères (limite 110) ; commentaire imprécis (« Windows ne synchronise pas un dossier » → c'est `write_durably`, faute d'`os.O_DIRECTORY`) ; le commentaire annonce un ordre que le test ne vérifie pas (réglé par le renforcement). Étape de CI `if: failure()` hors du diff jugé, sans risque pour les tests.

## Doutes du relecteur

- Pas de vrai Windows : simulation par suppression d'`os.O_DIRECTORY` ; `os.fstat` d'un fichier ordinaire sous Windows devrait donner S_IFREG, à confirmer par la CI windows-latest.
- Journal de la CI non lu par lui (pas de réseau).
- Hors test : sous Windows, rien ne garantit que le remplacement survit à une coupure (pas de synchronisation de dossier, `os.replace` sans écriture directe) ; on s'en remet à la journalisation de NTFS. Le test reflète ce choix du code.

## Suites (auteur)

- Renforcement retenu tel que proposé (ordre exact `fichier, remplacement[, dossier]`), condition `hasattr(os, "O_DIRECTORY")` gardée (elle permet la simulation de Windows sous Linux) ; commentaire reformulé.
- Mutants rejoués sur le test renforcé (`mutants_m8.py`, script du relecteur ; sortie `mutants_d042.txt`) : code réel vert sous POSIX et Windows simulé ; les 9 mutants rouges, dont les deux qui passaient.
- Risque résiduel inscrit : durabilité du remplacement sous Windows confiée à NTFS.
