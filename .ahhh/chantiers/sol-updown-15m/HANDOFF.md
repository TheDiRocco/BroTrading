# Handoff sol-updown-15m

> Réécrit le 2026-12-22T20:15Z. Branche `claude/loving-einstein-ag5cc1`. Phase P7.

## Où on en est

- Stratégie définie avant le code : `docs/STRATEGIE_UPDOWN.md`. Mode d'emploi : `docs/UPDOWN.md`.
- UD-01 à UD-10 codés, oracles `tests/acceptance/test_ud01..10` verts. Relecture finale par deux agents neufs en cours.
- Vérifié sur la vraie API Jupiter, sans clé, en papier : tour trouvé, achat simulé, règlement à la vraie issue.
- Non vérifié : vrai appel à Foundry (pas de clé ici), vrai ordre, Windows réel (CI Windows seulement).

## Prochaine action

1. Traiter les défauts des deux relecteurs ; les consigner au registre (U-O13 et suivants).
2. Geler les oracles (sha256) dans `FEATURES.json`, passer les items à `passing` avec preuve.
3. CI verte Linux et Windows, puis message final.

## Pièges connus

- Bougies Coinbase : toujours `start` et `end`, sinon copie en cache vieille de 250 s.
- Nautilus réel : `InstrumentClose` ferme la position sans `on_order_filled` ; la stratégie solde le registre du PnL.
- Tests à horloge accélérée (90x) : l'horloge part à la première requête HTTP.
- Ne pas mettre d'identifiant de modèle dans le dépôt : `llm.deployment` est vide par défaut.
