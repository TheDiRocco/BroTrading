# Stratégie « SOL Up ou Down, 15 minutes »

**Pour** : toi, avant de risquer un dollar. **Statut** : définie avant le code, le 2026-12-22, à partir de données réelles.
**En une phrase** : le bot demande au LLM une probabilité à chaque tour, ne mise que si cette probabilité bat le prix **frais compris**, commence en papier, et ne passe en réel qu'une fois l'avantage **prouvé**.

## 1. Ce que tu achètes

- Un tour dure 15 minutes (:00, :15, :30, :45). « Up » paie 1 $ si la moyenne du prix SOL/USD de Chainlink sur les **60 dernières secondes** est supérieure ou égale à la même moyenne prise juste avant le début du tour (le « prix à battre »). Sinon « Down » paie 1 $.
- Le prix d'un contrat est une probabilité : 0,60 $ veut dire « le marché donne 60 % de chances ».
- Vérifié sur 12 263 tours réels : cette règle redonne la vraie issue dans 99,76 % des cas (`etude/e03_alignement.py`).

## 2. Ce que disent les données

Source : 12 743 tours SOL réels, du 1er août au 21 décembre 2026, avec les vrais carnets, Binance et Chainlink (keydata.shop, CC BY 4.0). Les règles sont réglées sur août à octobre, puis jugées sur novembre et décembre, jamais vus.

| Question | Réponse mesurée |
|---|---|
| Le prix du marché est-il juste ? | Oui, à 1 à 3 points près. À chaque instant du tour, il prévoit mieux que notre juste valeur, qu'un modèle statistique à 12 variables, et que leur mélange avec lui |
| Une règle simple gagne-t-elle ? | Non. Sur 40 règles (valeur, favori, outsider, tendance, retournement, BTC en avance), **aucune** n'est gagnante sur les deux périodes, frais et 20 s de délai compris. Perte moyenne : 1 à 4 centimes par contrat |
| Et sans frais ni délai ? | Au mieux +0,6 à +0,9 centime, non significatif |
| Un effet réel, même petit ? | Peut-être un **retour à la moyenne** après un mouvement d'une heure : −2,0 centimes par contrat en août-octobre, +1,3 en novembre-décembre, aux frais que le bot retient. Non prouvé, à suivre |
| Un LLM qui lit les indicateurs ? | Pilote à l'aveugle sur 400 tours : **à égalité avec le marché** (Brier 0,2264 contre 0,2270, écart non significatif). Quand il s'écarte du prix, l'issue va dans son sens de 4,8 points, à ± 6,2 près (95 %) : on ne peut pas conclure. Ses 22 prises de position ont perdu 5 centimes en moyenne (± 20) |
| La liquidité ? | 5 $ sont servis dans plus de 99,9 % des tours ; 25 $ dans 90 % |
| La vitesse ? | En 10 secondes, le prix bouge de ± 5 centimes (écart type). Une réponse de LLM vieillit vite |

**Conclusion honnête.** Miser aujourd'hui en réel serait un pari à espérance négative. La seule piste non réfutée est ton idée, un LLM qui ajuste le prix du marché, et elle se **mesure** avant de se financer.

## 3. La règle de décision

Une seule décision par tour, 2 minutes après le début.

1. **Prix du marché** `p_m` : milieu entre achat et vente du côté Up. C'est le point de départ, car c'est le meilleur prévisionniste connu.
2. **Juste valeur** `p_v` : formule qui tient compte de la moyenne de 60 s, de la volatilité récente et du temps restant. Donnée au LLM comme repère.
3. **LLM** : reçoit l'instantané complet (§4) et rend `p_l`, sa probabilité de Up, sa confiance et ses raisons, dans un format strict.
4. **Probabilité retenue** : la correction du LLM, `p_l − p_m`, bornée à ± 6 points, s'ajoute au plus défavorable de deux prix du marché : celui qu'il a vu et celui du moment. Elle ne joue que dans son sens. Un prix qui a bougé pendant qu'il réfléchissait n'est donc jamais une aubaine, et le bot ne paie jamais plus que l'avis du LLM.
   Au-delà de 15 points d'écart avec le marché, la réponse est jugée aberrante : abstention.
5. **Avantage net** du côté choisi : `p − prix demandé − frais − 1 point de marge`.
6. **Mise** si l'avantage net est positif, si les données sont fraîches et si aucune limite n'est atteinte. Sinon, **abstention**, la réponse normale : environ 19 tours sur 20 dans le pilote.
7. **Dernier contrôle** juste avant l'envoi : le prix demandé est relu ; s'il a mangé l'avantage pendant que le LLM réfléchissait, rien ne part. L'ordre porte un prix maximal et une échéance.
8. Le contrat est gardé jusqu'au règlement : revendre coûterait une seconde fois l'écart et les frais.

**Mise** : fixe, 5 $ (le minimum de Jupiter), 12 paris par jour au plus. Pas de mise progressive : elle n'a de sens qu'avec un avantage prouvé.

## 4. Ce que le LLM reçoit

- **Le tour** : temps écoulé et restant, écart au prix à battre en points de base et en volatilités, juste valeur.
- **Le marché** : prix d'achat et de vente des deux côtés, profondeur, frais.
- **SOL et BTC sur 1, 5, 15 et 60 minutes** : dernières clôtures, RSI, MACD, EMA 20 et 50, bandes de Bollinger, ATR, ADX, VWAP, volume relatif. Le bot les calcule lui-même, sur les bougies des bourses.
- **La volatilité** récente et le rendement des 15 et 60 dernières minutes.
- Rien d'autre : pas d'actualités, pas de texte libre venu du web, donc pas d'instruction cachée possible.

