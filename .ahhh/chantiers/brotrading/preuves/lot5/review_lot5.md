# Relecture indépendante du lot 5 (Kalshi)

**Verdict : conforme avec réserves.**

Aucun bloquant. Le code suit D-026, D-028 et O-109 presque à la lettre, et les conversions sensibles sont justes et tenues par les oracles : côté du carnet, prix NON = 1 − q, fills NON, signature, hôtes, refus « un seul à la fois ». En revanche, cinq majeurs touchent R-001 (argent réel). Quatre d'entre eux sont démontrés par une course contre la doublure. Il faut les corriger avant tout `environment: production`. Pour la démo, l'adaptateur est utilisable en l'état.

## Périmètre et méthode

- Commit relu : `2273dfb`. Code de `dc24f17`, oracles de `eeb9213`.
- Empreintes sha256 des trois fichiers gelés : identiques à `FEATURES.json`. Aucun changement des tests depuis `eeb9213`.
- Copie de travail : `scratchpad/review-lot5/copy`, avec un lien vers `.venv`. `PYTHONPATH` pointe sur la copie, et l'import vérifié est bien celui de la copie, dans les sous-processus aussi : les mutants y sont tués.
- Rien n'a été écrit dans `/home/user/BroTrading`. Seules des commandes git en lecture ont été lancées. Entre-temps, le dépôt a avancé (HEAD `af79b8e`, fichiers indexés par d'autres travaux), donc les numéros de ligne ci-dessous renvoient à `2273dfb`.
- Les courses pytest ont été lancées une à une, sans aucun appel réseau.
- Tests de relecture, hors oracles : `review-lot5/copy/tests/review/test_review_lot5.py`, avec la doublure `review_double.py`. Celle-ci est une sous-classe de la doublure gelée, qui n'est pas modifiée.
- Mutants : `review-lot5/mutate.py`, résultats dans `review-lot5/mutants.jsonl`.

## Bloquants

Aucun.

## Majeurs

### M1. Une issue ambiguë est conclue « rien n'a été créé » au bout de 2,5 s : deux ordres pour une intention (démontré, R4)

- **Où** :
  - `venues/kalshi/execution.py:555-578`. `_resolve` rend None dès deux lectures « absent », à +1 s puis +2,5 s.
  - `execution.py:523-527`. Rejet net, et trace effacée.
  - `venues/kalshi/http.py:230-232`. `orders_for` lit `limit=200`, sans `min_ts` ni `cursor`.
