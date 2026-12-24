# BroTrading

Bot de trading en Python 3.13 sur NautilusTrader : Jupiter, Jupiter Prediction, Polymarket, Kalshi. Papier par défaut. Code, docs et échanges en français simple.

## La règle sur TradingView (U-D17)

**TradingView sert à valider BroTrading, jamais à le faire tourner.** Détail et mode d'emploi : `docs/VALIDATION_TRADINGVIEW.md`.

- **Exploitation** (`brotrading run`, papier ou réel) : prix de Coinbase, Kraken en secours, et des plateformes ; indicateurs calculés par `updown/indicators.py` et `signals/bourses.py`. Ne jamais y ajouter d'appel, de bibliothèque, de serveur MCP ou de donnée TradingView.
- **Validation** : à la main, par l'humain, avec `docs/tradingview/brotrading.pine` et `brotrading validate`. Le code du bot n'importe jamais `brotrading.validation`.
- Une formule changée ou ajoutée : l'ajouter au script Pine et à `validation.py`, puis demander à l'humain de refaire la vérification.
- Alertes TradingView (`tv_signal`, webhook) : essais en papier seulement, refusées en réel. Ne pas lever ce refus.

## Avant de changer quoi que ce soit

- Aucun ordre réel, aucune dépense, aucun secret dans le dépôt.
- Les tests d'acceptation sont gelés : leur empreinte est dans `.ahhh/chantiers/*/FEATURES.json`. En changer un demande une décision écrite dans le `REGISTRE.md` du même dossier. Ne jamais en affaiblir un.
- Vérification : `uv run ruff check src tests scripts`, les suites touchées, puis la CI (Linux et Windows).
- État du travail : `.ahhh/chantiers/sol-updown-15m/HANDOFF.md`. Stratégie : `docs/STRATEGIE_UPDOWN.md`.