**D'où viennent les chiffres.** En exploitation, uniquement de Jupiter et des bourses. TradingView sert à valider ces calculs, à la main, jamais à les fournir : [marche à suivre](VALIDATION_TRADINGVIEW.md). À faire avant le réel : la porte de preuve (§6) juge les paris, pas l'exactitude des formules.

## 5. Ce qui est mesuré en parallèle

Trois décideurs jouent les mêmes tours, aux mêmes prix, en papier. Hypothèses écrites d'avance :

| Décideur | Hypothèse |
|---|---|
| `llm` | La règle du §3 gagne de l'argent net de frais |
| `valeur` | Même règle avec la juste valeur à la place du LLM (témoin : attendu perdant) |
| `retour` | Achat contre le mouvement de la dernière heure s'il dépasse 1 écart type (candidat) |

Le rapport donne pour chacun : paris, gain net, intervalle, calibration face au marché, coût du LLM.

### Les flux de SOL, notés mais pas utilisés

Depuis le 2026-12-24, le bot note à chaque tour les achats et ventes de SOL que Jupiter publie (5 minutes, 1, 6 et 24 heures : volumes, nombre d'acheteurs nets, part hors bots connus), dans `updown/flux.jsonl`.

- **Pourquoi** : ces échanges on-chain ne sont pas dans nos bougies, qui viennent de Coinbase ou de Kraken, et la documentation de Jupiter n'en propose pas d'historique. Sans relevé, rien à étudier.
- **Aucun effet sur les paris** : ni la règle, ni Claude ne les voient. La preuve en cours continue.
- **Relevé honnête** : la lecture part 20 secondes avant la décision. Une réponse arrivée après est jetée, sinon l'étude profiterait d'une information que le bot n'avait pas.
- **Hypothèse, écrite d'avance** : la part acheteuse des 5 dernières minutes, `achats / (achats + ventes)`, prévoit l'issue **mieux que le prix du marché seul**. Test à 2 900 tours au moins, soit un mois en continu. Attendu : rien, car ce type de signal s'épuise en quelques secondes d'après les études publiées.
- **Les autres données de Jupiter** (carnet complet, derniers paris, classement des parieurs) sont écartées : ni lues pour décider, ni enregistrées.
- **Si l'effet existe**, les flux entrent dans l'instantané de Claude ; ce changement remet alors la preuve à zéro.

## 6. La porte de preuve

- **Test** : un capital fictif part de 1 et mise une petite part à chaque pari papier. Sans avantage, il a moins de 1 chance sur 40 d'atteindre un jour 40 : on peut regarder tous les jours sans tricher.
- **Le réel est refusé tant que ce capital est sous 40** pour le décideur `llm`, avec au moins 200 paris. Au deuxième réglage essayé, il faut 120, au troisième 240 : le risque total d'un faux feu vert reste sous 5 %, quel que soit le nombre d'essais.
- **Pas de triche possible** : un achat dont l'issue manque compte comme perdu ; le papier achète au prix demandé 20 secondes après la décision, s'il reste sous le maximum ; changer un réglage, le modèle ou la consigne remet le compteur à zéro.
- Tu peux passer outre, par un réglage explicite (`require_proof: false`). C'est ton argent ; le bot le rappelle à chaque lancement.
- **Combien de temps ?** Longtemps. Au rythme du pilote, environ 6 paris par jour :

| Avantage net mesuré au papier | Paris nécessaires (médiane) | Durée |
|---|---|---|
| 5 points | 970 | 5 mois |
| 3 points | 1 900 | 10 mois |
| 1 à 2 points | plus de 4 000 | plus de 2 ans |

- **Savoir plus vite** : `brotrading updown replay` fait décider le LLM sur les 4 882 tours passés livrés avec le bot, de novembre et décembre 2026. Compte 2 à 4 centimes par tour : 40 $ pour 1 000 tours, environ 180 $ pour tous. Un gain comme celui du pilote demande 2 600 à 5 000 tours pour ressortir du hasard : le rejeu élimine vite un mauvais LLM, il prouve lentement un bon. C'est une indication, pas un sésame : seul le papier en direct ouvre la porte.

## 7. Quand abandonner

- Après 8 000 tours, si le LLM ne prévoit pas mieux que le prix du marché, l'idée est réfutée : on arrête.
- En réel : arrêt du jour à la limite de perte (`max_daily_loss_usd`), arrêt définitif et retour au papier si le gain cumulé tombe à −15 mises.

## 8. Ce que cette stratégie ne sait pas

- Les frais de Jupiter sur ces marchés : ses pages se contredisent. Le bot lit les frais annoncés avant de signer, et refuse au-delà de sa grille.
- Les tours sont corrélés entre eux, et le régime change : frais modifiés le 20 novembre 2026, règlement sur moyenne depuis le 7 août.
- Le pilote a fait juger 80 tours d'affilée par conversation ; le bot fait un appel par tour. Les résultats peuvent différer.
- Le délai du robot de Jupiter qui remplit les ordres : non publié. Le papier compte 20 secondes, une hypothèse à comparer aux premiers ordres réels. Il ne simule pas un ordre resté ouvert puis rempli au mauvais moment.