- **Scénario démontré (R4)** :
  - Le `POST` part en délai dépassé (ReadTimeout).
  - Kalshi crée l'ordre 4 s plus tard.
  - L'adaptateur rejette l'ordre à +2,5 s (« ordre absent de Kalshi après une issue ambiguë : rien n'a été créé »), sans kill switch, et efface la trace.
  - La stratégie relance, et le second ordre est rempli.
  - L'ordre tardif `ord-0002` est exécuté lui aussi. Kalshi tient 20 contrats, le registre en compte 10.
- **En vrai** :
  - Le délai client est de 15 s : un serveur encore occupé à ce moment peut créer l'ordre plus tard.
  - Un 502 ou un 504 de la passerelle peut arriver pendant que le moteur traite l'ordre.
  - La lecture limitée à 200 ordres sans curseur rate l'ordre si Kalshi trie du plus ancien au plus récent. L'ordre de tri n'est pas attesté par la fiche.
- **Contrat** : le code applique D-026 (« absent de deux lectures réussies, il est rejeté »). C'est D-026 qui s'écarte de D-024 (« après un premier envoi ambigu, seul un succès conclut »). Il faut trancher par une décision. Corriger change l'oracle IT-20 `[timeout_lost]` / `[500_lost]`, qu'il faudra regeler (D-016).
- **Correction proposée** :
  - « Rien n'est parti » (ConnectError, ConnectTimeout, signature impossible) : rejet net immédiat.
  - « A pu partir » (ReadTimeout, erreur de protocole, 5xx, 2xx illisible) :
    - chercher par `client_order_id` avec `min_ts` = heure du POST − 60 s ;
    - garder le créneau occupé et la trace sur une fenêtre plus longue que le délai HTTP (au moins 30 s) ;
    - si l'ordre reste absent à la fin, statut inconnu (kill switch), conforme à D-024. À défaut, rejet avec une veille du `client_order_id` qui pose le kill switch s'il apparaît plus tard.

### M2. 409 `duplicate_client_order_id` et 404 rejetés net : un ordre existant passe pour un rejet (démontré, R3)

- **Où** : `execution.py:77` (`CERTAIN_REFUSALS` contient 404 et 409) et `execution.py:551-552`.
- **Source** : la fiche API dit l'inverse (§6.2) : « `duplicate_client_order_id`, `not_found` … issue **ambiguë** : l'ordre a pu partir ». Elle note aussi (§6.4) qu'« une couche réseau inférieure peut rejouer la même requête signée ».
- **Scénario démontré (R3)** :
  - La requête est rejouée en amont : la première copie crée l'ordre, qui est rempli de 10 contrats.
  - La réponse vue par le bot est le 409 de la seconde copie.
  - Le bot affiche `REJETE 0 ordre refusé par Kalshi (HTTP 409 : duplicate_client_order_id …)`, sans kill switch. Le registre finit à 0 alors que Kalshi tient 10 contrats.
- **Correction proposée** : traiter 409 et 404 comme une issue à résoudre. Kalshi a traité la requête, donc la lecture qui suit est fiable : trouvé = ordre suivi ; absent de deux lectures = rejet net. Garder « HTTP 409 » dans le message : IT-20 `[409]` reste alors vert, puisque la doublure ne crée rien sur 409.

### M3. Liquidation Kalshi : un IOC non exécuté sur une position fait abandonner les autres (démontré, R2)

- **Où** :
  - `strategies/base.py:756-818` : `_bro_flatten_step` et `_bro_flatten_failed`, avec `FLATTEN_MAX_FAILURES = 3` (`:74`). Plusieurs tours de liquidation partent dans la même seconde : `_bro_apply_kill` → `_bro_start_flatten` (`:745`, `:754`), puis `_bro_poll_kill` (`:734-735`).
  - Côté adaptateur, `execution.py:354-356` rejette net tout ordre arrivé pendant un envoi.
- **Scénario démontré (R2)** :
  - Deux positions Kalshi, `KXBTCD…-YES` et `KXDEMO…-YES`, sous `kill --flatten`.
  - La première n'a pas de contrepartie : son IOC est annulé sans fill, puis renvoyé chaque seconde.
  - La seconde, liquide, prend trois rejets « un ordre Kalshi est déjà en cours d'envoi » en moins d'une seconde. Le bot écrit `CRITICAL liquidation impossible sur KXDEMO…-YES … position 10.0 à solder à la main`.
  - Aucune vente n'a été tentée sur la seconde. Avec deux positions liquides, la liquidation réussit (R2b).
- **Lien avec D-027 M1** : le correctif prévu (« rejet occupé non compté, pas de tranche si la plateforme a un ordre en vol ») évite l'abandon, mais affame la seconde position, puisque la première est retentée en tête à chaque tour.
- **Correction proposée** :
  - Ne pas compter un rejet « occupé ».
  - Envoyer au plus une tranche par plateforme et par tour, en tournant d'un instrument à l'autre.
  - Compter un IOC de liquidation annulé sans fill comme un échec de l'instrument, pour libérer le créneau après trois essais (CRITICAL).

### M4. Le registre local s'écarte de Kalshi sans alerte, et la règle « position longue » s'appuie sur ce registre (démontré en partie, R5)

- **Où** :
  - `execution.py:285-297`. `_disconnect` n'annule ni ne relit les ordres suivis.
  - `execution.py:198-236`. Au démarrage, positions et ordres au repos sont journalisés sans comparaison au registre.
  - `strategies/base.py:567-576`. `held` vient de `_bro_pnl`.
- **Démontré (R5)** :
  - Un GTC au repos reste chez Kalshi à l'arrêt.
  - Aucun message BroTrading ne le signale. Seul un avertissement de Nautilus, en anglais, apparaît : « Residual LimitOrder … status=ACCEPTED ».
  - À la course suivante, il est signalé comme « passé hors de cette session, BroTrading n'y touche pas » (`execution.py:229-230`), ce qui est faux.
- **Chaîne en argent réel (raisonnée)** :
  1. Le GTC « acheter 5 OUI » est rempli pendant l'arrêt : Kalshi tient +5 OUI, le registre 0.
  2. La stratégie achète 5 NON, ce que la règle permet puisque le côté opposé vaut 0 au registre. Chez Kalshi, cet achat ferme le OUI.
  3. Plus tard, « vendre 5 NON » (`bid`) ouvre 5 OUI que personne ne suit.
  - Même effet si un fill arrive entre le POST et le premier `_sync`, au moment d'un arrêt.
  - Sous kill switch, l'adaptateur laisse passer toute vente (`execution.py:421`) sans connaître la position Kalshi. Or `reduce_only` n'existe qu'en IOC. Pour Kalshi, la prémisse de D-024 (« une vente ne peut que réduire une position tenue ») n'est donc vraie que si le registre est juste.
- **Correction proposée** :
  - (a) À l'arrêt, annuler les GTC du bot avec confirmation par lecture, sinon WARN en français listant leurs `client_order_id`.
  - (b) À l'arrêt, faire un dernier `_sync` borné des ordres suivis.
  - (c) Au démarrage, comparer `position_fp` de chaque marché déclaré au registre du mode. En cas d'écart : CRITICAL et refus des ordres sur ce marché, sur le modèle de la trace.
  - (d) Relire les positions avec le solde (60 s) et refuser une vente GTC qui dépasse la position Kalshi.

### M5. Les oracles laissent passer 13 mutants sur 36, dont 7 sur des chemins d'argent

Le détail est dans la table ci-dessous. Voici les trous qui comptent, avec le cas à ajouter (oracle gelé d'abord, D-016) :

- **M13** (`client_order_id` non comparé à la résolution) : envoi ambigu quand un ordre antérieur existe déjà sur le même ticker.
- **M14** (annulation déclarée faite sans confirmation) : `cancels: ["500"]` sur un GTC au repos. Attendus : pas d'`ANNULE`, un `cancel_rejected`, puis l'annulation réussie au second essai. Le cas est prévu par la doublure, mais jamais utilisé.
- **M20** (trace ignorée au démarrage) : redémarrage avec `inflight/kalshi.json`. Le test de relecture R7 le couvre.
- **M21** (ordres permis après un statut inconnu) : une **vente** après un statut inconnu doit être refusée (D-024).
- **M24 et M25** (ordres en vol ignorés par la règle « position longue ») : deux ventes GTC qui dépassent la position tenue, et un achat du côté opposé pendant un GTC en vol.
- **M26** (ordre clos avant ses fills) : fills listés en retard après `canceled`.
- **M07** : fills en double dont la somme doublée dépasse la quantité de l'ordre. Le dédoublonnage par `trade_id` de Nautilus masque le défaut côté stratégie, mais le compteur interne `filled` gonflé clôt l'ordre trop tôt, et les fills suivants sont perdus.
- **M32** (annulation pendant l'envoi oubliée) : le test de relecture R1 le couvre.
- **M30** (signatures journalisées) : `_sane` doit refuser toute valeur `KALSHI-ACCESS-SIGNATURE` dans la sortie et dans le journal (voir mineur m5).

## Mineurs

| # | Où (`2273dfb`) | Constat | Proposition |
|---|---|---|---|
| m1 | `execution.py:492-505`, `http.py:109` | Kill switch et arrêt sont relus **avant** l'attente du limiteur. Après un 429, la pause va jusqu'à 120 s (`RETRY_AFTER_MAX`). Un achat décidé avant le kill part donc après lui. Inversement, un arrêt pendant cette attente donne un faux « statut inconnu », avec kill switch, alors que rien n'est parti. | Contrôle juste après `_limiter.wait()` (garde passée à `once`) ; `_inflight` posé seulement à ce moment-là. |
| m2 | `execution.py:548-550` | L'accusé de création n'est pas comparé au `client_order_id` envoyé, alors que Nautilus le fait (fiche §4.1). Si l'accusé porte l'identifiant d'un autre ordre, ce sont les fills de cet autre ordre qui sont suivis. | Accusé dont le `client_order_id` diffère : issue ambiguë, résolue par lecture. |
| m3 | `execution.py:198-226`, `:257-263` | Si la lecture des positions ou des ordres au repos échoue au démarrage, les ordres restent permis. D-026 dit « lecture impossible au démarrage : aucun ordre », et D-028 ne revient pas sur ce point. | Exiger les deux lectures, ou assumer l'écart dans une décision. |
| m4 | `execution.py:679-715`, `:691-695` | `_cancel_order` et `_cancel_all_orders` attendent jusqu'à trois requêtes de 15 s chacune dans le gestionnaire de commande, contre l'esprit d'O-109. `_cancel_all_orders` ignore l'ordre en vol. C'est sans effet aujourd'hui, car Nautilus 2 découpe l'annulation en annulations unitaires (R1 vert), mais c'est fragile. | Annulation dans une tâche ; `_cancel_wanted` aussi pour `_cancel_all_orders`. |
| m5 | `http.py:106-111` (secrets) | Aucun oracle ne vérifie que la **signature** reste hors des journaux. Mutant M30, vérifié : avec les en-têtes en DEBUG, l'identifiant est masqué (`***`) mais la signature apparaît en clair dans `brotrading.log`, et les oracles restent verts. Le corps n'étant pas signé, une signature fuitée permet de rejouer n'importe quel corps sur le même chemin pendant la fenêtre d'horodatage. | Assertion dans `_sane` ; la doublure note les signatures reçues. |
| m6 | `execution.py:410-412`, `:155-163` | `int(market["exchange_index"])` peut lever `ValueError` hors de `KalshiError`, et la connexion échoue alors. | `dec()`, puis refus clair. |
| m7 | `execution.py:229-230` | Le texte « passé hors de cette session, BroTrading n'y touche pas » est faux pour un ordre posé par le bot à la course précédente (voir M4). | Reconnaître le préfixe de `client_order_id` du bot. |
| m8 | `execution.py:335`, `:615-620` | Chaque rejet est journalisé deux fois (WARN de l'adaptateur et WARN de la stratégie). Un IOC non exécuté est journalisé « annulé ». | Adaptateur en INFO ; message « non exécuté (IOC) ». |
| m9 | `lots/LOT-5.md:24` | Le critère 7, « une réponse inconnue est un rejet explicite », contredit D-024 et D-026. | Corriger le contrat de lot. |
| m10 | `rules.py:137-144`, `instruments.py:31-43` | Deux analyseurs d'identifiant d'instrument, à tenir d'accord. | Réutiliser `instruments.parse`. |
| m11 | `execution.py:666` | Les frais sont arrondis au centime supérieur à chaque fill, donc surestimés sur les petits fills partiels (sens prudent). | Garder la précision de `fee_cost` (4 décimales). |
| m12 | `execution.py:416-417`, `:727` | Après un statut inconnu, `brotrading unkill` ne rouvre pas Kalshi avant un redémarrage, et le message ne le dit pas. | Ajouter « puis redémarrez » au CRITICAL. |

## Réponses aux questions du brief

### 1. Conformité

| Règle | État | Écart |
|---|---|---|
| D-026 instruments, correspondance, cotations | conforme | — |
| D-026 position longue | conforme (stratégie) | Ordres en vol non testés (M24, M25) ; registre seul (M4) |
| D-026 `take` IOC, `reduce_only`, `limit` GTC | conforme | — |
| D-026 hôtes, clés, signature (`/portfolio/*` seul) | conforme | — |
| D-026 envoi (tâche, un à la fois, POST unique) | conforme | Refus certains 404 et 409 contraires à la fiche (M2) |
| D-026 issue ambiguë | conforme à la lettre | Contraire à D-024 (M1) |
| D-026 suivi, annulation confirmée par lecture | conforme | Oracle d'annulation faible (M14) |
| D-026 compte au démarrage | écart | m3 |
| D-028 (contrôles avant acceptation, journal, NON tiré du OUI, `cancel_order`, délais) | conforme | — |
| D-024 un ordre à la fois, trace avant envoi, trace au démarrage, ventes sous kill, CRITICAL | conforme | Trace au démarrage non testée (M20) ; abandon de liquidation (M3) ; kill relu avant le limiteur (m1) |
| D-024 « jamais de rejet net après l'envoi » | **écart** | M1, M2 |
| O-109 `_submit_order` sans attente | conforme (M17 tué) | Annulations (m4) |

### 2. R-001, chemins trouvés

- **Deux ordres pour une intention** :
  - M1, démontré (R4) ;
  - M2, démontré (R3) : le registre ignore l'ordre, la stratégie peut relancer.
- **Ordre après arrêt ou kill** :
  - arrêt : aucun chemin trouvé (`_stopping` est relu avant la trace ; arrêt pendant l'envoi = statut inconnu, M19 tué) ;
  - kill : m1, pendant une pause du limiteur.
- **Statut inconnu pris pour un rejet** : M2 (409, 404), et M1.
- **Vente au-delà de la position** : M4 (registre décalé, vente GTC sans `reduce_only`, aucune garde côté adaptateur, sous kill comme hors kill).
- **Fill compté deux fois ou perdu** :
  - deux fois : aucun chemin trouvé (`fill_id` dans le code, et `trade_id` dans Nautilus) ;
  - perdu : M4 (GTC laissé au repos, arrêt avant le premier `_sync`).
- **Prix NON** : aucun défaut. `book_side`, `yes_price`, fills NON, cotation NON, miroir D-028 et grille sur le prix OUI sont vérifiés (M01, M02, M23 et M27 tués).
- **Annulation déclarée faite sans l'être** : aucun défaut dans le code (relecture de l'état) ; trou d'oracle (M14).

### 3. Secrets

Aucune fuite trouvée. Points vérifiés :

- `repr` et `str` de `KalshiSigner`, `KalshiHttp` et du client d'exécution ;
- messages de `KalshiKeyError` (sans détail de cryptography) ;
- erreurs de `private_key_pem` (chemin seul, type d'exception seul) ;
- PEM collé dans le YAML : refusé par `_find_secrets` (motif BEGIN … PRIVATE KEY) ;
- identifiant masqué par `node._load_secrets` (`KNOWN_SECRETS`), PEM masqué ligne à ligne par `_register` en live ;
- fabriques sans secret dans la config Nautilus ;
- `markets kalshi` sans clé, sortie masquée.

Seul trou : m5, la signature n'est vérifiée par aucun oracle.

### 4. Discrimination des oracles

Voir la table des mutants : 23 tués et 13 survivants sur 36. Deux survivants, M20 et M32, sont tués par les tests de relecture R7 et R1.

### 5. Papier ≠ live : différences non dites à l'utilisateur

Ces écarts figurent seulement dans la docstring de `venues/kalshi/__init__.py:3-5`. Ni journal de démarrage, ni README, ni `markets kalshi` ne les signalent.

1. **Frais** : nuls en papier (`__init__.py:152`) ; R6 montre « frais 0.00 USD ». En live, le barème taker vaut environ ⌈0,07 × C × P × (1 − P)⌉, soit jusqu'à 1,75 ¢ par contrat à 0,50. Une stratégie à 1 ou 2 ¢ de marge semble gagnante en papier.
2. **Grille** : en papier, un prix hors grille (0,445) est rempli (R6). En live, il est refusé.
3. **Statut du marché** (fermé, inactif) : non contrôlé en papier.
4. **Un ordre à la fois** : le papier accepte une rafale, le live en rejette tout sauf un. La liquidation de M3 réussit donc en papier et échoue en live.
5. **Données** : le papier lit la **production**, le live par défaut la **démo**. Prix et liquidité diffèrent entre ce qui a été testé et ce qui est joué (dit dans D-026, mais pas à l'utilisateur).
6. **Profondeur** : seul le meilleur niveau est publié (taille comprise). Un ordre plus gros que ce niveau ne peut pas être simulé comme Kalshi le remplirait (fill partiel IOC).
7. **Netting** : en papier, OUI et NON sont deux instruments indépendants. Chez Kalshi, la position est nette. Le comportement ne coïncide que tant que le registre est juste (M4).
8. **Règlement** : non simulé. Une position papier sur un marché réglé reste ouverte, avec une marque figée.

### 6. Mineurs (lisibilité, français, erreurs)

Voir le tableau des mineurs. Les messages BroTrading sont en français ; seuls les avertissements de Nautilus (« Residual … ») sont en anglais.

## Table des mutants (code seulement, oracles gelés inchangés)

`-x -k <motif>`, une course à la fois. « IT12 » et « IT20 » désignent les fichiers d'oracles.

| Id | Mutant | Tests (`-k`) | Résultat |
|---|---|---|---|
| M01 | `book_side` inversé | IT20 `test_take_on_yes` | tué |
| M02 | NON envoyé sans 1 − q | IT20 `test_take_on_yes` | tué |
| M03 | contrôle de grille retiré | IT20 `off_grid` | tué |
| M04 | grille vérifiée sur le prix NON au lieu du prix OUI | IT20 `off_grid` | **survivant** (grille symétrique ; inoffensif tant que les grilles le sont) |
| M05 | contrôles marché et grille déplacés après l'acceptation, dans la tâche | IT20 `off_grid or closed_market` | tué |
| M05b | acceptation avant `_prepare` (synchrone) | IT20 `off_grid or closed_market` | tué |
| M06 | POST renvoyé sur 5xx | IT20 `500_found or 500_lost` | tué |
| M07 | pas de dédoublonnage `fill_id` | IT20 `duplicated_fills` | **survivant** (Nautilus écarte le `trade_id` en double) |
| M08 | signature avec la query | IT12 `signature_covers` | tué |
| M09 | `/portfolio` non signé | IT12 `signs_only_portfolio` | tué |
| M09b | signature sans le préfixe `/trade-api/v2` | IT12 `signs_only_portfolio` | tué |
| M10 | HTTP 500 classé refus certain¹ | IT20 `500_found` | tué |
| M11 | une seule lecture « absent » suffit | IT20 `timeout_lost or 500_lost` | tué |
| M12 | issue irrésolue = rejet net, sans kill | IT20 `unresolvable` | tué |
| M13 | résolution sans comparer le `client_order_id` | IT20 `ambiguous` (5 cas) | **survivant** |
| M14 | annulation déclarée faite sans confirmation | IT20 `limit_rests or kill_switch` | **survivant** |
| M15 | achats permis sous kill dans l'adaptateur | IT20 `kill_switch` | **survivant** (le RiskGuard de la stratégie refuse ; chemin direct O-074 non couvert) |
| M16 | ventes refusées sous kill | IT20 `kill_switch` | tué |
| M17 | `_submit_order` attend le POST (O-109) | IT20 `slow_post or stop_during` | tué |
| M18 | pas de refus « un seul à la fois » | IT20 `slow_post` | tué |
| M19 | arrêt pendant l'envoi = rejet (deux chemins) | IT20 `stop_during` | tué |
| M19b | `_disconnect` ne pose plus le statut inconnu (chemin de la tâche gardé) | IT20 `stop_during` | survivant (redondance voulue, inoffensif) |
| M20 | trace `inflight` ignorée au démarrage | IT20 `stop_during or unresolvable` | **survivant** ; tué par R7 |
| M21 | `_halted` ignoré : ordres permis après un statut inconnu | IT20 `unresolvable or stop_during` | **survivant** |
| M22 | `reduce_only` absent des ventes IOC | IT20 `test_take_on_yes or with_flatten` | tué |
| M23 | fill NON au prix OUI | IT20 `test_take_on_yes` | tué |
| M24 | « tenu » sans les ventes en vol | IT20 `opposite_side_and_oversell` | **survivant** |
| M25 | côté opposé sans les achats en vol | IT20 `opposite_side_and_oversell` | **survivant** |
| M26 | ordre clos avant que tous ses fills soient listés | IT20 `test_take_on_yes or limit_rests or duplicated_fills` | **survivant** |
| M27 | carnet : premier niveau au lieu du meilleur | IT12 `paper_quotes` | tué |
| M28 | côté vide du carnet pris pour 0 ou 1 | IT12 `empty_book_side` | tué |
| M29 | papier lu sur l'hôte de démo | IT12 `paper_quotes` | tué |
| M30 | en-têtes signés journalisés en DEBUG | IT12 et IT20 `signs_only_portfolio or test_take_on_yes` | **survivant** (signature en clair dans le journal, vérifié) |
| M31 | identifiant de clé dans `repr(KalshiSigner)` | IT12 `signature_covers` | tué |
| M32 | annulation demandée pendant l'envoi oubliée | IT20 `kill_switch or limit_rests` | **survivant** ; tué par R1 |
| M33 | statut du marché non vérifié | IT20 `closed_market` | tué |

¹ La première écriture de M10 (500 ajouté à `CERTAIN_REFUSALS`) était équivalente au code, car `_classify` teste `>= 500` avant l'ensemble. Elle a été réécrite (`status == 500` → « definitive ») et rejouée.

## Tests de relecture

Fichier : `review-lot5/copy/tests/review/test_review_lot5.py`. Chaque test affirme le comportement voulu : un échec confirme le défaut.

| Test | Résultat | Constat |
|---|---|---|
| R1 kill pendant le POST lent d'un GTC | vert | Pas de défaut : Nautilus découpe l'annulation, `_cancel_wanted` la reprend. Tue M32. |
| R2 liquidation, première position sans contrepartie | **rouge** | M3 |
| R2b liquidation, deux positions liquides | vert | Contrôle |
| R3 409 `duplicate_client_order_id` sur un ordre créé | **rouge** | M2 |
| R4 ordre visible 4 s après un délai dépassé | **rouge** | M1 |
| R5 GTC au repos à l'arrêt | **rouge** | M4 |
| R6 papier, prix hors grille | **rouge** | Papier ≠ live (rempli, frais 0) |
| R7 trace au démarrage | vert | Le chemin D-024 fonctionne ; tue M20 |

## Ce que je n'ai pas pu vérifier

- **Comportement réel de Kalshi**, sans réseau :
  - sens du 409 et du 404 sur `POST /portfolio/events/orders` ;
  - délai de visibilité d'un ordre dans `/portfolio/orders` et ordre de tri de cette liste ;
  - `remaining_count` d'un IOC non exécuté ;
  - tolérance du sel PSS ;
  - forme réelle du 429.
- **Nautilus 2.0**, côté Rust :
  - sérialisation des commandes d'annulation (m4, raisonné) ;
  - transition Accepted → Rejected (observée, elle fonctionne).
- **Chaîne complète de M4** (fill pendant l'arrêt, puis redémarrage) : non jouée de bout en bout, car la doublure ne garde pas son état d'un processus à l'autre. R5 en montre la première moitié.
- **m1** (pause du limiteur) : raisonné, non joué.
- **Suites IT-12 et IT-20 complètes sur le code non muté** : non rejouées en entier (8 min, consigne). Seuls 6 cas ont été rejoués comme référence, et les autres cas n'ont tourné que sous mutants.
- **Windows** : non vérifié.
