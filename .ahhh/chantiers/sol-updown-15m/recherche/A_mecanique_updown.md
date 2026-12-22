# A. Mécanique des marchés « SOL Up or Down, 15 minutes »

> **Date de la recherche** : 2026-12-22. **Portée** : règles, frais, liquidité, gagnants et perdants, prix de référence, accès par pays, données de test.
> **Ce que ce document ne fait pas** : il ne choisit pas la stratégie. Il donne les faits qui la contraignent.

## Comment lire les preuves

| Niveau | Sens |
|---|---|
| N0 | mesuré par moi sur des données brutes, le 2026-12-22 |
| N1 | documentation officielle |
| N3 | mainteneur, journal des versions, code |
| N4 | publication ou ingénieur identifié |
| N5 | article technique |
| N6 | anonyme, piste seulement |

**Limite importante.** Le réseau de cette machine refuse `polymarket.com`, `docs.polymarket.com`, `help.polymarket.com`, `jup.ag`, `developers.jup.ag`, `docs.jup.ag`, `arxiv.org`, `data.chain.link` et `data.binance.vision`. Je n'ai donc **ouvert aucune de ces pages**. Je les ai lues de deux façons, notées à chaque fait :

- **[miroir]** : copie GitHub du journal officiel des versions de Polymarket, texte complet, commit du 2026-12-18 (`Thomas-2022-go/polymarket-changelog-mirror`, qui recopie chaque jour `docs.polymarket.com/changelog.md`) ;
- **[extrait]** : texte rendu par le moteur de recherche, donc partiel. Confiance plafonnée à « moyenne » quand rien ne le recoupe.

**Mesures N0.** Deux jeux publics, téléchargés le 2026-12-22 :

- **Jeu R** : `RabbitGo777/polymarket-updown-10s`, révision `ad28cc9`, SOL 15 min, du 2026-11-21 au 2026-12-21 (31 jours, 2 978 tours dont 2 976 avec issue connue, barres de 10 s, carnets à 10 niveaux, Chainlink et Binance) ;
- **Jeu E** : `estradax/polymarket-15m-updown`, révision `410079e`, transactions inscrites sur Polygon, 1 059 tours SOL du 2026-12-07 au 2026-12-20 (il manque le 15 et la moitié du 16).

---

## Q1. Règles exactes du marché

