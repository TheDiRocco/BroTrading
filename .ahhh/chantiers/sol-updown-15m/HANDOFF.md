# Handoff sol-updown-15m

> Réécrit le 2026-12-23T05:28Z. Branche `claude/loving-einstein-ag5cc1`. Phase P7.

## La règle à ne pas perdre (U-D17)

TradingView sert à valider BroTrading, jamais à le faire tourner. Exploitation : Coinbase, Kraken en secours, plateformes, indicateurs maison. Validation : à la main, `brotrading validate`. Voir `docs/VALIDATION_TRADINGVIEW.md` et `CLAUDE.md`.

- Première vérification sur un vrai graphique : à faire par l'humain. S'il envoie une sortie avec « ÉCART », partir de là.
- Si TradingView nomme autrement les colonnes de l'export, seul `read_export` est à adapter.

## Où on en est

- Livré : code, tests gelés, `docs/UPDOWN.md`, `docs/STRATEGIE_UPDOWN.md`, `GESTES_PROD.md`, `RAPPORT_FINAL.md`.
- Vérification locale complète VERTE à 21:10Z ; vérifié en papier sur la vraie API de Jupiter.
- Trois relectures neuves : 29 objections, réponses au registre.
- Non vérifié : vrai appel à Foundry, vrai ordre, PC Windows de l'humain.

## Prochaine action

1. La stratégie est dans `main` (`0be11de`). Les corrections du 2026-12-23 (U-D11 : `self.ta` sans `tradingview-ta` ; U-D12 : plus aucun envoi après l'arrêt) sont sur la branche : lire leur CI. Si rouge : corriger les marges de temps, jamais affaiblir un test.
2. Fusion dans `main` : seulement si l'humain le demande.

## Pièges connus

- Bougies Coinbase : toujours `start` et `end`, sinon copie en cache vieille de 250 s.
- Nautilus réel : `InstrumentClose` ferme la position sans `on_order_filled` ; la stratégie solde le registre du PnL.
- Tests à horloge accélérée (90x) : l'horloge part à la première requête HTTP.
- Ne pas mettre d'identifiant de modèle dans le dépôt : `llm.deployment` est vide par défaut.

## Flux de SOL (U-D15, 2026-12-24)

- Sur `claude/loving-einstein-ag5cc1`, partie de `main` (`32e31d2`) : `updown/flow.py`, une lecture par tour, `flux.jsonl`. Pas encore dans `main`.
- À fusionner après `claude/macos`, qui corrige le test trop serré de `test_ud07` ; mêmes endroits touchés dans `FEATURES.json` et le journal, à garder des deux côtés.
- Étude à faire à 2 900 tours notés : hypothèse écrite d'avance dans `docs/STRATEGIE_UPDOWN.md`, §5. Ne pas regarder avant, ne pas changer l'hypothèse après.

## Arrêt (U-D16, 2026-12-24)

- `node.py` lève `STOPPING` dès la demande d'arrêt. Polymarket ne lit toujours pas ce drapeau.
- Un test qui fait courir deux délais réels l'un contre l'autre doit garder plusieurs secondes d'écart : la CI Windows a déjà cassé deux fois pour 40 à 100 ms.
- Empreintes de `FEATURES.json` : `oracle_digest` de `scripts/verify.py`, jamais `sha256sum`. Après une fusion, recalculer celle de `updown_double.py`, que `claude/macos` change aussi.
