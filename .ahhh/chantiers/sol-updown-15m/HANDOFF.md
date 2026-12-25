# Handoff sol-updown-15m

> Réécrit le 2026-12-25. Branche `claude/loving-einstein-ag5cc1`, qui réunit `claude/macos`. Phase P7.

## La règle à ne pas perdre (U-D17)

TradingView sert à valider BroTrading, jamais à le faire tourner. Exploitation : Coinbase, Kraken en secours, plateformes, indicateurs maison. Validation : à la main, `brotrading validate`. Voir `docs/VALIDATION_TRADINGVIEW.md` et `CLAUDE.md`.

- Première vérification sur un vrai graphique : à faire par l'humain. S'il envoie une sortie avec « ÉCART », partir de là.
- Si TradingView nomme autrement les colonnes de l'export, seul `read_export` est à adapter.

## Où on en est

- La branche réunit : macOS (U-D13), le test au délai trop serré (U-D14), les flux de SOL (U-D15), l'arrêt (U-D16), la règle TradingView (U-D17, U-D18) et l'horloge des essais (U-D19).
- Vérifié sur Mac (puce Apple, macOS 27.2) avant la réunion : installation, suite complète, `doctor`, un tour `updown` réel en papier, ordres simulés sur les vraies cotations Jupiter, Ctrl+C, SIGTERM, Terminal fermé, kill switch, Trousseau.
- Non vérifié : vrai appel à Foundry, vrai ordre, PC Windows de l'humain, vrai graphique TradingView.

## Prochaine action

1. Fait le 2026-12-25 : CI de l'ensemble verte sous Linux et Windows (run 51772219262), `main` avancé à `1164616` sans forcer.
2. À l'humain : première comparaison avec un vrai graphique TradingView (`docs/VALIDATION_TRADINGVIEW.md`, §2). Le bot reste en papier.
3. Toute nouvelle fusion dans `main` redemande son accord.

## Pièges connus

- Bougies Coinbase : toujours `start` et `end`, sinon copie en cache vieille de 250 s.
- Nautilus réel : `InstrumentClose` ferme la position sans `on_order_filled` ; la stratégie solde le registre du PnL.
- Tests à horloge accélérée : l'horloge part à la première requête HTTP. Lier un changement de prix à un événement (`book_after_llm`), pas à une heure.
- Suite complète : 80 min en série, moins de 15 min par morceaux parallèles avec un `TMPDIR` par processus.
- Une commande lancée avec `&` ignore Ctrl+C : ne pas y essayer l'arrêt au clavier.
- Ne pas mettre d'identifiant de modèle dans le dépôt : `llm.deployment` est vide par défaut.

## Flux de SOL (U-D15, 2026-12-24)

- `updown/flow.py`, une lecture par tour, `flux.jsonl`.
- Étude à faire à 2 900 tours notés : hypothèse écrite d'avance dans `docs/STRATEGIE_UPDOWN.md`, §5. Ne pas regarder avant, ne pas changer l'hypothèse après.

## Arrêt (U-D16, 2026-12-24)

- `node.py` lève `STOPPING` dès la demande d'arrêt. Polymarket ne lit toujours pas ce drapeau.
- Un test qui fait courir deux délais réels l'un contre l'autre doit garder plusieurs secondes d'écart : la CI Windows a déjà cassé deux fois pour 40 à 100 ms.
- Empreintes de `FEATURES.json` : `oracle_digest` de `scripts/verify.py`, jamais `sha256sum`. À recalculer après une fusion si les deux côtés ont changé le fichier.
