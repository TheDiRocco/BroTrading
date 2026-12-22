# B. Stratégie « Up ou Down » SOL 15 min : ce que disent les preuves

Date : 2026-12-22. Recherche seule : aucun code du projet, aucune API de trading, aucun ordre.

## 0. À lire avant tout

**Limite majeure de cette recherche.** Le réseau de la session bloque arXiv, Substack et les dépôts
GitHub tiers. **Aucune source externe n'a été ouverte en texte intégral** : tout vient d'extraits et de
résumés rendus par le moteur de recherche. Chaque chiffre externe est donc « lu dans un extrait », pas
« vérifié dans le tableau d'origine ». Les sources à ouvrir en priorité sont listées au §9.

**Cotes.** N0 observation directe ; N1 documentation officielle ; N4 publication ou prépublication
(arXiv et SSRN ne sont pas relus par des pairs) ; N5 article ou étude d'un éditeur ou auteur identifié ;
N6 dépôt ou auteur non vérifiable. **[calcul]** = calcul ou dérivation de cette recherche, à revérifier
sur données. **[jugement]** = avis, sans preuve directe.

**Conclusion courte.**
1. Le prix du marché est le meilleur prédicteur connu. Tous les modèles publics comparés proprement à ce
   prix font égal ou moins bien, et perdent après frais.
2. Le seul signal de direction documenté sur SOL à 15 min est un léger retour à la moyenne : AUC 0,529,
   soit environ 52 % de bonnes directions **[calcul]**. C'est l'ordre de grandeur des coûts.
3. Un LLM n'ajoute presque rien au prix du marché, et il est instable et trop sûr de lui. Il ne doit pas
   décider. Au mieux : droit de veto, et ajustement borné, d'abord mesuré à blanc.
4. **Recommandation : ne pas engager d'argent réel maintenant.** Enregistrer, simuler en papier avec des
   hypothèses écrites d'avance, et n'ouvrir le réel que si un test séquentiel net de frais passe.

---

## S1. Juste valeur du binaire

### La formule naïve est fausse pour ces marchés depuis août 2026
- La formule Φ(ln(S/K)/(σ√τ)) suppose un règlement sur un prix instantané.
- Depuis le **7 août 2026**, Polymarket règle ses marchés crypto Up/Down sur une **moyenne temporelle
  (TWAP) Chainlink**, fenêtre de **60 s pour les tours de 15 min**, à l'ouverture (prix à battre) comme à
  la clôture ; égalité = Up [1][2][3]. Une étude de dépôt confirme « TWAP 60 s à la clôture contre
  l'ouverture » et retrouve 96,8 % des résultats avec la moyenne des 60 dernières secondes, contre 85,2 %
  avec la moyenne de tout le tour [4]. Kalshi moyenne aussi 60 s, sur un autre indice (CF Benchmarks) [5].
- La méthode exacte de Chainlink (échantillonnage, pondération, arrondi) **n'est pas publiée** ;
  Polymarket déconseille de la recalculer soi-même [6].

### Formule corrigée **[calcul, vérifié par simulation Monte-Carlo]**
Notations : K = TWAP d'ouverture, w = 1 min, τ = temps restant, σ = volatilité par √min, prix en log.
- **Avant la dernière minute (τ ≥ w)** : P(Up) = Φ( ln(S/K) / (σ·√(τ − 2w/3)) )
- **Dans la dernière minute (τ < w)**, avec Ā la moyenne déjà écoulée de la fenêtre :
  M = ((w−τ)·Ā + τ·S)/w, et P(Up) = Φ( ln(M/K) / (σ·√(τ³/(3w²))) )

| Temps restant | P naïve | P avec TWAP | Erreur de la formule naïve |
|---|---|---|---|
| 5 min | 84,1 % | 85,9 % | 1,7 pt |
| 3 min | 84,1 % | 87,2 % | 3,0 pts |
| 2 min | 84,1 % | 89,0 % | 4,8 pts |
| 1 min | 84,1 % | 95,8 % | 11,7 pts |

Conséquence : un modèle naïf croit que le favori est trop cher en fin de tour et achète l'outsider. Il
« trouve » un avantage de 2 à 12 points qui n'existe pas.

Autre conséquence : à l'ouverture, S diffère déjà de K (K est une moyenne de la minute passée). Un écart
d'un écart-type donne déjà P ≈ 56 %, deux écarts-types 62 % **[calcul]**. **Le tour ne commence donc pas à
50/50.** Cela concorde avec une étude de 23 909 marchés BTC 15 min : prix d'avant ouverture proche de
56,5 c → 57 % de Up ; 47,4 c → 46,8 % [7]. Le marché le sait déjà.

### Sensibilités **[calcul]**
- **Erreur sur σ** : au pire (z ≈ 1), 10 % d'erreur sur σ = 2,3 à 2,5 points ; 20 % = 4,4 à 5,3 points.
  C'est plus que tout avantage plausible.
- **Queues épaisses** : à variance égale et σ connu, une loi de Student à 4 degrés donne 74,1 % au lieu de
  69,1 % à z = 0,5, et 88,5 % au lieu de 84,1 % à z = 1. Elle réduit la certitude seulement au-delà de z ≈ 2.
- **Base entre sources de prix** : pour BTC, Binance est à environ 2,5 pb de l'oracle [8]. Si SOL a le même
  écart (non mesuré) et 70 % de volatilité annuelle, cela vaut près du prix à battre : 3 points à 10 min,
  9 points à 2 min, 17 points à 1 min.

### Quelle estimation de σ ?
- Modèles HAR (volatilité réalisée à plusieurs échelles) meilleurs que GARCH en crypto, surtout à court
  horizon [9][10]. L'ordre peut changer selon la fonction de perte (QLIKE) [11].
- Garman-Klass bat GARCH dans une étude avec référence 5 min Binance ; Rogers-Satchell est le plus mauvais
  ajustement dans une autre [12][13].
