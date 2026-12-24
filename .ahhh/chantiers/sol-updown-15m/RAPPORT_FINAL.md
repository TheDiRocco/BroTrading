# Rapport final : SOL Up/Down 15 min

**Pour** : toi. **Lecture** : 4 minutes. **Suite pratique** : `GESTES_PROD.md`, puis `docs/UPDOWN.md`.

## Réponse courte

Le bot joue les tours « SOL Up ou Down » de 15 minutes de Jupiter, avec Claude (Azure Foundry) comme décideur. Il tourne en papier dès aujourd'hui. **Il refuse l'argent réel tant que ses propres résultats ne prouvent pas un avantage**, parce que les données n'en montrent aucun à ce jour.

## Ce qui a été vérifié, et comment

| Vérifié | Comment |
|---|---|
| SOL 15 min existe chez Jupiter | lu en direct, 28 tours |
| Tour trouvé, achat papier, règlement à la vraie issue | joué sur la vraie API : 5 $ sur Up à 0,31, gagné, réglé à 1 $ par contrat |
| Indicateurs identiques à ceux de TradingView (mêmes formules) | comparés aux indicateurs de NautilusTrader, à une réécriture indépendante, et au script Pine passé hors ligne (24/12) ; vrai graphique à faire par toi |
| Juste valeur | en direct à 0,95 quand le marché cotait 0,90 à 0,94 ; Brier 0,2228 sur 4 854 tours |
| Aucune fuite du futur dans le rejeu | minutes futures falsifiées : instantané identique à l'octet |
| Porte de preuve | faux LLM : le tricheur l'ouvre, le hasard et la copie du marché la laissent fermée |
| Argent réel | contre des doublures seulement : prix maximal, frais, échéance, limite du jour, arrêt, redémarrage |
| Relecture | trois relecteurs neufs : 29 objections, 28 suivies en tout ou partie |

## Ce qui n'est pas vérifié

- **Un vrai appel à Azure** : je n'ai pas ta clé. Ta première commande, `updown check`, le fait.
- **Un vrai ordre** : jamais envoyé, par principe. Les frais réels de Jupiter et la vitesse de son robot sont inconnus.
- **Ton PC Windows** : seule la machine Windows de GitHub a fait tourner les tests.

## Ce qui a été trouvé en route et qui aurait coûté cher

1. Coinbase sert des bougies vieilles de 4 minutes si on ne précise pas de bornes : le LLM aurait décidé sur un graphique périmé.
2. En réel, NautilusTrader ferme une position échue sans prévenir le registre des pertes : la limite du jour n'aurait rien vu.
3. Comparer l'avis du LLM à un prix qui a bougé depuis créait de fausses aubaines, dans les deux sens.
4. Un papier trop sévère (« le pire des deux prix ») n'aurait jamais ouvert la porte, même à un bon LLM.
5. Un seul marché illisible bloquait le règlement de tous les suivants ; et un ordre pouvait partir pendant l'arrêt du bot. Les deux ont été trouvés par la dernière relecture, puis corrigés et testés.

## Décisions prises pour toi

| Décision | Pourquoi | Revenir en arrière |
|---|---|---|
| Le réel est refusé sans preuve | aucun avantage mesuré ; les preneurs perdent 3,6 % en moyenne sur ce marché | `require_proof: false` |
| Prix lus chez Coinbase, pas chez TradingView | TradingView sert à valider, jamais à exploiter (U-D17), et ses conditions excluent le trading automatisé | écrire une autre source dans `updown/prices.py` |
| Pas de MCP dans la boucle | trop lent, et rien ne serait rejouable | hors sujet tant que le rejeu sert de mesure |
| Le LLM corrige le prix du marché de 6 points au plus | le marché bat tous nos modèles | `max_shift` |
| Frais comptés au plus cher (0,07) | les pages de Jupiter se contredisent | `fee_rate`, après `updown check --order` |

## Détails

Décisions, objections et constats : `REGISTRE.md`. Études : `etude/`. Recherches sourcées : `recherche/`.