| # | Fait | Source, date | Niveau | Confiance |
|---|---|---|---|---|
| 1.1 | **Up gagne si le prix de fin est supérieur ou égal au prix de départ.** Sinon Down. L'égalité donne donc Up. | Page du tour du 2026-12-21 10:00 ET, `polymarket.com/event/sol-updown-15m-1797865200` [extrait] | N1 | haute |
| 1.2 | **Le règlement ne se fait plus sur un prix instantané** mais sur une moyenne de 60 secondes (TWAP) calculée par Chainlink. En vigueur depuis le **2026-08-07 00:00 UTC**. | Journal Polymarket, 2026-08-07 [miroir] ; [annonce X](https://x.com/PolymarketDevs/status/2082813706996772881) [extrait] | N1 | haute |
| 1.3 | **Le prix de départ (« price to beat ») est lui aussi une moyenne de 60 s.** « Both the price to beat and the final settlement price come from the applicable TWAP feed. » | Journal Polymarket, 2026-08-07 [miroir] | N1 | haute |
| 1.4 | Flux de règlement : `data.chain.link/streams/sol-usd-twap-60s-streams`. | Pages de tours de décembre 2026 [extrait] | N1 | haute |
| 1.5 | Vérification : comparer la moyenne 60 s publiée juste avant la fin à celle publiée juste avant le début redonne l'issue dans **2 932 tours sur 2 938 (99,8 %)**. Le prix instantané n'y arrive que dans 2 747 (93,5 %). Aucune égalité observée. | Jeu R | N0 | haute |
| 1.6 | Départs alignés sur :00, :15, :30, :45, sans trou, 96 tours par jour. | Jeu R, 744 ou 745 tours par quart d'heure | N0 | haute |
| 1.7 | Identifiant : `sol-updown-15m-<début en secondes Unix>`, avec `début = floor(maintenant / 900) * 900`. | Jeux R et E ; pages Polymarket | N0 | haute |
| 1.8 | Le marché accepte des ordres **environ 24 h avant** le début. En pratique presque rien ne s'y passe : 2,3 % du montant échangé l'est avant le début. | Notice du jeu E ; mesure sur le jeu E | N3, N0 | haute |
| 1.9 | Il existe aussi des tours SOL de **5 min** (depuis le 2025-12-18 dans les données), de 1 h et de 4 h. Les 5 min se règlent aussi sur la moyenne 60 s depuis le 2026-08-14. | Jeu `linyan1106` ; journal Polymarket [miroir] | N0, N1 | haute |
| 1.10 | Depuis le **2026-11-23**, les tours SOL 5 et 15 min sont créés sur les nouveaux contrats « Protocol V2 ». Le 2026-12-14, le moteur d'échange a changé (« NEX »). | Guide de migration Polymarket [extrait] ; journal, 2026-12-01 et 2026-12-09 [miroir] | N1 | moyenne |
| 1.11 | **Délai de résolution : non trouvé.** Règlement automatique, sans chiffre publié. | aucune source | | inconnue |

**Conséquence peu intuitive.** Le prix de départ est la moyenne de la minute **qui précède** le tour. Quand le tour ouvre, il est donc déjà figé, et connu environ 1,6 s plus tard (voir Q5). De même, pendant la dernière minute, le prix de règlement se fige peu à peu : à 30 s de la fin, la moitié de la moyenne est déjà acquise (déduction, si toutes les secondes pèsent pareil).

**Non publié** : bornes exactes de la moyenne, pondération, arrondi, traitement des valeurs manquantes (guides N5 concordants).

**Piège.** Des plateformes américaines (Public.com, Polymarket US) listent un « SOL 15 min » réglé sur CF Benchmarks. Ce n'est pas le même marché.

---

## Q2. Frais

### Polymarket

Formule : `frais = parts × taux × (p × (1 − p))^exposant`, payés par le preneur seulement. Le teneur de marché ne paie rien.

| Période (tours SOL 15 min) | Taux, exposant | Frais par part à 0,50 | à 0,80 | Preuve |
|---|---|---|---|---|
| jusqu'au 2026-01-06 | 0 | 0 | 0 | N0, fiche de chaque marché (`linyan1106`) |
| 2026-01-07 au 2026-03-29 | 0,25, exposant 2 | 1,56 c | 0,64 c | N0, idem ; journal du 2026-01-05 [miroir] |
| 2026-03-30 au 2026-11-20 | 0,07, exposant 1 | 1,75 c | 1,12 c | N0 jusqu'au 2026-08-07 ; journal du 2026-03-30 [miroir] |
| **depuis le 2026-11-20 23:59 UTC** | **0,01, exposant 1** | **0,25 c** (0,5 % de la mise) | **0,16 c** (0,2 % de la mise) | N1, page « Fees » [extrait] et journal du 2026-11-20 [miroir] ; **N0 : 112 168 transactions, taux médian 0,0100** |

- **Le Bitcoin 5 et 15 min est resté à 0,05**, soit cinq fois plus cher (N1 ; N0 : 0,0500 sur 768 378 transactions).
- Date de la dernière version : **2026-11-20**. Aucun changement de frais dans le journal jusqu'au 2026-12-15.
- Remise aux teneurs de marché : par paliers de volume sur 30 jours. 0 % sous 200 000 USD, puis 3, 7, 10 et 15 %. Sans intérêt à notre taille.
- Contradiction résolue : l'aide en ligne affiche encore 0,07 et une remise de 20 %. C'est l'ancien barème. Certaines sources disent 0,072 pour le printemps ; les fiches de marché disent 0,07.

### Jupiter Prediction : trois descriptions officielles incompatibles

| Hypothèse | Source | Frais totaux par part à 0,50 | à 0,80 |
|---|---|---|---|
| **A. Le double de Polymarket** | [FAQ Jupiter Predict](https://docs.jup.ag/user-docs/trade/predict/faq) [extrait] | 0,50 c | 0,32 c |
| **B. Frais Polymarket + 2 % du montant** | [centre d'aide Jupiter](https://support.jup.ag/) [extrait], page ancienne | 1,25 c | 1,76 c |
| **C. Grille de la doc développeur** (100 parts à 0,25 = 1,32 USD) | doc locale `prediction/index.mdx`, commit du 2026-12-02 | 1,75 c | 1,12 c |

- La grille C correspond exactement à `0,07 × p × (1 − p)`, arrondi au centime supérieur. Elle n'a donc sans doute pas suivi la baisse de novembre (déduction).
- Communs aux trois : pas de frais au retrait des gains, frais aussi à la revente, **arrondi au centime supérieur**.
- **À trancher sans rien dépenser** : la réponse de `POST /orders` (transaction non signée) contient `estimatedProtocolFeeUsd`, `estimatedVenueFeeUsd` et `estimatedTotalFeeUsd`. Le bot doit lire ces champs, jamais une formule en dur.
- Jupiter Forecast (BTC) : 0,1 % inclus dans le prix, d'après le centre d'aide [extrait].

Confiance : A moyenne, B faible, C faible.

---

## Q3. Tick, taille, liquidité, délais

| # | Fait | Source | Niveau | Confiance |
|---|---|---|---|---|
| 3.1 | Pas de prix : **0,01**, et 0,001 près des extrêmes (17 % des relevés). | Jeu R | N0 | haute |
| 3.2 | Minimum chez Polymarket : 5 parts (fixtures de marché « updown » ; valeur SOL non vue). Minimum chez Jupiter : **5 USD**. | `API_POLYMARKET.md` du chantier précédent ; doc Jupiter | N3, N1 | moyenne, haute |
| 3.3 | Écart achat-vente médian : **2 centimes** pendant 9 min, puis 1 centime. 9 fois sur 10, il ne dépasse pas 3 centimes. | Jeu R | N0 | haute |
| 3.4 | **Meilleure offre : 10 à 13 USD** en médiane pendant 12 min, 5 USD dans les 3 dernières minutes. | Jeu R | N0 | haute |
| 3.5 | Montant échangé par tour : **744 USD en médiane**, 897 en moyenne. Ordre preneur médian : 3,26 USD. | Jeu E | N0 | haute |
| 3.6 | Délai imposé au preneur : 250 ms, puis **50 ms** (2026-08-17), puis **150 ms** (2026-09-04). Baisse à **100 ms** prévue le 2026-12-18. | Journal Polymarket [miroir] | N1 | haute, sauf le dernier point |
| 3.7 | Le passage à 100 ms n'est **pas confirmé** comme effectif. | aucune source après le 18 | | inconnue |
| 3.8 | Délai de 500 ms supprimé le 2026-02-18 : lu dans des articles seulement. | DEV Community [extrait] | N5 | faible |

**Coût d'un achat par rapport au milieu du carnet** (3 premières minutes, médianes, jeu R, frais exclus) :

| Mise | 5 USD | 25 USD | 50 USD | 100 USD | 250 USD |
|---|---|---|---|---|---|
| Surcoût par part | 1,0 c | 1,4 c | 1,8 c | 2,4 c | 3,4 c |

**Le prix bouge vite.** En 10 s, le milieu du carnet bouge de 3,1 c en moyenne ; en 30 s, de 5,7 c. Or l'ordre Jupiter passe par un robot (« keeper ») dont **aucun délai d'exécution n'est publié**. Ce délai est une inconnue majeure.

---

## Q4. Qui gagne, qui perd

### Mesuré sur SOL 15 min (jeu E, 1 059 tours, 1 867 portefeuilles, frais compris, positions portées au règlement)

| Mesure | Valeur |
|---|---|
| Portefeuilles gagnants | 47 % |
| Résultat des **preneurs** | **−3,6 % du montant** (intervalle à 95 % : −7,5 % à −0,6 %) |
| Résultat des **teneurs de marché** | +3,4 % |
| Preneurs, sans les trois plus gros perdants | −1,2 % |
| Portefeuille preneur médian | −1,0 % |
| Part des gains prise par les 10 meilleurs | 67 % |
| Part du volume faite par les 50 plus actifs | 70 % |

**Prudence** : un seul portefeuille explique 16 000 USD des 34 000 USD perdus par les preneurs. Le signe est solide, l'ampleur ne l'est pas. Un portefeuille n'est pas une personne.

### Le marché est-il bien coté ? (jeu R, achat au prix demandé, frais de l'hypothèse A)

- À 5, 10, 13, 14 et 14,5 minutes, **aucune tranche de prix ne donne un gain statistiquement démontré**. Les meilleures cases (favoris entre 0,70 et 0,90 à une minute de la fin : +3 à +5 %) ont un intervalle qui contient zéro, sur 108 et 152 cas.
- **Les outsiders sous 0,30 en fin de tour perdent nettement** : à 14 min, −43 % entre 0,10 et 0,30, −65 % entre 0,02 et 0,10.
- **Contradiction à noter** : dans les transactions réelles du jeu E (10 à 13 jours), les achats sous 0,20 des 2 dernières minutes finissent à +0,7 %. Période plus courte et acheteurs qui choisissent leur moment. Le jeu R mesure un achat systématique, ce que ferait une règle simple.
- J'ai regardé une quarantaine de cases : une ou deux « bonnes » apparaîtraient par pur hasard.

### Publications

| Fait | Source | Niveau |
|---|---|---|
| BTC 15 min, 24 383 tours (février à octobre 2026) : **aucune des règles testées n'a d'avantage** hors échantillon. Les prix battent un modèle brownien à chaque minute. | [ziyad-m97/polymarket-updown](https://github.com/ziyad-m97/polymarket-updown), 2026-10 | N4 |
| **Piège de test** : l'historique de prix de Polymarket est horodaté environ 20 s trop tard. Mal joint, il fait apparaître +5,1 % de gain ; bien joint, −7,0 %. | idem | N4 |
| 64 modèles LightGBM, six cryptos, un jour : aucun ne bat le prix du marché. | [RabbitGo777/polymarket-updown-research](https://github.com/RabbitGo777/polymarket-updown-research), 2026-12-03. L'auteur vend des données. | N4 |
| BTC 5 min, un jour : 451 teneurs de marché +29 000 USD, 12 749 particuliers −66 700 USD. | [arXiv 2609.20017](https://arxiv.org/html/2609.20017) [extrait] | N4 |
| Manipulation du prix de clôture : 821 comptes, 8,2 M USD, BTC 5 min surtout. **Quasi absente du 15 min**, disparue du 5 min avec la moyenne 60 s. | Dai, Jia, Yu, [arXiv 2606.31675](https://arxiv.org/abs/2606.31675), v2 du 2026-11-24 [extrait] ; chiffres repris par la presse | N4 |
| Outsiders sous 10 centimes en crypto : −12,6 à −14,8 % ; favoris : +0,5 à +0,6 %, hors frais. | [arXiv 2609.12878](https://arxiv.org/html/2609.12878v1) [extrait] | N4 |
| Un bot piloté par un modèle d'IA sur BTC 5 min : 4 gains, 11 pertes, −49,5 % ; le mode papier surestimait beaucoup les gains. | Medium, @gwrx2005 [extrait], une seule session | N5 |

### État des stratégies connues

| Stratégie | Constat | Preuve |
|---|---|---|
| Course de vitesse contre Binance | **Fermée pour nous.** Sur SOL, Polymarket a fait la moitié de son ajustement 50 à 150 ms après Binance. Un ordre signé sur Solana puis relayé arrive bien après. | N4 (un jour, 145 chocs) |
| Acheter Up et Down pour moins de 1 USD | **N'existe pas au prix demandé** : la somme des deux meilleures offres n'est jamais passée sous 1,001. | N0, 31 jours |
| Tenue de marché | Le côté qui gagne. Jupiter ne propose que des **achats** à cours limité, et ses ordres sont relayés. | N0 ; FAQ Jupiter [extrait] |
| Favoris en fin de tour | Non démontré : achats à 0,90 et plus dans les 2 dernières minutes, −1,1 %. | N0, jeu E |
| Suivi de tendance | Aucune étude sérieuse trouvée en sa faveur. | |

**Effet des frais de 2026.** Des articles disent que les frais de janvier ont tué l'arbitrage de latence. Je n'ai trouvé **aucune mesure indépendante** de cet effet. Depuis novembre, les frais SOL ont été divisés par sept : cet obstacle a presque disparu, pour tout le monde.

---

## Q5. Prix de référence

| # | Fait | Source | Niveau | Confiance |
|---|---|---|---|---|
| 5.1 | **Binance cote SOL environ 10 points de base au-dessus de Chainlink** (médiane 10,4 ; de 4,4 à 18,7). L'écart vient sans doute de USDT contre USD. | Jeu R | N0 | haute |
| 5.2 | **Coinbase SOL-USD colle à Chainlink** : médiane 0,1 point de base (−2,0 à +2,2). | Même éditeur que R, un seul jour (2026-10-20) | N0 | moyenne |
| 5.3 | Mouvement médian d'un tour : **18 points de base**. Comparer un prix Binance au prix de départ Chainlink donne donc une erreur grossière. | Jeu R | N0 | haute |
| 5.4 | Comparer **Binance à Binance** (moyenne 60 s de fin contre moyenne 60 s de début) redonne l'issue dans **99,1 %** des tours, et 99,96 % quand le mouvement atteint 2 points de base. Avec les prix instantanés : 93,0 %. | Jeu R | N0 | haute |
| 5.5 | Le prix Chainlink suit Binance avec 1 à 2 s de retard, puis met environ **1,6 s** à arriver (1,1 à 2,2 s). | Un jour en 1 s ; jeu R | N0 | moyenne, haute |
| 5.6 | Pyth SOL/USD : pas d'étude comparant Chainlink, Binance et Pyth sur SOL. | recherche | | inconnue |

### Les accès gratuits au prix officiel ont fermé en 2026

| Source | État | Preuve |
|---|---|---|
| Flux RTDS de Polymarket | **arrêté le 2026-11-30** pour les prix | [guide de migration](https://docs.polymarket.com/migrate/rtds-to-polybolt) [extrait], N1 |
| PolyBolt, son remplaçant (`price.crypto.twap`, `solusd`, fenêtre 60 s) | exige un compte Polymarket **et une clé Chainlink** depuis le 2026-11-30 | journal du 2026-11-16 [miroir], N1 |
| Chainlink Data Streams | palier gratuit supprimé le 2026-09-01 ; environ 150 USD par mois et par flux d'après un tiers | [Chainlink](https://docs.chain.link/changelog/data-streams-free-tier-winding-down) [extrait], N1 ; prix N5 |
| Pyth Hermes | clé obligatoire depuis le 2026-08-26 | [Pyth](https://docs.pyth.network/price-feeds/core/upgrade/preparing) [extrait], N1 |
| Binance et Coinbase, flux publics | gratuits à ma connaissance, non vérifiés ici | |

### Connaître le prix de départ d'un tour

1. **Lire** `eventMetadata.priceToBeat` sur `gamma-api.polymarket.com/events/slug/sol-updown-15m-<début>`. Champ absent de la doc mais vu en direct par des développeurs ([tundra-connect, PR 83](https://github.com/TundraSoft/tundra-connect/pull/83), N3). Des vendeurs de données affirment le contraire (N5). Délai d'apparition inconnu. À tester.
2. **Reconstruire** : moyenne Coinbase ou Binance des 60 s avant le début, comparée ensuite **à la même source**. Gratuit, et mesuré à 99,1 % avec Binance.
3. **Payer** le flux Chainlink.

---

## Q6. Restrictions par pays

| Pays | Polymarket | Jupiter Prediction |
|---|---|---|
| **Suisse** | Absente de la liste de Polymarket. Mais `polymarket.com` est **bloqué par les fournisseurs d'accès**, sur ordre de la Gespa (autorité des jeux), depuis le 2024-11-26. La Gespa traite ces marchés comme des jeux d'argent. | Pas de blocage trouvé. **Statut juridique non établi.** |
| **France** | Fermeture de positions seulement, site et API. | Pas de blocage web trouvé. |
| Allemagne, Belgique, Italie, Pologne, Slovaquie, Slovénie | Fermeture de positions seulement, site et API. | idem |
| Pays-Bas, Irlande | Site restreint, API ouverte. | idem |
| Portugal, Hongrie | Blocage par l'État, pas par Polymarket. | idem |

Sources : [aide Polymarket](https://help.polymarket.com/en/articles/13364163-geographic-restrictions), vue comme vieille d'environ 13 jours [extrait] (N1, confiance moyenne) ; Suisse : sources secondaires concordantes (N5, confiance moyenne), liste officielle de la Gespa non ouverte.

**Jupiter** : la doc locale (2026-12-02) bloque les adresses des **États-Unis et de Corée du Sud**. La doc en ligne ajoute **l'Australie** (erreur `unsupported_region`) [extrait]. L'application mobile bloque aussi « des parties de l'UE », sans liste trouvée. Les conditions d'utilisation interdisent le contournement par VPN.

**Ce n'est pas un avis juridique.** L'humain doit vérifier son propre cas avant tout ordre réel.

---

## Q7. Données historiques gratuites

Fichiers listés par l'API Hugging Face le 2026-12-22.

### Cotes des marchés SOL 15 min

| Identifiant | Période | Contenu | Taille | Licence |
|---|---|---|---|---|
| **`RabbitGo777/polymarket-updown-10s`** | 2026-08-01 au 2026-12-21, ajout quotidien | barres de 10 s, carnet à 10 niveaux, issue, **Binance et Chainlink sur la même horloge** | 8,56 Go ; SOL 1,37 Go, 567 fichiers | CC-BY-4.0 |
| **`estradax/polymarket-15m-updown`** | 2026-12-07 au 2026-12-20 | carnet complet, transactions, portefeuilles, frais réels | environ 25 Go | **aucune affichée** |
| `linyan1106/polymarket-historical-market-data` | 2025-10-27 au 2026-08-07 | 27 227 tours SOL 15 min avec issue et barème de frais ; cotes à la minute ; transactions depuis 2026-01 ; bougies 1 min | 8,94 Go | « other » |
| `aliplayer1/polymarket-crypto-updown` | s'arrête vers le 2026-09-17 | meilleurs prix, transactions, Binance et Chainlink | 29,1 Go ; SOL 2,8 Go | MIT |
| `whodisidk/polymarket-sol-updown-market-data` | 2026-03-28 au 2026-06-08 | carnets toutes les 125 ms environ | 11,0 Go | **aucune affichée** |
| `RabbitGo777/polymarket.sol_20261020.v4.1s.parquet` | un jour, 2026-10-20 | barres de 1 s, cinq bourses et Chainlink | 0,19 Go | CC-BY-4.0 |

Colonnes utiles du premier : `ts`, `market_start_ts`, `market_end_ts`, `outcome`, `winning_outcome`, `bid_price_00` à `ask_size_09`, `spread_twap`, `volume` ; côté Chainlink : `price`, `twap_60s`, `event_lag_ms`.

**Pièges du premier jeu**
- `winning_outcome` est l'issue future. Ne jamais la donner au modèle.
- L'heure Chainlink est celle du calcul, pas de l'arrivée. Prendre la barre **précédente**.
- Les tailles sont en USD, pas en parts.
- 192 lignes sans issue le 2026-12-20.

### Prix SOL

| Identifiant | Période | Pas | Taille | Licence |
|---|---|---|---|---|
| **`Torch-Trade/solusdt_spot_1m_05_2021_to_09_2026`** | 2021-05-01 au 2026-09-30, 2 849 370 lignes | 1 min, Binance au comptant | 59 Mo | MIT |
| `humblefool06/sol-usdt-1m-candles` | 2020-08-11 au 2026-08-13 | 1 min | 312 Mo | CC-BY-4.0 |
| `rogerdehe/klines-binance` | contrat perpétuel SOL jusqu'au 2026-06-30 (vérifié en 15 min) | 1 min à 1 jour | non mesurée | MIT |
| `binance.sol` dans le jeu R | 2026-08-01 au 2026-12-21 | 10 s, comptant et perpétuel | inclus | CC-BY-4.0 |

Bougies de **1 s** sur 2025-2026 : aucun jeu Hugging Face trouvé au-delà d'un jour. La source habituelle, `data.binance.vision`, est refusée ici. **Kaggle** : rien trouvé pour SOL 15 min.

**Régimes à ne pas mélanger dans un test** : frais (2026-01-07, 03-30, 11-20), règlement sur moyenne (2026-08-07), moteur NEX (2026-12-14). Le régime actuel complet n'a que **8 jours** ; frais actuels et moyenne 60 s ensemble, **un mois**.

---

## Ce que ça change pour le bot

1. **Vérifier d'abord que Jupiter propose SOL 15 min.** Sa doc utilisateur parle de tours de 5 et 15 min « on crypto prices » sans nommer SOL. Le code cite une route cachée `GET /events/crypto/timed` avec `sol` et `15m`, mais seul BTC avait été vu en direct (note du 2026-07-02). Sans réponse, tout le reste est théorique.
2. **Raisonner en moyenne de 60 s**, au départ comme à l'arrivée. Même en connaissant le dernier prix instantané, on se trompe de sens dans environ 7 % des tours.
3. **Ne jamais comparer Binance au prix de départ officiel.** Garder la même source aux deux bouts, Coinbase SOL-USD de préférence. TradingView : choisir un symbole en USD.
4. **Lire les frais dans la réponse de Jupiter**, ordre par ordre, et refuser l'ordre au-delà d'un plafond.
5. **Seuil à battre**, mise de 5 USD à un prix proche de 0,50, demi-écart de 1 c compris : 1,5 c par part (A), 2,25 c (B), 2,75 c (C). Il faut donc avoir raison **51,5 à 52,75 % du temps** face à un prix de milieu de 50 %, avant tout retard d'exécution.
6. **Miser petit.** La meilleure offre vaut une dizaine de dollars. Au-delà de 25 USD, le bot paie son propre poids.
7. **Mesurer le délai du robot de Jupiter** avant de croire un résultat papier. Simuler l'achat au prix demandé 10 à 30 s après la décision, pas au prix vu.
8. **Hypothèse de départ honnête : pas d'avantage.** Le marché est bien coté, les preneurs perdent, et un LLM n'apporte pas de vitesse. Le bot doit pouvoir répondre « je ne mise pas », et c'est le résultat le plus probable.
9. **Interdire les outsiders sous 0,30 dans les deux dernières minutes.** C'est la perte la plus nette du jeu R, à confirmer sur les autres mois (voir la contradiction en Q4).
10. **Ne pas dépendre de Polymarket depuis la Suisse** : le site y est bloqué par les fournisseurs d'accès. Prévoir la reconstruction du prix de départ.

## Questions encore ouvertes

| Question | Comment la fermer |
|---|---|
| Jupiter liste-t-il SOL 15 min aujourd'hui ? | une lecture de `/events` par l'humain, avec sa clé |
| Quels frais réels (A, B ou C) ? | lire `estimatedTotalFeeUsd` sur un ordre construit, jamais signé |
| Quel délai entre la signature et l'exécution ? | non publié ; premier ordre réel minimal, décidé par l'humain |
| Le robot de Jupiter gère-t-il les contrats V2 et NEX pour SOL ? | même vérification |
| `priceToBeat` est-il disponible, et quand ? | lecture de l'API Gamma depuis un réseau autorisé |
| Délai du preneur : 150 ou 100 ms ? | journal Polymarket après le 2026-12-18 ; sans effet à notre vitesse |
| Droit suisse pour un usage via Jupiter | avis d'un juriste ou de la Gespa |