- Bruit de microstructure faible sur Bitcoin jusqu'à un pas d'environ 1 min [14] ; en actions, il est
  difficile de battre nettement la volatilité réalisée 5 min [15]. SOL est moins liquide : prudence.
- Saisonnalité forte : heure, jour, et **à l'intérieur de l'heure** ; pics à 0 h et 16 h UTC [16][17]. La
  prise en compte de l'heure améliore HAR d'environ 4 % en QLIKE à une heure (dépôt, BTC et ETH) [18].
- En prépublication 2026, classer par la volatilité courante, **sans apprentissage**, bat XGBoost pour les
  événements extrêmes à la minute [19].
- **Trou** : aucune comparaison directe EWMA, HAR, Garman-Klass à un horizon de 1 à 15 min trouvée, ni
  aucune sur SOL. Affirmer un « meilleur » serait inventer.

**À retenir** : commencer par la volatilité réalisée 1 min en EWMA (demi-vie 10 à 30 min) multipliée par un
profil horaire, plus un multiplicateur recalibré chaque semaine ; comparer à un HAR (5, 30, 120, 480 min).
Choisir sur la log-loss du binaire, pas sur l'erreur de σ. **[jugement]**

---

## S2. Prévisibilité de la direction à 5-15 min

| Signal | Chiffre trouvé | Net de frais ? | Source |
|---|---|---|---|
| Retour à la moyenne 15 min, 183 paires Binance, hors échantillon | AUC moyenne 0,531 (15 min), 0,521 (1 h), 0,496 (4 h) ; 90 % des paires significatives | Non : pic de 1,3 pb brut contre 5 pb de coût | [20] N4 |
| Idem, **SOL** (autre plateforme) | **AUC 0,529, p < 0,001** | Non | [20] N4 |
| Critique du même article | environ la moitié de l'écart crypto/actions serait un artefact de mesure | | [21] N6 |
| Effet quart d'heure (6 contrats perpétuels Binance) | direction juste 56,6 % **sur les 10 premières secondes** ; R² 3,4 % ; 0,51 pb brut par trade | Non | [22] N4, chiffres via presse |
| Déséquilibre d'ordres à l'ouverture du quart d'heure | prédit à **4-12 h**, effet bien plus faible aux fréquences fines | | [22] N4 |
| Momentum 1 h sur marchés 15 min (test écrit d'avance, 1 136 marchés) | momentum : rien (θ = −0,043) ; retour à la moyenne réel hors échantillon ; **le prix du marché reste un peu meilleur** | Non | [4] N6 |
| Déséquilibre du carnet | premier prédicteur, mais à un horizon d'environ **3 s** | | [23] N4 |
| Flux d'ordres | R² 0,094 à 1 s, 0,019 à 10 s | | [24] N4, actif incertain |
| BTC → SOL | rien de publié à haute fréquence ; corrélation journalière 0,829 sans décalage ; une thèse trouve BTC souvent **en retard** | | [25][26] |
| Funding, positions ouvertes | aucune étude trouvée à l'échelle de la minute | | |
| Séries de tours (BTC) | après 3 Up : 46,4 % de Up (n = 857) ; après 3 Down : 50,9 % (n = 1 025) | faible, non corrigé | [27] N5 |

**Conversion [calcul]** : AUC 0,529 correspond à environ **52,05 %** de directions justes (hypothèse
binormale). L'avantage brut plafonne donc vers **2 points**, si le marché n'en intègre rien.

**Vitesse.** Après un mouvement Binance ≥ 5 pb, la première réaction médiane de Polymarket prend
**347 ms** [28]. Sur un gros mouvement isolé, l'essentiel de l'ajustement a pris environ 20 s [29]. À 5-60 s
de latence, tout signal de carnet, de flux ou de décalage BTC→SOL arrive trop tard.

**Indicateurs techniques (RSI, MACD, EMA).** Ce sont des transformations des mêmes bougies : ils ne peuvent
pas contenir plus que le retour à la moyenne ci-dessus. En journalier, des études trouvent des règles
rentables, mais Bitcoin perd sa prévisibilité hors échantillon [30]. À l'horizon qui nous concerne, sur
Kalshi BTC 15 min : **102 stratégies gagnantes sur 4 904**, ROI médian −14,5 % [31]. Des modèles d'AUC ≈ 0,60
ne donnent pas de rendement économique fiable après coûts [32].

### Coûts d'entrée **[calcul]**
Hypothèses : écart médian SOL 15 min de 1,8 c, soit 0,9 c de demi-écart (une journée, 96 marchés) [33] ;
frais Polymarket = coef × p × (1−p), coef **0,01 pour SOL depuis le 20 novembre 2026** (0,05 pour BTC,
0,07 avant) [34][35]. Position gardée jusqu'au règlement. Avantage nécessaire, en points, pour être à zéro :

| Prix milieu | Polymarket direct | Jupiter = 2 × Polymarket [36] | Jupiter = 2 % du montant + Polymarket [37] | Ancien régime 0,07 direct |
|---|---|---|---|---|
| 0,50 | 1,15 | **1,40** | **2,17** | 2,65 |
| 0,70 | 1,11 | 1,31 | 2,52 | 2,34 |
| 0,90 | 0,98 | 1,07 | 2,80 | 1,48 |
| 0,95 | 0,94 | 0,98 | 2,86 | 1,18 |

**Contradiction non levée** : la FAQ de Jupiter dit « frais supplémentaires égaux à ceux de Polymarket » ;
son centre d'aide dit « 2 % du montant, à l'achat et à la vente ». À trancher par le champ de frais rendu
par `POST /orders`. L'arrondi au cent supérieur pénalise aussi les petites mises.

**Avantage réaliste** : brut 0 à 2 points ; net **−1 à +0,6 point**, centré vers zéro ou un peu dessous.
**[jugement, appuyé sur les deux tableaux]**

---

## S3. Un LLM sait-il décider ?

### Preuves
- **Presque aucune information au-delà du prix.** Environ 371 000 prévisions résolues (ForecastBench,
  juillet 2024 à mai 2026) : gain d'environ **0,001 nat** de log-vraisemblance sur le prix du marché, sans
  progrès en deux ans [38]. À p = 0,5, cela équivaut à un écart utile d'environ 2,2 points **avant** tout
  coût **[calcul]**, et sur des questions d'actualité, pas sur des bougies.
- **Argent réel (Prediction Arena)** : −16,0 % à −30,8 % sur Kalshi ; −1,1 % en moyenne sur Polymarket [39].
- **PolyBench** (38 666 marchés, exécution simulée sur carnet) : 2 modèles sur 7 positifs, malgré une
  confiance déclarée élevée partout [40]. Une seule semaine de données.
- **Alpha Arena saison 1** (perpétuels crypto, 17 jours) : 2 gagnants sur 6, ensemble environ −28 %, un
  modèle à −63 % [41]. Ni référence ni test de significativité publiés.
- **LiveTradeBench** : 21 modèles sur 50 jours, le score général ne prédit pas le résultat de trading [42].
  **StockBench** : la plupart ne battent pas l'achat-conservation, sans même compter les frais [43].
  **FINSABER** : les avantages publiés s'effacent sur longue période et univers large [44].
- **Séries numériques** : retirer le LLM des méthodes de prévision « à base de LLM » donne des résultats
  équivalents ou meilleurs (NeurIPS 2024) [45].
- **Instabilité** : même à température 0, mêmes données, un LLM produit des suites d'ordres très
  différentes ; les auteurs jugent l'émission directe d'ordres « fondamentalement peu fiable » [46]. Côté
  Azure, la graine ne garantit pas la reproductibilité [47].
- **Surconfiance** : KalshiBench, 5 modèles tous surconfiants ; **27 % d'erreurs quand ils affichent plus
  de 90 %** ; le modèle à raisonnement renforcé est le plus mal calibré ; un seul fait à peine mieux que la
  fréquence de base [48].
- **Abstention** : le meilleur de 17 modèles n'atteint que 59,5 % ; les preuves fabriquées poussent à
  s'engager [49].

### Preuves contraires, à garder en tête
- Mélanger un système LLM au marché a amélioré le Brier : 0,106 contre 0,111 pour le marché seul, avec
  environ un tiers de poids au LLM (AIA Forecaster) [50]. Questions d'actualité, pas de prix à 15 min.
- Une étude MDPI annonce des LLM meilleurs que les modèles classiques à la minute sur 12 cryptos [51]. Force
  surtout sur les stablecoins ; chiffres de direction non trouvés.
- ForecastBench annonce une parité probable avec les meilleurs prévisionnistes humains [52], contestée.
- **Aucune expérience indépendante d'un LLM sur les tours crypto de 15 min n'a été trouvée.**

### Fuite temporelle
Un LLM **ne peut pas être évalué sur le passé** : il peut connaître la suite, et les dates de documents sont
peu fiables [53]. Avec des documents qui fuient, le Brier passe de 0,242 à 0,108 [54]. Seule une évaluation
en avant, horodatée avant le résultat, compte.

### Ce qui aide
Fournir la probabilité a priori ; agréger plusieurs appels ; recalibrer après coup (Platt) ; sortie
structurée ; option « s'abstenir » par défaut ; mesurer avec et sans prix visible (ancrage plausible, non
prouvé : ablation sur 50 marchés, intervalle incluant zéro [55]).

