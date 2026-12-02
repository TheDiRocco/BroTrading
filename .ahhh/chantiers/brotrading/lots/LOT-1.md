# LOT-1 · Config, secrets, wallet, CLI de base, modes, verrou

- **But** : l'humain configure le bot, importe sa clé Phantom et ne peut pas passer en live par accident.
- **Items** : IT-01 (CA-1, CA-2), IT-02 (CA-8), IT-03 (CA-10).
- **Dépend de** : LOT-0. **Risques** : R-001 (ordre non voulu), R-002 (fuite de clé).
- **Oracles gelés** : `test_it01_config.py`, `test_it02_wallet.py`, `test_it03_modes.py`.
- **Contrat visible** : D-010 (config) et D-017 (variables, fichiers, messages).

## Fichiers écrits
`src/brotrading/{cli,config,secrets,wallet,modes,lock,paths}.py`, et le `KillSwitch` de `risk.py` (le reste de `risk.py` vient au lot 2).

## Critères testables
1. `init` écrit un exemple en `mode: paper` (FAKE activé, Jupiter désactivé) et refuse d'écraser sans `--force`.
2. `config check` rend 0 et « configuration valide » sur l'exemple.
   - Sur une erreur (mode inconnu, clé inconnue, montant négatif, environnement Kalshi inconnu, paramètre de stratégie inconnu), il rend un code non nul et un message en français qui nomme le champ et contient « invalide ».
   - Toute valeur qui ressemble à un secret est refusée (« secret »).
3. `run` sans config rend un code non nul et propose `brotrading init`.
4. `wallet import --solana|--evm` lit la clé sur l'entrée standard (base58, tableau JSON, hex avec ou sans `0x`) et n'affiche que l'adresse.
   - `wallet show` montre les adresses, ou « non configuré ».
   - `wallet forget` efface.
   - La variable d'environnement passe avant le coffre.
5. Aucun secret dans un `repr`, un `str`, un journal ou une exception. Un secret de plus de 1 200 caractères est refusé (`SecretTooLong`), avec un message qui oriente vers un fichier PEM.
6. `resolve_mode` ne retient le live qu'avec `mode: live`, `--live` et une confirmation (`BROTRADING_I_UNDERSTAND_LIVE=yes`, ou saisie après une bannière « ARGENT RÉEL » qui liste les plateformes). Sinon : papier, avec un avertissement.
7. `kill [--reason] [--flatten]` affiche « kill switch posé » et écrit `<données>/KILL` ; `unkill` le retire.
8. `InstanceLock` refuse un second détenteur, dans le même processus comme dans un autre (message « déjà … »). Un second `run` est refusé.

## Commandes de preuve
- `uv run python scripts/verify.py --item IT-01`, puis `--item IT-02`, puis `--item IT-03`
- `uv run python scripts/verify.py --full`

## Règles d'implémentation propres au lot
- Les messages de la CLI s'écrivent sur `sys.stdout` et `sys.stderr` au moment de l'appel, sans gestionnaire de journal mis en cache (les tests capturent les flux à chaque appel).
- Le coffre `keyring` est réel par défaut ; `BROTRADING_KEYRING=memory` le remplace par un coffre en mémoire.
- Le verrou utilise `msvcrt.locking` sous Windows et `fcntl.flock` ailleurs, sur `<données>/brotrading.lock`.

## Hors périmètre
- La liquidation effective sur `kill --flatten` (lot 2, nœud).
- Les identifiants Polymarket (lot 6) et le PEM Kalshi (lot 5).
