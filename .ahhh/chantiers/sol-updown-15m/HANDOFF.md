# Handoff sol-updown-15m

> Réécrit le 2026-12-24T12:05Z. Branche `claude/macos`, partie de `main` (`32e31d2`). Phase P7.

## Où on en est

- `main` contient toute la stratégie, dont U-D11 (`self.ta` sans `tradingview-ta`) et U-D12 (plus aucun envoi après l'arrêt). Sa CI est rouge sous Windows : un test au délai trop serré, corrigé par U-D14.
- `claude/macos` ajoute U-D13 (macOS : verrou de wallet hors du dossier temporaire, messages, doc) et U-D14.
- Vérifié sur Mac (puce Apple, macOS 27.2) : installation, suite complète, `doctor`, un tour `updown` réel en papier (décidé puis réglé), ordres simulés sur les vraies cotations Jupiter, Ctrl+C, SIGTERM, Terminal fermé, kill switch, Trousseau.
- Non vérifié : vrai appel à Foundry, vrai ordre, PC Windows de l'humain, CI de `claude/macos`.

## Prochaine action

1. Pousser `claude/macos` si l'humain le demande, puis lire sa CI : le job Windows doit confirmer U-D14. Si rouge : corriger les marges de temps, jamais affaiblir un test.
2. Fusion dans `main` : seulement si l'humain le demande.

## Pièges connus

- Bougies Coinbase : toujours `start` et `end`, sinon copie en cache vieille de 250 s.
- Nautilus réel : `InstrumentClose` ferme la position sans `on_order_filled` ; la stratégie solde le registre du PnL.
- Tests à horloge accélérée : l'horloge part à la première requête HTTP. Lier un changement de prix à un événement (`book_after_llm`), pas à une heure.
- Suite complète : 80 min en série, moins de 15 min par morceaux parallèles avec un `TMPDIR` par processus.
- Une commande lancée avec `&` ignore Ctrl+C : ne pas y essayer l'arrêt au clavier.
- Ne pas mettre d'identifiant de modèle dans le dépôt : `llm.deployment` est vide par défaut.