### Rôle recommandé
| Rôle | Avis |
|---|---|
| Décideur (Up/Down, mise) | **Non.** Contredit par l'ensemble des preuves. |
| Filtre ou veto | **Oui, en premier.** Peut seulement empêcher un trade : événement programmé, flux de données incohérent, régime anormal. Coût limité si le modèle se trompe. |
| Ajusteur borné | **À blanc d'abord.** Correction en log-cotes plafonnée à ±0,08 (±2 points à p = 0,5), poids nul en réel tant que son apport n'est pas prouvé. |

Le LLM n'a rien à calculer : la juste valeur, le seuil et la mise sont du code déterministe.

---

## S4. Biais des prix : favori-outsider, fin de tour

- **Général** : biais favori-outsider sur Kalshi (plus de 300 000 contrats, −22 % en moyenne après frais,
  preneurs environ −32 %, teneurs environ −10 %), en baisse avec le temps [56]. Sur Polymarket (588 M de
  trades), **la crypto est l'une des deux catégories où il est le plus net**, favoris positifs [57]. L'extrait
  ne sépare pas les tours de 15 min.
- **Mais** : sur 766 M de trades, les stratégies preneuses testées perdent **−14 % à −53 %** après frais et
  demi-écart ; seule la tenue de marché passive est positive, et seulement en miniature (+11,9 % plafonnée
  à 10 $ par marché, +1,3 % à 15 $, −24 % à 100 $) [58].
- **Marchés 15 min** : bien calibrés avant ouverture [7]. Pour **SOL 15 min** à 60 s de la fin, Brier 0,031,
  le favori perd 4,2 % du temps, soit environ 4 cas sur 96 ; intervalle à 95 % **[calcul]** : 1,6 à 10,2 % [33].

### Acheter le favori en fin de tour : preuves contradictoires
| Étude | Résultat | Cote |
|---|---|---|
| Kalshi BTC, 1 258 tours, favoris 80-99 c, dernière minute | **+1,90 c** par contrat net (le graphique du même article dit +2,67 c) | [59] N5, vendeur |
| Même site, environ 2 700 tours, favoris 95-99 c à 90 s | **−0,22 c** net | [60] N5, vendeur |
| Kalshi BTC, 6 298 tours, meneur entre 90 et 99 c | +0,67 c brut contre 1,55 c de frais : **perdant** | [61] N5, vendeur |
| Flux d'alertes tiers | 91,21 % de gains à un prix moyen de 91,74 c : **perdant** avant frais | [62] N5, vendeur |
| Favoris ≥ 85 % à 1 min, 1 825 tours | 1,6 % perdent (intervalle 1,1 à 2,3 %) ; prix moyen payé inconnu | [63] N5 |
| Polymarket BTC, entrées 95-100 c | 86 % de gains, −792 564 $ cumulés | [64] N5, incompatible avec les autres |

