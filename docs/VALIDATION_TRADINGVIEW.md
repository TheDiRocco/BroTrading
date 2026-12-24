# TradingView : pour valider, pas pour exploiter

**Pour** : toi, et toute session qui travaille sur ce dépôt. **Statut** : règle décidée le 2026-12-24 (U-D17).

## 1. La règle

**TradingView sert à valider BroTrading, jamais à le faire tourner.**

| | Validation | Exploitation |
|---|---|---|
| **Quand** | avant le réel, puis après chaque changement de formule | bot lancé, en papier comme en réel |
| **Source des prix** | ton graphique TradingView, comme référence | Coinbase, Kraken en secours, et les plateformes où l'on trade |
| **Indicateurs** | ceux de TradingView | calculés par le bot, aux mêmes formules |
| **Qui agit** | toi, à la main | le bot, seul |

Ce que le code en fait :

- Le mode réel **refuse de démarrer** si les alertes TradingView sont activées, ou avec la stratégie `tv_signal`.
- Aucun module qui trade n'appelle TradingView, ni n'utilise l'outil de validation. Un test le garde (`test_ud17_tradingview.py`).
- Aucune valeur de TradingView n'entre dans le bot : ni prix, ni réglage, ni preuve.

**Pourquoi.** Leurs conditions excluent le trading automatisé, alertes et serveur MCP compris. Et un bot qui dépend d'un seul site s'arrête avec lui. À l'inverse, une erreur dans nos formules serait la nôtre : il faut une référence extérieure pour la voir.

## 2. Vérifier à l'écran, sans abonnement

1. Sur TradingView, ouvre `COINBASE:SOLUSD` en 15 minutes.
2. Ouvre l'éditeur Pine, colle le contenu de [`brotrading.pine`](tradingview/brotrading.pine), puis ajoute-le au graphique.
3. Dans la console de BroTrading :

```bash
uv run brotrading validate --interval 15m
```

4. La commande nomme une bougie et donne nos valeurs. Survole cette bougie et ouvre la « Fenêtre de données » : les lignes portent les mêmes noms, « BRO RSI », « BRO EMA20 »…

Une différence sur la dernière décimale est normale.

## 3. Vérifier par un export, plus complet

L'export du graphique en CSV est réservé à certains abonnements payants (Plus et au-dessus d'après leur grille, à vérifier sur ton compte).

1. Même graphique, même script. Fais défiler vers la gauche pour charger **au moins 1 500 bougies**.
2. Télécharge les données du graphique, au format CSV, sans renommer le fichier.
3. Lance :

```bash
uv run brotrading validate "COINBASE_SOLUSD, 15.csv"
```

Fais-le en 1, 5, 15 et 60 minutes, pour `COINBASE:SOLUSD` et `COINBASE:BTCUSD` : ce sont les bougies que lit `updown`. Plusieurs fichiers tiennent dans une seule commande.

| Contrôle | Ce qui est comparé | Écart toléré |
|---|---|---|
| **Nos formules** | chaque indicateur, recalculé sur les bougies de l'export | 0,01 point de base du prix, ou 0,01 sur 100 |
| **Ce que reçoit Claude** | les mêmes, sur 150 bougies comme en direct | l'arrondi ; 10 points de base pour l'EMA 50 |
| **Nos prix** | les clôtures relues à la bourse | 1 point de base, sur 99 % des bougies |
| **Les tours joués** (export en 1 minute) | l'écart noté par le bot et l'issue de chaque tour papier | 2 points de base ; 95 % des tours |

- **« Tout colle »** : rien à faire.
- **« ÉCART »** : ne passe pas en réel avant de l'avoir expliqué. Envoie la sortie à Claude.
- **« non jugés »** : l'export est trop court pour cet indicateur.

Un tour qui finit à moins de 5 points de base du prix à battre n'est pas jugé : il est réglé sur Chainlink, pas sur Coinbase.

## 4. Ce que TradingView peut aussi valider

- **Une idée de stratégie** : l'essayer sur leurs graphiques et leur testeur, puis la réécrire en Python avec `self.ta`. Le papier de BroTrading juge ensuite.
- **La chaîne d'alertes**, en papier : `tv_signal` et le webhook ([README](../README.md#tradingview)). Même simulé, un ordre déclenché par une alerte peut rester contraire à leurs conditions : à tes risques.
- **Une question à Claude devant ton graphique** : leur serveur MCP officiel se branche à Claude Desktop, avec un abonnement et un quota par jour. Pour toi seul, jamais pour le bot ni une tâche planifiée.

## 5. État au 2026-12-24

- Le script tourne sur un interpréteur Pine indépendant (PineTS 0.13.2), avec de vraies bougies de Coinbase : SOL en 1, 5, 15 et 60 minutes, BTC en 15. **Nos 31 valeurs sont identiques**, à l'arrondi près.
- Sur 11 tours joués en papier, l'écart noté par le bot tombe toujours dans la bonne bougie, et les 8 issues nettes correspondent.
- L'EMA 50 vue par Claude s'écarte de 5 points de base au plus, en 60 minutes : 150 bougies ne suffisent pas à oublier son départ. L'allonger changerait l'instantané, donc remettrait la preuve à zéro.
- **Pas encore fait : un vrai graphique TradingView.** Leur site n'est pas accessible depuis l'environnement de développement. C'est à toi de lancer la première vérification.

L'usage d'un export par un programme, même lancé à la main, n'est pas décrit dans leurs conditions : relis-les avant d'en faire une habitude. La vérification à l'écran ne pose pas cette question.

Sources, consultées le 2026-12-24 : [export des données](https://www.tradingview.com/support/solutions/43000537255-how-to-export-chart-data/), [tarifs](https://www.tradingview.com/pricing/), [conditions, sections 3 et 27](https://www.tradingview.com/policies/), [serveur MCP](https://www.tradingview.com/mcp/docs/).
