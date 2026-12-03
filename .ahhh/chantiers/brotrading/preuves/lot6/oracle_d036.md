# Oracles de D-036 : rapport de l'écrivain

Brief : `.ahhh/chantiers/brotrading/preuves/lot6/brief_oracle_d036.md`. Branche `claude/loving-einstein-ag5cc1`
(HEAD `2cf9cc3` à la course rouge ; `src/` identique à `0a9af0e`). Rien n'est commité ; aucun fichier existant
n'est modifié. Aucun appel réseau réel.

## 1. Livrables

| Fichier | Rôle |
|---|---|
| `tests/acceptance/test_d036_renfort.py` | 24 tests (A à I), ruff propre (110 colonnes) |
| `tests/fixtures/polymarket/polymarket_d036.py` | étend la doublure gelée **à l'exécution**, dans le processus du scénario : marché FEE (`feeSchedule` de Gamma : `exponent` 1, `rate` 0,08, `takerOnly`, plus `feesEnabled`, `feeType`, forme tirée de rc10 `http/models.rs`), marché MICRO (pas 0,0001) ; enveloppe `_book` pour les nouveaux jetons. Le fichier gelé n'est pas touché. |
| `tests/fixtures/jupiter_predict/jupiter_predict_d036.py` | sous-classe de la doublure D-027 : `last_valid` (propre à l'ordre, réécrit dans `txMeta`), `height_start`, `height_step`, `height_max`, `statuses` scriptés (`absent`, `processed`, `confirmed`, `chain`), `visible_from` (course statut/hauteur). Journal : hauteur rendue, état rendu, hauteur de la chaîne, horodatage. |
| `.ahhh/chantiers/brotrading/preuves/lot6/rouge_d036.txt` | la course rouge (commande, résumé, une raison par test) |

## 2. Résultats

- **Rouge** (code actuel) : `21 failed, 3 passed in 68.80s`. Échouent tous les tests de A à G et I, chacun
  sur le comportement absent (détail dans `rouge_d036.txt`). Passent : les deux gardes H, et le témoin F
  (funder dérivé du signataire : `setup` normal, il doit rester vert).
- **Faisabilité** : une esquisse jetable de D-036 (dans une copie, `scratchpad/d036/copy`, script
  `scratchpad/d036/ref_patch.py`, jamais dans l'arbre) fait passer les 24 tests (`24 passed in 96.81s`), et
  les oracles gelés voisins aussi : IT-11, IT-19 et le sous-ensemble chaîne de D-027 (`42 passed`, dont
  `test_m2_failed_or_4xx_execute_that_never_landed_is_rejected_after_expiry` sous la nouvelle règle).
- **Mutants** : 31 sur 31 tués (table § 4), sur la copie, fichier remis à l'identique après chacun.
- **Durée** : 69 s en rouge, 97 s au vert sur l'esquisse (objectif : moins de 5 min).

## 3. Les tests et ce qu'ils prouvent

Banc papier : `brotrading run --duration` en sous-processus (`run_py`), faux serveur Polymarket étendu,
FAKE quand il faut une seconde plateforme. Les assertions lisent les lignes imprimées par la stratégie de
test et le journal (INFO/WARNING de BroTrading, WARN « Residual … » de Nautilus à l'arrêt du nœud).

### A (M-1) : modification et listes
- `test_a_modify_and_order_lists_send_nothing_in_paper` : GTC au repos sur Polymarket (10 à 0,20) et sur
  FAKE ; `modify_order` (quantité, prix, sans changement, l'ordre lui-même, un texte, un id inconnu, l'ordre
  FAKE), `modify_orders` (une mise à jour, liste vide), `submit_order_list` (liste Python de deux ordres,
  bracket FAKE) ; puis kill posé et, aussitôt, `modify_order`, `modify_orders`, `submit_order_list` ; puis,
  ordre annulé par le kill, `modify_order`. Chaque appel : `False ORDER_SHAPE`. Aucun `OrderUpdated`,
  aucun autre ordre accepté ni rempli, 2 « ordre simulé » seulement ; l'ordre reste ACCEPTED, 10 à 0.2000
  (FAKE 0.020 à 50.00), puis CANCELED par le kill sans changement ; un WARNING qui dit « annul… » et
  « nouvel/nouveau ».
- `test_a_..._whatever_the_arguments_in_live[sans_kill|sous_kill]` : stratégie hors nœud en mode **live**
  (cache vide), une instance neuve par appel (pas d'espacement des WARN) : 11 formes d'arguments (id, texte,
  None, objet quelconque, listes vides, sans argument, `position_id`/`client_id`) ; verdict `Verdict`
  `ORDER_SHAPE`, jamais d'exception ; WARN « annuler puis nouvel ordre » (modification) ou « un par un »
  (liste).

### B (M-2) : arrêt
- `test_b_open_orders_are_canceled_at_the_end_of_duration_on_every_platform` : 3 GTC au repos
  (MAIN, FINE, FAKE) et un achat IOC rempli : à la fin de `--duration`, une seule ligne « arrêt : annulation
  de 3 ordre(s) ouvert(s) », après « durée atteinte », et **aucun ordre résiduel** au `Residual … Order(` de
  Nautilus (preuve que les annulations sont traitées avant l'arrêt du nœud) ; « arrêt propre ».
- `test_b_open_orders_are_canceled_on_ctrl_c` (POSIX, sauté sous Windows) : même chose après SIGINT.
- N = 0 : `test_h_paper_fees…` vérifie aussi qu'aucun INFO d'annulation n'apparaît quand rien n'est ouvert.

### C (M-2) : kill switch, toute stratégie
- `test_c_kill_switch_cancels_open_orders_of_every_strategy` : achat IOC de 10 YES, puis un GTC de la
  stratégie (FINE), un GTC `EXTERNAL` (FINE) et un GTC `AUTRE-001` (MAIN), tous trois au repos ; kill avec
  liquidation. Attendu : les trois CANCELED, puis la liquidation passe (position 0, « liquidation
  terminée ») : sans l'annulation des ordres étrangers, POLYMARKET reste « occupée » et rien ne se vend.

### D (m-1) : prix plus fin que la grille
- `test_d_finer_price_than_the_grid_is_refused_on_polymarket` : 0.30004 refusé « grille » sur MAIN (pas
  0,01, précision 4) et sur MICRO (pas 0,0001 : l'exemple du contrat) ; témoins permis : 0.3001 sur MICRO,
  0.3 (flottant inexact) sur MAIN ; exactement 2 ordres envoyés, à 0.3001 et 0.3000.
- `test_d_finer_price_than_the_precision_is_refused_on_fake_too` : 50.004 refusé « grille » sur FAKE
  (précision 2), 50.01 permis.

### E (m-2) : achat marchand Polymarket
- `test_e_marketable_polymarket_buy_of_any_duration_commits_at_least_one_pusd` (FINE 0,123/0,127) : GTC
  5 à 0.127 (au prix vendeur) et 5 à 0.130 (au-delà) refusés `ORDER_SHAPE` avec « pUSD » ; témoins : GTC 5 à
  0.126 (sous le prix vendeur) permis au repos, GTC 8 à 0.127 (1,016 pUSD) permis et rempli.

### F (m-3) et G (m-4) : `polymarket setup` (CLI dans le processus, doublure du SDK gelée)
- `test_f_setup_stops_when_the_sdk_sees_a_session_key[proxy|safe]` : `--funder 0xabab…` (non dérivé du
  signataire ; le SDK classe SESSION_KEY + DEPOSIT_WALLET) : code 1, message qui dit « session », coffre
  vide, aucun extrait (`signature_type:`, `funder: "`, `brotrading.yaml`), aucune écriture distante hors
  `/auth/api-key`, aucun secret affiché.
- `test_f_setup_still_works_for_a_funder_derived_from_the_signer` (témoin, vert) : funder = portefeuille
  proxy dérivé du signataire : code 0, extrait `signature_type: proxy`, identifiants rangés.
- `test_g_setup_stores_and_names_the_variable_that_masks_the_vault[3 variables]` : une variable posée
  (valeur factice construite à l'exécution) : code 0, **le coffre lui-même** (lu sans l'environnement)
  contient les identifiants du SDK, la variable est nommée (sortie ou journal), sa valeur jamais, les deux
  autres variables (non posées) ne sont pas nommées.

### H (m-7) : gardes (vertes aujourd'hui)
- `test_h_paper_fees_are_charged_and_the_pnl_is_net_of_fees` : marché FEE ; achat IOC 10 à 0,50 puis vente
  IOC 10 à 0,48 ; commissions 0,2 et 0,19968 pUSD (formule rc10), PnL du jour −0,59968, solde 999,40032.
- `test_h_two_chained_ioc_sells_beyond_the_position_refuse_the_second` : 10 tenues, deux ventes IOC de 6
  enchaînées dans le même rappel : la seconde refusée « position longue », une seule vente remplie,
  position 4.

### I (m-8, O-134) : expiration Jupiter Prediction (adaptateur sans nœud, banc de D-027 repris)
`lastValidBlockHeight` différent à chaque test (2000 à 8000), `CHAIN_POLL_SECS` réel (1 s).
- `test_i_absent_status_at_exactly_the_margin_is_not_an_expiry` : hauteurs 2003, 2004 puis 2005 (= lv + 5)
  figées, absente 5 fois puis atterrie : suivie, remplie, pas de rejet.
- `test_i_one_absent_read_past_the_margin_then_landed_is_landed` : 3006 absente, 3007 atterrie : remplie.
- `test_i_status_is_read_after_the_height_race` : la transaction devient visible quand la chaîne atteint
  4007 ; un statut lu après la hauteur la voit, un statut lu avant (B1) ne la voit pas : remplie.
- `test_i_processed_then_landed_is_neither_absent_nor_expired` : 5001 absente (dans la marge), puis 4 fois
  `processed` (dont 5007 et 5009 au-delà), puis atterrie : remplie, au moins 6 lectures.
- `test_i_processed_then_absent_expires_only_after_two_absent_reads` : 6006 à 6009, `processed` ×2 puis
  absente ×2 : rejet « expir » seulement après les deux absentes, entre 4 et 6 lectures de hauteur, sans
  kill ni trace.
- `test_i_expiry_after_fill_timeout_is_a_rejection_only_past_the_height` (O-134) : `fill_timeout_secs`
  1,5 s, hauteurs 6999, 7000, … : rejet après deux lectures absentes au-delà de 7005 (heure du rejet comparée
  au journal), entre 9 et 11 lectures de hauteur (le compte suit `txMeta`).
- `test_i_no_outcome_within_the_injectable_time_limit_is_an_unknown_status` (O-134) :
  `CHAIN_WAIT_MAX_SECS` injecté à 3 s (`monkeypatch` du module), hauteurs figées à 8005 : aucun rejet, kill
  switch posé, CRITICAL, trace gardée, en moins de 60 s.

## 4. Mutants

Sur la copie avec l'esquisse de D-036 (`scratchpad/d036/mutants_d036.py`, journaux `mutlogs/`, résultats
`mutants_d036.jsonl`). Les mutants B1, B2 et B4 de la relecture sont **transposés** à la règle D-036 : sur le
code actuel, les tests I échouent déjà tous (règle absente), un mutant n'y prouverait rien.

| Id | Mutant | Tué par |
|---|---|---|
| M10b | frais en pUSD non comptés dans le PnL (`parts[1] in USD_LIKE`) | H frais (PnL −0,2 au lieu de −0,59968) |
| M26b | Sandbox à frais nuls (`FixedFeeModel` 0 pUSD) | H frais (commission 0) |
| M14 | ventes en vol non déduites de la position | H ventes en vol (seconde vente acceptée) |
| B1 | statut lu avant la hauteur | I course (rejet) |
| B2a | `processed` pris pour atterrie | I processed puis atterrie (2 lectures au lieu de ≥ 6) |
| B2b | `processed` pris pour absente | I (rejet) |
| B4 | marge atteinte (`>=`) | I à la marge exacte (rejet) |
| U1 | une seule lecture absente suffit | I |
| U2 | marge 0 (deux lectures) | I |
| U3 | marge 10 | I processed puis absente (7 lectures au lieu de 4 à 6) |
| L1 | `lastValidBlockHeight` fixe 1000 | I |
| N1 | rejet après 3 lectures, quelle que soit la hauteur | I |
| T1 | délai écoulé : rejet net au lieu du statut inconnu | I limite injectable |
| T2 | rejet net à `fill_timeout_secs` (O-134) | I après `fill_timeout` |
| E1 | limite non injectable (150 s en dur) | I limite injectable |
| A1 | modification sous kill : `KILL_SWITCH` au lieu de `ORDER_SHAPE` | A papier |
| A2 | `submit_order_list` transmis | A papier |
| A3 | `modify_orders` transmis | A papier |
| A4 | refus sans WARN | A live |
| B1x | annulation à l'arrêt en live seulement | B durée |
| B2x | INFO même sans ordre ouvert | H frais (garde N = 0) |
| B3x | annulation à l'arrêt sur Polymarket seulement | B durée (ordre FAKE résiduel) |
| C1 | kill : `strategy_only=True` (code actuel) | C |
| D1 | décimales contrôlées sur Polymarket seulement | D FAKE |
| D2 | décimales comptées sur le flottant binaire (`Decimal(float)`) | D Polymarket (0.3 refusé) |
| E1x | marchand seulement au prix vendeur exact | E (0.130 accepté) |
| E2x | tout achat GTC ≥ 1 pUSD | E (0.126 refusé) |
| E3x | marchand jugé sur le prix acheteur | E |
| F1 | pas d'arrêt sur clé de session | F |
| G1 | avertissement toujours, pour les trois variables | G |
| G2 | avertissement qui recopie la valeur | G |

Les mêmes mutants H sur le code **actuel** (sans esquisse) : § 7.

## 5. Précisions de contrat tranchées

1. **A, verdict** : `modify_order`, `modify_orders`, `submit_order_list` **rendent** un `Verdict`
   (`ok=False`, `code="ORDER_SHAPE"`), jamais d'exception, même avec des arguments absurdes ou sans
   argument. WARN : niveau WARNING, texte qui contient « annul » et « nouvel »/« nouveau » (modification),
   « un par un » ou « un à un » (liste). Le WARN de liste n'est exigé que hors nœud (instance neuve) : en
   papier, l'espacement des refus par (code, instrument) peut le faire passer en DEBUG.
2. **A, « l'ordre reste tel quel »** : statut ACCEPTED, quantité et prix inchangés, aucun `OrderUpdated`,
   aucun ordre de liste accepté ; sous kill, l'ordre est ensuite annulé par le kill, intact.
3. **B, « avant l'arrêt du nœud »** : prouvé par l'absence de ligne `Residual … Order(` (contrôle des
   résidus du cache de Nautilus à l'arrêt). L'évènement `OrderCanceled` n'atteint plus la stratégie
   pendant l'arrêt (essai) : on ne peut pas exiger le journal « ordre annulé ». N compte les ordres ouverts
   **de la stratégie** (un ordre rempli n'est pas compté) ; le cas d'ordres étrangers à l'arrêt n'est pas
   testé (ambigu : « de la stratégie »).
4. **C, « instruments concernés »** : les instruments déclarés où un ordre est ouvert ; le test va jusqu'à
   la liquidation, conséquence directe (sans l'annulation, POLYMARKET reste occupée).
5. **D, toutes plateformes** : le contrat est écrit en général (« Un ordre à cours limité… ») ; je l'ai
   testé aussi sur FAKE, dans un test séparé (`…_on_fake_too`). Si l'auteur ne le voulait que pour
   Polymarket (m-1), il suffit de retirer ce test avant le gel. Message : « grille ».
6. **D, flottants** : 0.3 doit passer (piège `Decimal(0.3)`). Un prix calculé du type 0.1 + 0.2
   (0.30000000000000004) n'est **pas** testé : la lettre du contrat le refuserait, l'usage voudrait
   peut-être l'accepter ; à trancher par l'auteur.
7. **E** : « prix vendeur de la dernière cotation » = prix vendeur connu de BroTrading ; prix supérieur
   compris ; message avec « pUSD ». Achat sans cotation connue : non testé.
8. **F** : message qui contient « session » ; code exactement 1 ; je n'exige rien sur l'appel
   `/auth/api-key` (le SDK ne classe le compte qu'à `SecureClient.create`, qui crée la clé). Attention :
   `client.signer_type` **n'existe pas** dans le SDK 0.20.0 (seulement `client._ctx.signer_type`, ou
   `polymarket._internal.wallet.classify_account`) ; l'esquisse lit `_ctx`.
9. **G** : seule la variable posée est nommée (les deux autres non) ; le contrôle du rangement lit le coffre
   sans l'environnement (`SecretStore(env=…)`). Un avertissement inconditionnel (toujours les trois
   noms) est donc attrapé (mutant G1) ; le cas « aucune variable posée » n'a pas de test propre.
10. **I, « successives »** : lectures de statut consécutives. Les scénarios évitent le cas ambigu absente,
    `processed`, absente. Bornes du nombre de lectures de hauteur au rejet : [k ; k + 2] (une lecture en
    plus tolérée par itération). « Limite injectable » = attribut de module `CHAIN_WAIT_MAX_SECS`
    (monkeypatch) : un renommage cassera le test.

## 6. Doutes

- **C (EXTERNAL)** : testé en papier, de façon fiable : l'ordre étranger est passé par l'API de base de
  Nautilus (`Strategy.submit_order(self, ordre)`) avec `StrategyId("EXTERNAL")` et `StrategyId("AUTRE-001")` ;
  il est au repos dans la Sandbox et dans le cache, comme un ordre réconcilié. Non vérifiable ici : la
  réconciliation live réelle (ordre recréé `EXTERNAL` au redémarrage) et l'acheminement d'un
  `cancel_all_orders(…, strategy_only=False)` jusqu'au client Polymarket live pour un ordre `EXTERNAL`
  (l'essai papier montre que la Sandbox l'annule). Les adaptateurs maison (Jupiter, JUPPRED, Kalshi)
  n'ont pas été essayés avec `strategy_only=False`.
- **B, Windows** : Ctrl+C n'est testé qu'en POSIX (SIGINT) ; le poste cible est Windows (CTRL_C_EVENT).
- **B, observable** : repose sur la ligne `Residual` de Nautilus rc10 (version épinglée).
- **I, oracle gelé D-027** : sous la nouvelle règle, `test_m2_failed_or_4xx_execute_that_never_landed…`
  rejette à la 7e lecture (hauteurs 997 + 2k : 1007 et 1009) au lieu de la 3e ; il passe sur l'esquisse
  (nœud de 12 s), mais la marge de temps se réduit d'environ 4 s.
- **A en live** : le banc hors nœud remplace le cache par un cache vide ; une mise en œuvre qui lirait le
  cache pour rédiger le WARN doit tolérer un ordre introuvable (c'est le cas « id inconnu » en papier).

## 7. Mutants de la relecture sur le code actuel (H)

Copie du code actuel, sans esquisse (`scratchpad/d036/copy0`, `mutants_d036_pristine.jsonl`), mêmes
motifs que la relecture (`review-lot6/tools/mutants.py`) :
- **M10b tué** : PnL du jour −0,2 au lieu de −0,59968 (frais non déduits) ;
- **M26b tué** : commission 0,000000 pUSD à l'achat ;
- **M14 tué** : la seconde vente IOC est acceptée.

Les trois survivants « vrais trous » de la relecture du lot 6 sont donc couverts. Côté D-027, B1, B2 et B4
(survivants de la relecture) sont tués sous leur forme transposée à D-036 (§ 4).