**Verdict** : pas d'avantage établi. Le meilleur cas vaut 2 c, sur une autre plateforme et un autre actif.
Avec Jupiter à 2 % du montant, il faut 97,9 % de réussite pour un favori à 95 c : c'est mort. Avec l'autre
barème, il en faut 96,0 %.

**Fader les extrêmes** (acheter l'outsider) : contre-indiqué. Le biais documenté va dans l'autre sens.

**Manipulation du règlement** : forte sur 5 min BTC avant août 2026 (821 comptes, 8,2 M$) ; en 15 min,
+7 % de flux dans les 10 dernières secondes contre +50 %, sans effet de prix détectable [8]. SOL, moins
profond, n'est pas couvert par ce constat.

---

## S5. Décision, mise, preuve

### Règle de décision proposée
1. `p_marché` = milieu du carnet ; `p_modèle` = formule TWAP du S1, recalibrée.
2. logit(p) = logit(p_marché) + a·[logit(p_modèle) − logit(p_marché)] + b·Δ_LLM, avec |Δ_LLM| ≤ 0,08.
   **En réel, au départ a = b = 0** : le bot ne trade pas. En papier, on simule a = 1. Les poids ne montent que s'ils sont estimés positifs en
   avant. C'est le sens d'« abstention par défaut ».
3. `q` = prix demandé réel + frais + arrondi, tout compris, par contrat.
4. Entrer seulement si p − q ≥ m, avec m = max(2 points, 1 erreur-type de p).
5. Ordre à prix limite, recalcul juste avant l'envoi ; annuler si `p_modèle` a bougé de plus de 2 points
   depuis la photo donnée au LLM.

**Pourquoi le point 5 est vital [calcul]** : écart-type de la variation de la juste probabilité près de 50 %.

| Temps restant | en 5 s | en 15 s | en 60 s |
|---|---|---|---|
| 14 min | 3,2 pts | 5,5 pts | 10,9 pts |
| 7 min | 4,6 pts | 7,9 pts | 15,9 pts |
| 3 min | 7,5 pts | 13,1 pts | 26,1 pts |

Une réponse de LLM vieille de 5 à 60 s porte sur un prix périmé. Un ordre limite figé se fait alors exécuter
surtout quand le marché a bougé contre lui (antisélection).

### Mise
- Kelly pour un contrat au coût complet q : f* = (p − q)/(1 − q). Avec p estimé, il faut réduire la mise
  (Baker et McHale 2013) [65].
- **Exemple [calcul]** : q = 0,514, le bot croit 0,55, la vérité est 0,52. Croissance par pari, en
  dix-millièmes : Kelly plein **−17,4** ; demi −2,2 ; quart **+0,5**. Si la vérité est 0,514 (aucun
  avantage), même le quart perd.
- Proposition : mise = min(¼ f*, 1 % du capital, 20 % de la profondeur au prix limite). Si le résultat est
  sous l'ordre minimum, s'abstenir. Avec 5 $ minimum et p = 0,54, il faut environ **375 $** de capital.
- Profondeur affichée SOL 15 min : environ **25 USDC** au meilleur niveau, 992 $ de volume par marché [33].
  La stratégie ne peut pas grossir : +0,5 c sur 20 contrats = 0,10 $ par trade.
- Limites : une position par tour, pas de moyenne à la baisse, arrêt journalier à −3 %, arrêt définitif à
  −15 % avec revue humaine. BTC et SOL sur le même tour = un seul risque. **[jugement]**

### Taille d'échantillon à p ≈ 0,5 **[calcul]**
n = (z_α + z_β)² · p(1−p) / δ², test unilatéral à 5 %, puissance 80 % : (1,645 + 0,842)² × 0,25 = 1,546 ;
n = 1,546/δ². SOL offre 96 tours par jour.

| Avantage réel **net** | n (5 %, 80 %) | jours si on trade chaque tour | jours si on trade 1 tour sur 10 | n avec seuil sévère (0,135 %) |
|---|---|---|---|---|
| 1 pt | 15 457 | 161 | 1 610 | 36 895 |
| 2 pts | 3 865 | 40 | 403 | 9 224 |
| 3 pts | 1 718 | 18 | 179 | 4 100 |
| 5 pts | 619 | 6,4 | 64 | 1 476 |

Seuil sévère si l'on essaie une trentaine de variantes. Pour un favori à 95 c, prouver +1 point demande
2 740 trades.

**Conséquence** : l'avantage plausible (< 1 point) demande plus de cinq mois de tours **tous** tradés pour
être seulement détecté. Une bonne semaine ne prouve rien.

### Tests
- **Référence = le prix du marché, jamais 50 %.** Log-loss et Brier du modèle contre ceux du prix.
- **Test principal** : régression logistique du résultat sur logit(p_marché) et l'écart
  logit(p_modèle) − logit(p_marché) ; on teste le coefficient de l'écart. Il demande environ **4 fois moins
  de données** que la différence de Brier, qui exige n ≈ 6,18/δ² **[calcul]**. Même test pour Δ_LLM.
- **Test séquentiel** : suivre un capital papier W qui parie ¼ de Kelly au coût complet q. Si le bot n'a pas
  d'avantage, P(W atteint un jour 20 × la mise de départ) ≤ 5 % (inégalité de Ville) : on peut regarder
  chaque jour sans tricher. Cadre général : Choe et Ramdas [66].
- Intervalles par blocs d'un jour (les tours voisins partagent le même régime).
- Avec et sans LLM, sur les mêmes tours.

---

## S6. Pièges des backtests

1. **Prix non exécutables.** Le milieu n'est pas achetable : 0,9 c d'écart sur SOL, 25 USDC de profondeur.
2. **Délai.** Rejouer avec 5, 15 et 60 s de retard (table S5). Par Jupiter, l'ordre passe en plus par un
   exécutant tiers (« keeper », voir `REGISTRE.md` D-023) : délai à mesurer. Un dépôt a vu son gain principal se révéler
   un artefact de cotations périmées [67]. Un autre a publié une correction pour un décalage d'horodatage [29].
3. **Bougie en cours.** N'utiliser que des bougies closes ; vérifier si l'horodatage est celui de
   l'ouverture ou de la clôture ; les indicateurs TradingView se recalculent sur la bougie en formation.
4. **Mauvaise source de prix.** Règlement Chainlink TWAP 60 s, pas Binance, ni Pyth, ni TradingView.
   Rejouer d'abord les résultats officiels : exiger plus de 99 % d'accord avant toute étude (une équipe
   atteint 99,79 % sur BTC 5 min [68]).
5. **Ruptures de régime.** Frais en janvier 2026 ; délai preneur supprimé en février [69] ; TWAP le 7 août ;
   frais SOL à 0,01 le 20 novembre ; nouveau moteur avec délai preneur de 150 ms en décembre [70]. Seule la
   période **depuis le 20 novembre** ressemble au présent : environ 3 000 tours SOL, de quoi détecter
   2 points, pas 1.
6. **Sur-ajustement.** Kalshi BTC 15 min : la famille gagnante d'avril (93 variantes rentables sur 96)
   a donné **0 sur 100** au test suivant [31]. Compter tous les essais ; ratio de Sharpe corrigé et
   probabilité de sur-ajustement (Bailey et López de Prado) [71].
7. **Du backtest au réel.** Modèle log-normal : +7,08 c par contrat, t = 7,49 sur 2 468 trades simulés ;
   en réel, **−135 $ en 46 trades** au lieu de +120 $ attendus, à cause de petites frictions [72].
8. **Sens des transactions.** Déduit du flux public de Polymarket, il n'est juste qu'à 59 % [73].
9. **Fuite temporelle du LLM** (S3) : aucun backtest de LLM n'est recevable.
10. **Exécution sélective.** En papier, compter les ordres non servis et partiels, sinon l'antisélection
    disparaît des comptes.

---

## S7. Synthèse critique

### Modèles contre prix du marché : le résultat se répète
| Étude | Modèle | Marché | Cote |
|---|---|---|---|
| OpenMarket, BTC 15 min, 355 814 lignes hors échantillon, 43 variables | AUC 0,8377 ; −0,116 unité par trade tenté, net | AUC **0,8405** | [28] N4 |
| Bot BTC 15 min, 533 marchés | Brier 0,1573 ; log-loss 0,4763 | **0,1410 ; 0,4036** | [74] N6 |
| Brownien BTC 15 min, 96 tours | Brier 0,1507 | 0,1521 (non significatif) | [75] N6 |
| Juste valeur BTC 15 min | Brier 0,1379 | 0,1383 (égalité) | [67] N6 |
| Black-Scholes BTC 5 min | Brier 0,1557 | **0,1549** | [76] N6 |
| Polymarket crypto 5 min, toutes stratégies testées | non rentable après frais sans exécution sous la seconde | | [68] N6 |
| Prix terminal, retour à la moyenne 15 min, 1 136 marchés | un peu moins bon | **un peu meilleur** | [4] N6 |

Environ un tiers des portefeuilles actifs sur ces marchés courts gagnent (33,2 % [64] ; 36,8 % avant
frais [77]).

### Stratégies candidates, de la moins mauvaise à la pire
Avantages nets = **[jugement]** à partir des chiffres ci-dessus.

**0. Ne pas trader, enregistrer et simuler.** Net : 0. Construit la seule preuve qui manque : données SOL
depuis le 20 novembre, au vrai prix exécutable. *C'est la recommandation.*

**1. Retour à la moyenne à l'ouverture (« contre la dernière bougie »).**
- Thèse : à 15 min, SOL tend à revenir après un mouvement porté par des ordres agressifs [20].
- Données : bougies 1 min et 15 min closes, volume acheteur/vendeur, prix à battre TWAP, carnet.
- Net plausible : **−1 à +0,6 point**. Latence de 5 à 60 s acceptable seulement tout au début du tour.
- Fragilités : signal peut-être déjà dans le prix (indice : [4]) ; mesuré sur des bougies, pas contre un TWAP
  d'ouverture qui peut absorber une partie du rebond ; dépend du barème Jupiter réel.
- Réfutation : coefficient de l'écart ≤ 0 après 4 000 tours, ou coût complet supérieur à 1,5 c.

**2. Juste valeur TWAP contre le prix, avec veto du LLM.**
- Thèse : le marché s'écarte parfois de la valeur TWAP (volatilité mal estimée, heure creuse, SOL peu suivi).
- Données : flux Chainlink TWAP, σ 1 min saisonnalisée, carnet.
- Net plausible : **−1,5 à +0,5 point**. Latence : moyenne à mauvaise.
- Fragilités : σ faux de 10 % = 2,5 points d'avantage imaginaire ; tous les précédents échouent.
- Réfutation : log-loss du modèle ≥ celle du marché après 2 000 tours.

**3. Favori de fin de tour (2 dernières minutes, TWAP partiellement figée).**
- Thèse : une partie du résultat est déjà acquise, et le biais favori-outsider existe en crypto [57].
- Données : flux TWAP en direct, indispensable.
- Net plausible : **−2 à +1 point** ; une perte à 95 c efface environ 24 à 46 gains selon les frais. Latence : mauvaise.
- Fragilités : preuves contradictoires (S4) ; frais Jupiter à 2 % éliminatoires.
- Réfutation : moins de 96 % de réussite à 95 c (98 % si frais de 2 %) sur 2 740 cas.

**4. Ordres passifs (teneur).**
- Thèse : les teneurs ne paient pas de frais et font mieux que les preneurs [56][58].
- Net plausible : positif en miniature, négatif dès qu'on grossit. **Latence rédhibitoire** : un même auteur
  mesure +1,30 c de mieux que preneur [78], puis conclut qu'un coteur lent perd par antisélection [79].
- Demande des ordres au repos et des annulations rapides ; possible en direct sur Polymarket, non vérifié
  par Jupiter.
- Réfutation : gain par contrat servi ≤ 0 après 1 000 exécutions.

**5. LLM qui lit TradingView et choisit Up ou Down (la demande d'origine).**
- Net plausible : **−1,4 à −2,2 points**, soit le coût pur, plus la surconfiance si la mise suit.
- **À écarter comme décideur.** À garder en témoin à blanc, pour le mesurer.

*Arbitrage de latence Binance → Polymarket : hors de portée (347 ms).*

### Recommandation
**Ne pas trader en réel aujourd'hui.** Ma probabilité qu'une de ces stratégies ait un avantage net d'au moins
1 point, exécutable avec 5 à 60 s de latence sur SOL via Jupiter : **5 à 10 %** **[jugement]**.

Chemin proposé si l'utilisateur veut continuer :
1. **Vérifier** (jours) : le marché SOL 15 min est-il bien listé par Jupiter ? Selon les extraits,
   l'offre native Forecast ne couvre que **BTC et SPCX** [80] ; SOL viendrait de Polymarket (SOL 5 min vu sur
   jup.ag [81] ; SOL 15 min vu sur Polymarket [82]). Et quel est le barème réel ?
2. **Enregistrer** 4 semaines : carnet, TWAP, prix Binance, résultat officiel. Valider la formule (> 99 %).
3. **Papier, hypothèses écrites d'avance** : stratégies 1 et 2, LLM à blanc (veto et Δ), témoins « prix du
   marché » et « sans LLM ». Pas de changement de règle en cours de route.
4. **Porte vers le réel**, toutes conditions réunies : au moins 4 000 tours évalués ; coefficient de l'écart
   positif au seuil sévère ; W ≥ 20 au coût complet, délai réel inclus ; rejoué à 15 s de retard sans
   changer de signe. À 4 000 tours et au seuil sévère, on détecte 3 points, pas moins.
5. **Réel minimal** : mise minimum, perte totale acceptée d'avance, arrêt à −15 %.
6. **Abandon** si après 8 000 tours (83 jours, environ 2,1 points détectables au seuil sévère) rien ne passe. C'est l'issue la plus probable.

---

## 8. Hors périmètre, mais bloquant

- **Légalité.** L'ANJ a ordonné le 16 juillet 2026 le blocage de Polymarket en France et juge ces plateformes
  illégales ; plusieurs pays européens restreignent aussi [83]. Le statut d'un accès par Jupiter n'a pas été
  trouvé. Le pays de l'utilisateur n'est pas connu ici : **à trancher par lui avant tout argent réel**.
- Aucun moyen de contournement n'est à étudier.

## 9. Contradictions et trous

- Fenêtre TWAP des tours de 5 min : 30 s ou 60 s selon les sources ; 60 s pour 15 min, concordant.
- Prix à battre : TWAP à l'ouverture (documentation Polymarket, [4]) ; un article tiers dit que seule la
  clôture a changé.
- Frais Jupiter : 2 × Polymarket ou 2 % du montant.
- Coefficient SOL : 0,01 déduit de « tous les autres marchés crypto » ; SOL n'est pas nommé.
- Favori tardif : +1,90/+2,67 c contre −0,22 c, chez le même éditeur.
- « Effet de bougie » haussier [84] contre retour à la moyenne [20] ; momentum rentable dans une étude
  ancienne à 30 min [84].
- AIA Forecaster : 0,1258/0,1106/0,106 ou 0,108/0,098/0,092 selon la version résumée.
- Up gagne 48,6 % de 7 911 tours BTC (22 sept.-14 déc. 2026) [85] et 47 % de 2 620 tours Kalshi [63] : écart
  de 2,5 à 2,9 écarts-types **[calcul]**, probablement la tendance de la période. Ne pas en faire un signal.
- **Rien trouvé** : calibration SOL 15 min sur plus d'une journée ; σ à 1-15 min sur SOL ; LLM sur tours
  15 min ; décalage BTC→SOL à la seconde.

**À ouvrir en priorité** quand le réseau le permettra : [20] tableau SOL ; [28] ; [4] PR 279 ; [7] ; [33] ; [57]
partie crypto ; [38] ; pages de frais Jupiter et Polymarket.

---

## 10. Sources

Toutes **lues par extraits de moteur de recherche** (voir §0). Consultées le 2026-12-22.

| # | Cote | Source, date | URL |
|---|---|---|---|
| 1 | N1 | Polymarket, Resolution | https://docs.polymarket.com/concepts/resolution |
| 2 | N1 | Polymarket Developers sur X, annonce TWAP, été 2026 | https://x.com/PolymarketDevs/status/2082813706996772881 |
| 3 | N5 | Genfinity, 2026-08-12 | https://genfinity.io/2026/08/12/chainlink-twap-data-streams-polymarket-crypto-markets/ |
| 4 | N6 | zayansalman/polymarket-crypto, PR 279 et 280, 2026 | https://github.com/zayansalman/polymarket-crypto/pull/279 |
| 5 | N5 | PredictionMarketsPicks, règlement Kalshi | https://predictionmarketspicks.com/articles/how-kalshi-settles-bitcoin |
| 6 | N5 | TradoxVPS, citant Polymarket | https://tradoxvps.com/polymarket-twap-settlement/ |
| 7 | N5 | V. Tsybko, BTC 15 min, nov. 2025-juil. 2026 (prix milieux) | https://viktoriatsybko.substack.com/p/does-polymarket-know-which-way-btc |
| 8 | N4 | Dai, Jia, Yu, Settlement Manipulation, 2026-06-30, révisé | https://arxiv.org/abs/2606.31675 |
| 9 | N4 | Forecasting the Volatility of Bitcoin (HAR contre GARCH) | https://centaur.reading.ac.uk/87932/1/R%26R_Forecasting%20the%20Volatility%20of%20Bitcoin_complete.pdf |
| 10 | N4 | Volatilité crypto multi-échelle, 2025 | https://arxiv.org/pdf/2507.22409 |
| 11 | N5 | Mémoire Aalborg, HAR contre réseau | https://projekter.aau.dk/projekter/files/484145663/thesis.pdf |
| 12 | N4 | Garman-Klass contre GARCH, crypto (URL retrouvée par extrait, attribution à confirmer) | https://osuva.uwasa.fi/bitstreams/32b9c1cb-3d0a-46d5-8223-07e0f9be8f40/download |
| 13 | N4 | Rogers-Satchell sur 5 cryptos (attribution à confirmer) | https://www.preprints.org/manuscript/202602.0560/v1 |
| 14 | N4 | Multifractalité et volatilité Bitcoin, 2025 | https://arxiv.org/pdf/2511.03314 |
| 15 | N4 | Comparaison de 400 mesures réalisées, actions (attribution à confirmer) | https://ora.ox.ac.uk/objects/uuid:4a291238-52f0-44d2-9002-9047482df6e8 |
| 16 | N4 | Hansen, Kim, Kimbrough, J. Fin. Econometrics 2024 | https://arxiv.org/abs/2109.12142 |
| 17 | N4 | Composantes récurrentes haute fréquence, 2023 | https://arxiv.org/pdf/2306.17095 |
| 18 | N6 | waelsabri11, intraday-volatility-research | https://github.com/waelsabri11/intraday-volatility-research |
| 19 | N4 | Volatility-Aware Extreme Event Detection, 2026-07 | https://arxiv.org/html/2607.17555 |
| 20 | N4 | Kitron, Wengrowicz, Short-horizon mean reversion, 2026-08-22 | https://arxiv.org/abs/2608.21888 |
| 21 | N6 | jjakimoto, critique, issue 1451 | https://github.com/jjakimoto/research-issues/issues/1451 |
| 22 | N4 | Kim, Hansen, Quarter-Hour Effect, 2026-07 ; chiffres 56,6 % et 0,51 pb par la presse | https://arxiv.org/abs/2607.09426 ; https://cryptoslate.com/the-invisible-opening-bell-inside-cryptos-endless-trading-day/ |
| 23 | N4 | Explainable Patterns in Crypto Microstructure, 2026-01 | https://arxiv.org/abs/2602.00776 |
| 24 | N4 | Physique statistique et marchés, 2023 | https://arxiv.org/pdf/2308.14235 |
| 25 | N4 | MDPI, perpétuels DeFi, 2026 | https://www.mdpi.com/2227-7072/14/7/178 |
| 26 | N4 | Long, thèse Southampton, 2025 | https://eprints.soton.ac.uk/504578/ |
| 27 | N5 | PredictionMarketsPicks, suivi Polymarket US BTC | https://predictionmarketspicks.com/polymarket-us/15-minute-markets/bitcoin |
| 28 | N4 | Young, OpenMarket, 2026-07-28 ; −0,116 par résumé tiers | https://arxiv.org/abs/2607.26245 ; https://github.com/zayansalman/polymarket-crypto/issues/257 |
| 29 | N5 | HackerNoon, disjoncteur de teneur de marché | https://hackernoon.com/designing-a-market-maker-circuit-breaker-for-toxic-order-flow |
| 30 | N4 | Hudson, Urquhart, 15 000 règles, Annals of OR 2019 | https://link.springer.com/article/10.1007/s10479-019-03357-1 |
| 31 | N5 | TurbineFi, 4 904 puis 5 732 backtests, 2026 (vendeur) | https://www.turbinefi.com/blog/5000-strategy-backtest-kalshi-btc-15m ; https://www.turbinefi.com/blog/5732-backtests-kalshi-bitcoin-15-minute-bots-2026 |
| 32 | N4 | MDPI Forecasting, AUC ≈ 0,60 (attribution à confirmer) | https://www.mdpi.com/2571-9394/8/3/40 |
| 33 | N6 | RabbitGo777, une journée de marchés 5 et 15 min | https://github.com/RabbitGo777/polymarket-mcp-day |
| 34 | N1 | Polymarket, Fees | https://docs.polymarket.com/trading/fees |
| 35 | N1 | Polymarket, changements de novembre 2026 | https://docs.polymarket.com/programs/fee-and-rebate-changes-november-2026 |
| 36 | N1 | Jupiter, FAQ Predict | https://docs.jup.ag/user-docs/trade/predict/faq |
| 37 | N1 | Jupiter, centre d'aide, Fees | https://support.jup.ag/hc/en-us/articles/18735045234588-Fees |
| 38 | N4 | Zemani, Frontier LLMs Add Almost No Information, SSRN 2026-06-14 | https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6944258 |
| 39 | N4 | Zhang et al., Prediction Arena, 2026-04 | https://arxiv.org/abs/2604.07355 |
| 40 | N4 | PolyBench, 2026-04-03 | https://arxiv.org/abs/2604.14199 |
| 41 | N5 | Alpha Arena saison 1, nov. 2025 | https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/ |
| 42 | N4 | LiveTradeBench, 2025-11-05 | https://arxiv.org/abs/2511.03628 |
| 43 | N4 | StockBench, 2025-10 | https://arxiv.org/abs/2510.02209 |
| 44 | N4 | FINSABER, 2025-05, révisé 2026-02 | https://arxiv.org/abs/2505.07078 |
| 45 | N4 | Tan et al., NeurIPS 2024 | https://arxiv.org/abs/2406.16964 |
| 46 | N4 | AlphaForgeBench, 2026-02-10 | https://arxiv.org/abs/2602.18481 |
| 47 | N1 | Microsoft Learn, Reproducible output (préversion) | https://learn.microsoft.com/en-us/azure/foundry-classic/openai/how-to/reproducible-output |
| 48 | N4 | Nel, KalshiBench, 2025-12-17 | https://arxiv.org/abs/2512.16030 |
| 49 | N4 | Calibrated Enough to Know, 2026-08 | https://arxiv.org/pdf/2608.27167 |
| 50 | N4 | AIA Forecaster, 2025-11 | https://arxiv.org/abs/2511.07678 |
| 51 | N4 | LLM nowcasting crypto, FinTech (MDPI) 2025 | https://doi.org/10.3390/fintech4040053 |
| 52 | N5 | Forecasting Research Institute, 2026 | https://forecastingresearch.substack.com/p/ai-models-have-likely-reached-parity |
| 53 | N4 | Paleka et al., Pitfalls, 2025-05-31 | https://arxiv.org/abs/2506.00723 |
| 54 | N4 | Recherche filtrée par date, 2026-02 | https://arxiv.org/pdf/2602.00758 |
| 55 | N6 | Ablation prix visible ou caché, PR 23 | https://github.com/KLGR123/arb/pull/23 |
| 56 | N4 | Bürgi, Deng, Whelan, Makers and Takers, 2025-2026 | https://www.ucd.ie/economics/t4media/WP2025_19.pdf |
| 57 | N4 | Cardozo, Rivero-Wildemauwe, 2026-09-11 | https://arxiv.org/abs/2609.12878 |
| 58 | N4 | Kampakis, Sun, Firoozye, 766 M de trades, 2026-12 | https://arxiv.org/abs/2612.15568 |
| 59 | N5 | PredictionMarketsPicks, règle 12:30, oct. 2026 | https://predictionmarketspicks.com/articles/kalshi-bitcoin-15-minute-last-60-seconds |
| 60 | N5 | PredictionMarketsPicks, bots et frais | https://predictionmarketspicks.com/articles/kalshi-15-minute-bots-fee-math |
| 61 | N5 | Bot for Kalshi, 2026-06-09 au 08-15 | https://www.botforkalshi.com/blog/kalshi-15-minute-bitcoin-markets |
| 62 | N5 | DegenHedge, oct. 2026 | https://degenhedge.com/kalshi-btc-15-minute-strategy/ |
| 63 | N5 | DeFi Rate, suivi BTC 15 min, nov.-déc. 2026 | https://defirate.com/odds/15-minute-bitcoin/ |
| 64 | N5 | 0xinsider (vendeur) | https://0xinsider.com/research/15-minute-prediction-markets |
| 65 | N4 | Baker, McHale, Decision Analysis 2013 | https://pubsonline.informs.org/doi/10.1287/deca.2013.0271 |
| 66 | N4 | Choe, Ramdas, Comparing Sequential Forecasters | https://arxiv.org/abs/2110.00115 |
| 67 | N6 | nvolpe2007-cell, PR 144 | https://github.com/nvolpe2007-cell/crypto-bot/pull/144 |
| 68 | N6 | madhur-guptaa, polymarket-5m-research | https://github.com/madhur-guptaa/polymarket-5m-research |
| 69 | N5 | Protos, fin du délai de 500 ms, févr. 2026 | https://protos.com/polymarket-ends-trading-loophole-for-bitcoin-quants/ |
| 70 | N5 | Finance Magnates, moteur Nex, 2026-12-14 | https://www.financemagnates.com/fintech/polymarket-cuts-order-latency-from-14-seconds-to-68ms-with-new-nex-exchange-engine/ |
| 71 | N4 | Bailey, López de Prado, 2014 | https://papers.ssrn.com/abstract=2460551 ; https://papers.ssrn.com/abstract=2326253 |
| 72 | N6 | charanchivukula, résultat négatif assumé (marchés 1 h) | https://github.com/charanchivukula/polymarket-trading-infra |
| 73 | N4 | Dubach, carnet Polymarket, 2026-04-27 | https://arxiv.org/abs/2604.24366 |
| 74 | N6 | AryanJ-NYC, issue 17 et PR 23 | https://github.com/AryanJ-NYC/Polymarket-BTC-15-Minute-Trading-Bot/issues/17 |
| 75 | N6 | rehashmilw0rm, Polybot | https://github.com/rehashmilw0rm/Testing |
| 76 | N6 | AmarRSehgal, N(d2) sur 5 min | https://github.com/AmarRSehgal/polymarket-btc-options |
| 77 | N5 | Telonex, 46 945 portefeuilles, 2 688 marchés | https://telonex.io/research/top-crypto-traders-polymarket-15m |
| 78 | N6 | zayansalman, PR 264 | https://github.com/zayansalman/polymarket-crypto/pull/264 |
| 79 | N6 | zayansalman, README du dépôt | https://github.com/zayansalman/polymarket-crypto |
| 80 | N1 | Jupiter Developers, Prediction | https://developers.jup.ag/docs/prediction |
| 81 | N0 par extrait | jup.ag, SOL 5 min, 2026-10-02 | https://jup.ag/prediction/POLY-1113313 |
| 82 | N0 par extrait | Polymarket, SOL 15 min, tour du 2026-12-10 19:15 UTC | https://polymarket.com/event/sol-updown-15m-1796930100 |
| 83 | N1 | ANJ, blocage de Polymarket, 2026-07 | https://anj.fr/promotion-illegal-gambling-services-blocking-polymarket-website |
| 84 | N4 | Shanaev et al., Turn-of-the-candle, Heliyon 2023 (cite Shen et al.) | https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10015199/ |
| 85 | N5 | Predictioncircle ou PredictionMarketsPicks, registre BTC (attribution à confirmer) | https://predictioncircle.com/bitcoin-up-or-down |
