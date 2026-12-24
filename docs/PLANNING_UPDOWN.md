# Planning : SOL Up/Down 15 min

**Pour** : relecture technique. **Stratégie** : `docs/STRATEGIE_UPDOWN.md`. **Décisions** : `.ahhh/chantiers/sol-updown-15m/REGISTRE.md`.

## 1. Parcours d'un tour

```
 0 s     le tour commence ; le connecteur a déjà créé ses deux instruments (Up, Down)
 110 s   bougies SOL et BTC lues (Coinbase, Kraken en secours), indicateurs calculés
 120 s   instantané figé → un appel au LLM (25 s au plus)
 ~135 s  réponse → délai d'exécution simulé (papier) → prix RELU → avantage net recalculé
         positif : achat de 5 USD avec prix maximal ; sinon : abstention
 240 s   fin de fenêtre : plus aucun ordre
 900 s   fin du tour ; Jupiter publie l'issue (~20 s après) → règlement à 1 ou 0 → grand livre
```

## 2. Pièces

| Pièce | Fichier | Rôle |
|---|---|---|
| Tours | `updown/rounds.py`, `venues/jupiter_predict/data.py` | trouve les tours (`/events/crypto/timed`), crée les instruments, une lecture de carnet pour les deux côtés, publie l'issue |
| Données | `updown/prices.py` | bougies et prix Coinbase, secours Kraken, contrôle de fraîcheur |
| Indicateurs | `updown/indicators.py` | RSI, MACD, EMA, Bollinger, ATR, ADX, VWAP, volatilité (formules de TradingView, calculées par le bot ; TradingView ne sert qu'à [les valider](VALIDATION_TRADINGVIEW.md)) |
| Juste valeur | `updown/fair.py` | probabilité avec moyenne de 60 s |
| Instantané | `updown/snapshot.py` | ce que voit le LLM : nombres seulement, relatif au prix à battre |
| LLM | `llm.py` | port `Llm`, adaptateur Claude dans Microsoft Foundry, budget du jour |
| Règle | `updown/decision.py` | fonctions pures : borne, frais, avantage net, côté |
| Consultation | `updown/consult.py` | la question au LLM, la même en direct, à l'essai et au rejeu |
| Grand livre | `updown/ledger.py` | un fichier JSONL par mode : décision, exécution, issue |
| Preuve | `updown/proof.py` | capital fictif, intervalle, calibration, porte du réel |
| Stratégie | `strategies/builtin/updown.py` | machine à états d'un tour, jamais d'attente sur le fil du nœud |
| Rejeu | `updown/replay.py` | même instantané, même règle, sur des tours passés |
| Commandes | `updown/commands.py`, `cli.py` | `brotrading updown init`, `check`, `report`, `replay` |

## 3. Contrats qui ne bougent pas

1. **Une décision par tour**, écrite au grand livre **avant** l'ordre. Après un redémarrage, un tour déjà décidé n'est pas rejoué.
2. **Échec = abstention** : LLM lent, refus, réponse hors format, budget atteint, données vieilles, carnet vide, tour introuvable.
3. **Pas de tour SOL 15 min = pas de trading.** Jamais de repli sur un autre actif ou une autre durée.
4. **Prix maximal** porté par l'ordre : au-delà, l'ordre est refusé avant signature.
5. **Le réel est refusé** au lancement si la preuve manque et si `require_proof` est vrai.
6. **Aucun secret** dans la config, le journal, le grand livre ou l'instantané. Aucun texte venu du web dans l'instantané.
7. **Les issues ne fuient pas** : l'instantané ne contient que des données antérieures à la décision.

## 4. Lots

| Lot | Items | Risque visé en premier |
|---|---|---|
| 1 | UD-01 séries roulantes, UD-02 données et indicateurs, UD-03 instantané | l'API réelle |
| 2 | UD-04 LLM Foundry, UD-05 règle de décision, UD-06 grand livre et preuve | la mesure honnête |
| 3 | UD-07 stratégie en papier de bout en bout, UD-08 réel : porte, prix maximal, plafonds | l'argent |
| 4 | UD-09 commandes et rejeu, UD-10 `doctor`, documentation, config, Windows | l'usage |

Chaque lot : oracles écrits et vus rouges, puis code, puis relecture isolée, puis commit et push.

## 5. Hors périmètre

Autres actifs et durées, Jupiter Forecast (BTC), tenue de marché, mise progressive, revente avant la fin, réclamation des gains (Jupiter la fait seul sous 24 h), modèles hors Claude (le port existe).
