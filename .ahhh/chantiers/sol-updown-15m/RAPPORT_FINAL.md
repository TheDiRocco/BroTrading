# Rapport final : SOL Up/Down 15 min

**Pour** : toi. **Lecture** : 4 minutes. **Suite pratique** : `GESTES_PROD.md`, puis `docs/UPDOWN.md`.

## Réponse courte

Le bot joue les tours « SOL Up ou Down » de 15 minutes de Jupiter, avec Claude (Azure Foundry) comme décideur. Il tourne en papier dès aujourd'hui. **Il refuse l'argent réel tant que ses propres résultats ne prouvent pas un avantage**, parce que les données n'en montrent aucun à ce jour.

## Ce qui a été vérifié, et comment

| Vérifié | Comment |
|---|---|
| SOL 15 min existe chez Jupiter | lu en direct, 28 tours |
| Tour trouvé, achat papier, règlement à la vraie issue | joué sur la vraie API : 5 $ sur Up à 0,31, gagné, réglé à 1 $ par contrat |
| Indicateurs identiques à ceux de TradingView (mêmes formules) | comparés aux indicateurs de NautilusTrader et à une réécriture indépendante |
| Juste valeur | en direct à 0,95 quand le marché cotait 0,90 à 0,94 ; Brier 0,2228 sur 4 854 tours |
| Aucune fuite du futur dans le rejeu | minutes futures falsifiées : instantané identique à l'octet |
| Porte de preuve | faux LLM : le tricheur l'ouvre, le hasard et la copie du marché la laissent fermée |
| Argent réel | contre des doublures : prix maximal, échéance, limite du jour, redémarrage |

## Ce qui n'est pas vérifié

- **Un vrai appel à Azure** : je n'ai pas ta clé. Ta première commande, `updown check`, le fait.
- **Un vrai ordre** : jamais envoyé, par principe. Les frais réels de Jupiter et la vitesse de son robot sont inconnus.
- **Ton PC Windows** : seule la machine Windows de GitHub a fait tourner les tests.

## Ce que j'ai trouvé en route et qui aurait coûté cher

1. Coinbase sert des bougies vieilles de 4 minutes si on ne précise pas de bornes : le LLM aurait décidé sur un graphique périmé.
2. En réel, NautilusTrader ferme une position échue sans prévenir le registre des pertes : la limite du jour n'aurait rien vu.
3. Comparer l'avis du LLM à un prix qui a bougé depuis créait de fausses aubaines, dans les deux sens.
4. Un papier trop sévère (« le pire des deux prix ») n'aurait jamais ouvert la porte, même à un bon LLM.
