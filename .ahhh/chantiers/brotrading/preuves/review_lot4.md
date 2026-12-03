# Relecture indépendante : lot 4 (Jupiter Prediction) et correctifs D-024

- Périmètre : `30871c8..089ed04`. Deux commits : `2bfa908` (lot 4) et `089ed04` (D-024, lots 2 et 3).
- Méthode :
  - lecture du contrat (LOT-4, D-023, D-024, D-025, PLANNING §5, specs Jupiter), puis du code ;
  - tests de relecture sur une copie (`git archive 089ed04`) ;
  - mutants lancés contre les oracles gelés ciblés, un pytest à la fois ;
  - aucun appel réseau, aucun fichier suivi modifié.
- Copie et outillage : `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-lot4/`
  - tests de relecture : `copy/tests/review/` ;
  - mutants : `mutants.py`, résultats dans `mutants.jsonl` ;
  - oracle gelé d'origine retrouvé : `oracle_lot3_gel_90ce.py`.

## 1. Verdict

**Conforme avec réserves.**

- Aucun bloquant.
- Trois majeurs, à lever avant un `kill --flatten` réel de plus d'une tranche et avant tout usage de JUPPRED au-delà du premier achat de 5 USD :
  - **M1** : la liquidation live est abandonnée à cause de ses propres rejets « déjà en cours » ;
  - **M2** : JUPPRED fait un rejet net après `/execute` sur `Failed` et 4xx ;
  - **M3** : l'inspection ne borne ni les frais de priorité ni les virements Token par mint.
- 11 mutants sur 24 survivent aux oracles gelés.

**Lecture stricte.** M2 contredit à la lettre la ligne « après l'envoi, jamais de rejet net » de D-024. Je ne conclus pas « non conforme » parce que le contrat est lui-même contradictoire :

- l'oracle gelé IT-10 exige ce rejet (MP8 le montre) ;
- O-088 laisse ouvert le sens de `Failed`.

C'est à trancher par une décision. Si cette décision maintient D-024 à la lettre, le verdict pour JUPPRED devient « non conforme » jusqu'à correction.

## 2. Défauts

Aucun bloquant au sens strict. Je n'ai trouvé aucun chemin, dans des conditions normales, où un ordre part deux fois, où une transaction piégée prévue par les oracles est signée, ou où un secret entre dans le journal du nœud. Trois défauts majeurs touchent pourtant de l'argent réel. Ils devraient être corrigés avant un premier `kill --flatten` réel et avant un usage de JUPPRED au-delà de l'achat de 5 USD prévu.

### Majeurs

#### M1 · La liquidation abandonne un instrument à cause de ses propres rejets « déjà en cours » (D-024, liquidation ; O-097)

- **Défaut** : chaque tour de surveillance (toutes les secondes, `KILL_POLL_SECS`, `strategies/base.py:68`) relance `_bro_flatten_step`. Elle redemande une tranche dès que `position − en vol > 0` (`base.py:722-739`).
  - Les adaptateurs « un ordre à la fois » rejettent net tout ordre qui arrive pendant le premier : Jupiter `venues/jupiter/execution.py:316-318`, JUPPRED `venues/jupiter_predict/execution.py:270-272`.
  - Ce rejet est compté comme un échec de liquidation : `_bro_before_rejected` (`base.py:647-649`) appelle `_bro_flatten_refused`, qui appelle `_bro_flatten_failed` (`base.py:756-768`).
  - Au troisième, l'instrument est abandonné pour de bon. Le fill qui suit remet le compteur à zéro, mais ne retire pas l'instrument de `_bro_flatten_abandoned`.
- **Scénario rejoué** : `copy/tests/review/test_review_flatten.py`.
  - Conditions : nœud live, doublure hostile gelée, `/execute` de 3 s, position de 0,2 SOL (environ 30 USD), plafond de 10 USD par ordre.
  - En 2 s, trois `REJETE un ordre Jupiter est déjà en cours`.
  - Puis `CRITICAL liquidation impossible sur SOL/USDC.JUPITER : 3 ordres refusés de suite`.
  - La première vente est remplie (0,063460259). La position reste ensuite à **0,136539741 SOL** jusqu'à la fin, avec `liquidation arrêtée : positions à solder à la main`.
- **Même mécanisme ailleurs** :
  - deux instruments sur la même plateforme : le second est rejeté à chaque tour tant que le premier est en vol ;
  - JUPPRED : le suivi d'un ordre dure jusqu'à `fill_timeout_secs` (60 s), donc trois tours suffisent toujours.

  En pratique, `kill --flatten` ne liquide en live que des portefeuilles d'un seul instrument, d'une seule tranche.
- **Correction proposée** :
  - ne pas soumettre d'ordre de liquidation sur une plateforme qui a déjà un ordre ouvert ou en vol (compter `cache.orders_open` et `orders_inflight` par plateforme, pas par instrument) ;
  - ou bien ne pas compter un rejet « occupé » (raison ou code dédié) ;
  - ajouter un oracle : une position en plusieurs tranches et deux instruments sur une plateforme lente.

#### M2 · JUPPRED : après `/execute`, `Failed` et tout 4xx donnent un rejet net, sans relecture (D-024 : « après l'envoi, jamais de rejet net »)

- **Défaut** : `_classify` (`jupiter_predict/execution.py:525-536`) classe tout HTTP ≥ 400 et tout `status: "Failed"` comme définitifs.
  - `_execute_order` efface alors la trace et rejette (`413-418`), sans lire `/orders/status` ni la chaîne.
  - La spec (`ExecuteResponse`) ne donne ni code ni garantie de non-diffusion. Elle décrit le 400 comme « Execution failed or invalid request ».
  - Jupiter Swap, lui, ne tient `Failed` pour certain qu'avec un code d'avant diffusion, ou un échec on-chain signé (`jupiter/execution.py:100-127`). La parité demandée par D-024 manque ici.
- **Scénario rejoué** : `test_predict_failed_after_send_is_never_a_net_reject_without_reading_the_status` (`copy/tests/review/test_review_adapters.py`).
  - `/execute` répond `Failed` (« Transaction not confirmed »), alors que l'ordre atterrit et est rempli.
  - Appels observés : `trading_status`, `create_order`, `execute`. Aucune lecture de statut, rejet net, trace effacée, kill switch non posé.
  - Une position réelle existe donc, inconnue du registre. Le PnL du jour et la limite de perte ne la voient pas. La stratégie peut racheter : double exposition.
- **Variante** : statut `partiallyfilled` (documenté dans `prediction/open-positions.mdx`), puis `failed`.
  - `_track` (`538-556`) ne retient pas l'état partiel : l'ordre est rejeté comme « non exécuté », sans fill ni kill switch (`test_predict_partial_fill_then_failed_is_not_a_clean_reject`).
  - Doute : la doc ne dit pas si cet enchaînement existe.
- **Tension de contrat** : ce comportement est exigé par l'oracle gelé IT-10 `test_definitive_failure_is_rejected_without_resubmission` (`{"executes": ["failed"]}` et `["400"]`, D-023). D-024 n'a pas tranché ce conflit. O-088 cite bien « le sens de `Failed` » parmi les écarts possibles entre la doublure et l'API réelle. Il le laisse « non accommodé localement » et renvoie la preuve au premier achat humain de 5 USD. Or cet achat a peu de chances de tomber sur un `Failed` qui atterrit.
- **Correction proposée** :
  - le wallet est le seul signataire : la signature est connue avant l'envoi. L'écrire dans la trace.
  - Sur `Failed` ou 4xx, lire `getSignatureStatuses` (RPC) jusqu'au dépassement de `txMeta.lastValidBlockHeight`, ou `/orders/status` puis `/history`, avant de conclure. Si rien n'est sûr : statut inconnu.
  - Sur `failed` après `partiallyfilled`, lire les `order_filled` de `/history` et émettre le fill partiel, sinon statut inconnu.
  - Amender l'oracle IT-10 par une décision explicite.

#### M3 · L'inspection avant signature ne borne ni les frais de priorité ni les virements de jeton par mint (O-094)

- **Défaut 1, frais de priorité** : une instruction qui ne reçoit pas le wallet n'est pas inspectée (`venues/solana_tx.py:94-97`).
  - Compute Budget n'a aucun compte. `SetComputeUnitLimit` × `SetComputeUnitPrice` fixe des frais payés par le wallet payeur, sans aucune borne.
  - Le commentaire de `FEE_ALLOWANCE_LAMPORTS` (`solana_tx.py:48-49`, « frais, pourboires ») laisse croire qu'ils sont couverts.
- **Défaut 2, borne Token** : la borne additionne les unités de tous les mints (`solana_tx.py:156-161`, `120`), sans lire le mint du compte source ni le destinataire.
- **Preuves** : `copy/tests/review/test_review_solana_tx.py`, deux tests qui échouent sur `089ed04`.
  - Frais : 1,4 M CU à 10^9 µlamports/CU, soit 1,4 SOL de frais. `problem == ""` : la transaction serait signée.
  - Token : pour un achat de 2 USDC, un virement signé par le wallet de 2 000 000 unités d'un autre jeton vers un tiers passe la borne. Avec le même USDC vers un tiers en plus du swap, la sortie est double.
- **Scénario qui casse** : celui de M1 lot 3, une réponse `/order` ou `POST /orders` piégée (API compromise ou boguée).
  - Sur une paire SOL/USDC, le SOL du wallet est le capital : les frais peuvent brûler presque tout le solde SOL, bien au-delà du montant d'entrée que la conception veut borner.
  - Même effet pour JUPPRED, où le wallet est payeur.
- **Correction proposée** :
  - décoder Compute Budget (discriminants 2 et 3) ;
  - ajouter `ceil(limite × prix / 10^6)` plus 5 000 par signature à `lamports_out` quand le wallet est payeur (index 0) ;
  - comparer à `prioritizationFeeLamports` de `/order` ;
  - pour Token : n'accepter qu'un virement depuis le compte source attendu (ATA du wallet pour le mint d'entrée, dérivable localement), refuser tout autre virement signé par le wallet.

### Mineurs

Chaque mineur est donné avec sa preuve (fichier, ligne, test), le scénario qui casse et la correction proposée.

1. **m1 · Kill switch lu une seule fois, avant toute requête.**
   - Preuve : `jupiter/execution.py:358`, `jupiter_predict/execution.py:330`. Tests `test_swap_kill_posed_during_order_stops_the_buy` et `test_predict_kill_posed_while_order_is_built_stops_the_buy`.
   - Scénario : un `brotrading kill` pendant `GET /order` ou `POST /orders` n'arrête pas l'achat. Il est signé et envoyé.
   - Correction : relire le kill switch (achats) juste avant `_trace.write`.
2. **m2 · JUPPRED : trace effacée sur un statut inconnu.**
   - Preuve : `_fill` passe par `_unknown` (`execution.py:586-588`), puis `_execute_order` efface quand même la trace (`431-434`). Test `test_predict_unknown_amounts_after_fill_keep_the_trace`.
   - Scénario : au redémarrage, `_check_trace` ne voit rien ; le kill switch seul laisse repasser les ventes. C'est contraire à « tout ordre après un statut inconnu » (D-024).
   - Correction : `_fill` rend un booléen, et la trace n'est effacée qu'après un fill émis.
3. **m3 · LOT-4 critère 4, au niveau de l'adaptateur.**
   - Preuve : `GET /trading-status` part (`345`) avant le contrôle des 5 USD (`354`). Test `test_predict_buy_under_five_usd_reaching_the_adapter_makes_no_http_call`.
   - Scénario : seul le chemin direct `Strategy.submit_order` (O-074) arrive jusqu'ici. `JupiterPredictRules` refuse bien en amont pour `BroStrategy`.
   - Correction : contrôles de forme avant toute requête.
4. **m4 · `markets jupiter-predict` affiche en clair une clé renvoyée par l'API (I2).**
   - Preuve : `markets.py:68`. Hors du nœud, la clé n'est pas enregistrée par `register_secret`, et `_error_text` ne masque que des motifs. Test `copy/tests/review/test_review_markets.py`.
   - Scénario : on lit sur la console `Invalid API key jup-doublure-0123… for /events/search`. Même chemin probable pour `markets jupiter` (lot 3, hors diff).
   - Correction : `register_secret(clé)` puis `mask()` dans `run()`.
5. **m5 · Masque des journaux contourné par un appel de journal mal formé.**
   - Preuve : si `record.getMessage()` lève (mauvais nombre d'arguments), `_mask_record` rend la main sans masquer (`logs.py:49-53`). `logging.Handler.handleError` imprime alors sur stderr `Arguments: ('<secret>',)`.
   - Scénario rejoué hors pytest : la clé enregistrée sort en clair.
   - Correction : en cas d'échec, `record.msg = mask(str(record.msg))` et des arguments masqués un à un.
6. **m6 · JUPPRED : message CRITICAL et trace incomplets pour l'humain.**
   - Preuve : le CRITICAL du statut inconnu (`execution.py:627-633`) ne dit pas de supprimer la trace (Jupiter Swap le dit, `jupiter/execution.py:526`). La trace JUPPRED n'a pas la signature, pourtant connue (le wallet est seul signataire).
   - Scénario : l'humain lance `unkill`, redémarre, et le kill revient ; et il vérifie moins facilement sur un explorateur.
   - Correction : écrire la signature dans la trace, et le chemin de la trace dans le message.
7. **m7 · Programmes vus par JUPPRED journalisés au niveau DEBUG seulement.**
   - Preuve : `jupiter_predict/execution.py:517`.
   - Scénario : au niveau INFO par défaut, rien n'apparaît, alors que D-024 fait de ce journal la seule trace de la limite admise.
   - Correction : INFO, ou WARNING pour un programme jamais vu.
8. **m8 · Durabilité de la trace et du KILL.**
   - Preuve : `InflightTrace.write` ne synchronise pas le dossier après `os.replace` (`inflight.py:192-200`). `KillSwitch.engage` n'appelle aucun `fsync` (`risk.py:27-39`).
   - Scénario : une coupure de courant juste après l'envoi peut perdre la trace ou le fichier KILL.
   - Correction : `fsync` du fichier et du dossier.
9. **m9 · Prix de référence JUPPRED sans contrôle d'âge.**
   - Preuve : la référence est la dernière cotation du cache (`execution.py:318-322`).
   - Scénario : flux de cotations arrêté ; le prix plafond est comparé à un prix ancien.
   - Correction : refuser au-delà de quelques `poll_secs`.
10. **m10 · LOT-4 critère 6 réduit par D-023.**
    - Preuve : « réconciliation par GET /positions » devient une journalisation à la connexion ; `_generate_position_status_reports` rend `[]`.
    - Scénario : une position ouverte dans jup.ag reste inconnue du registre et du PnL. Seule la vente relit la plateforme.
    - Statut : conforme à D-023, en retrait du critère. À noter au README.
11. **m11 · Le PnL papier peut poser le kill switch commun au live.**
    - Preuve : une valeur non finie dans `pnl/paper/…` pose `<données>/KILL`, commun au live (`risk.py`, `_load` puis `_untrusted` puis `KillSwitch(self._base)`).
    - Correction : en papier, CRITICAL sans kill switch, ou un fichier KILL propre au papier.
12. **m12 · JUPPRED : `orderCostUsd` jamais comparé au dépôt demandé.**
    - Preuve : `_check` vérifie marché, côté, sens, position et contrats, pas le montant.
    - Scénario : le programme n'étant pas inspecté (limite admise), c'est le seul garde-fou contre une API honnête mais boguée qui construirait un ordre plus gros que demandé.
    - Correction : refuser si `orderCostUsd` dépasse le dépôt.

### Conformité aux lignes de conduite D-024

| Ligne | Jupiter Swap | JUPPRED |
|---|---|---|
| Un ordre à la fois, visible | Conforme : rejet net du second, accepté dès la prise en charge, tâche séparée (O-109). Voir M1 pour l'effet sur la liquidation. | Conforme, mais aucun oracle ne le tient (MP1 survit). |
| Après l'envoi, jamais de rejet net | Conforme (`classify`, exceptions après envoi). | **Non conforme** : `Failed` et 4xx (M2) ; `partiallyfilled` puis `failed` (M2). |
| Trace `inflight/` | Conforme (signature si connue). Durabilité : m8. | Conforme sauf m2, et m6 (pas de signature). |
| Ventes permises sous kill switch | Conforme. Achats : m1. | Conforme (position relue). Achats : m1. Aucun oracle (MP2 survit). |
| Inspection avant signature | Partielle : frais de priorité et borne Token (M3). | Bornes seulement, comme admis. Mêmes trous M3, programmes en DEBUG (m7). |
| Abandon de la liquidation après trois refus | Implémenté, mais compte les rejets « occupé » (M1). | Idem (M1). |

## 3. Mutants

**Méthode.**

- Une seule substitution par mutant, sur une copie de `copy/src` (`review-lot4/mutants.py`).
- Pour chaque mutant, deux passes, l'une après l'autre :
  - les oracles gelés que je jugeais censés le tuer (D-024 lot 2, D-024 lot 3, IT-10) ;
  - mes tests de relecture.
- Résultats bruts : `review-lot4/mutants.jsonl`.
- Colonne « Relecture » : un test `test_ok_*` qui casse. Les 8 échecs de base, qui sont mes tests de défauts, ne comptent pas.
- **24 mutants, 11 survivants aux oracles gelés.**

| # | Mutation (fichier:ligne, état à `089ed04`) | Oracle gelé censé le tuer | Oracles | Relecture |
|---|---|---|---|---|
| MP1 | JUPPRED : contrôle « déjà en cours » supprimé (`jupiter_predict/execution.py:270-272`) | IT-10 `ambiguous_execute_that_landed…`, D-024 lot 3 `predict_stop_during_long_execute…` | **survit** | tué (`test_ok_predict_second_order_while_busy…`) |
| MP2 | JUPPRED : kill switch inversé, `and not buying` (`:330`) | IT-10 `live_buy…partial_sell…`, `unknown_outcome_at_timeout[timeout-perdu]`, lot 3 `predict_stop…` | **survit** | tué (`test_ok_predict_sell_passes…`, `test_ok_predict_buy_refused…`) |
| MP3 | JUPPRED : `_check_trace()` retiré de `_connect` (`:191`) | lot 3 `predict_stop_during_long_execute…` | **survit** | tué, par `test_ok_predict_connect_with_a_trace…` (ajouté après la passe automatique, lancé à part sur `mut/MP3`) |
| MP4 | JUPPRED : écriture de la trace supprimée (`:403`) | lot 3 `predict_stop_during_long_execute…` | tué | tué |
| MP5 | JUPPRED : borne SOL à 10^15 lamports (`:514`) | lot 3 `predict_trapped_transaction_is_never_signed` | tué | — |
| MP6 | Tolérance de frais à 1 SOL (`solana_tx.py:49`) | lot 3 `predict_trapped…`, `trapped_transaction_is_never_signed[drain]` | tué (de justesse : le drain vaut exactement 1 SOL) | — |
| MP6b | Tolérance de frais à 0,5 SOL (`solana_tx.py:49`) | idem | **survit** (le drain de 1 SOL reste refusé : toute tolérance sous 1 SOL passe inaperçue) | — |
| MP7 | JUPPRED : tolérance de prix doublée (`:490`) | IT-10 `order_not_safe_to_sign…[price:700000]` | **survit** | — |
| MP8 | JUPPRED : `Failed` classé ambigu (`:534`) | IT-10 `definitive_failure_is_rejected…[plan0]` | tué | mon test M2 passe : la correction de M2 est tuée par l'oracle gelé (conflit de contrat) |
| MS1 | `CreateAccount` : lamports non comptés (`solana_tx.py:134-137`) | lot 3 `trapped…[drain]`, `realistic_transaction…` | **survit** | — |
| MS2 | Token `Transfer` : unités non comptées (`solana_tx.py:156-157`) | lot 3 `trapped…[approve]`, `realistic_transaction…` | **survit** | — |
| MS3 | Swap : borne SOL = montant d'entrée quel que soit le mint (`jupiter/execution.py:452`) | lot 3 `trapped…[drain]` | **survit** | — |
| MS4 | Swap : « après un envoi ambigu, seul un succès conclut » désactivé (`jupiter/execution.py:110`) | lot 3 `definitive_looking_answer_after_ambiguous_send…` | tué (4 cas sur 5) | — |
| MS5 | Swap : ventes refusées sous kill switch (`jupiter/execution.py:358`) | lot 3 `kill_flatten_sells_the_position_on_jupiter` | tué | — |
| MS6 | Swap : contrôle « déjà en cours » supprimé (`jupiter/execution.py:316-318`) | lot 3 `adapter_never_has_two_swaps_in_flight`, `slow_execute_demo…` | tué | — |
| MS7 | Swap : `_check_trace()` retiré de `_connect` (`jupiter/execution.py:223`) | lot 3 `unresolved_trace_at_start…` | tué | — |
| ML1 | Liquidation : `>=` devient `>` (`base.py:762`) | lot 2 `flatten_stops_after_three_refusals…` | tué | — |
| ML2 | Liquidation : compteur d'échecs jamais remis à zéro par un fill (`base.py:635`) | lot 2 `flatten_stops_after_three_refusals…`, `flatten_sells_a_large_position_in_capped_chunks…` | **survit** | — |
| ML3 | PnL : référence du jour remise à `None` au changement de jour (`risk.py:308`) | lot 2 `-k "daily_pnl or yesterday or same_day_restart"` | tué | — |
| ML4 | PnL : réalisé mesuré depuis le coût, pas la référence (`risk.py:332`) | idem | tué | — |
| ML5 | `_floor` : retour à `Decimal(str(value))` (`base.py:194`) | lot 2 `tv_close_with_an_order_in_flight…`, `flatten_ignores_dust…` | **survit** (l'arrondi de `tv_signal.py:42` masque le chemin) | — |
| ML6 | Journal : `exc_text` non masqué (`logs.py:59`) | lot 2 `basic_config_in_a_strategy_does_not_leak_secrets` | tué | — |
| ML7 | Trace JSON illisible lue comme absente (`inflight.py:46`) | lot 3 `unresolved_trace_at_start…` | **survit** | — |
| ML8 | PnL papier et live dans le même dossier (`risk.py:187`) | lot 2 `-k paper_and_live` | tué | — |

**Survivants aux oracles gelés :** MP1, MP2, MP3, MP6b (tolérance 50 fois trop large, non vue), MP7, MS1, MS2, MS3, ML2, ML5, ML7.

- Les mutants JUPPRED MP1, MP2 et MP3 touchent trois lignes de D-024. Mes gardes de relecture les tuent : le code est juste, l'oracle manque.
- MS1, MS2, MS3 et MP6b relâchent l'inspection avant signature sans qu'aucun oracle ne le voie.
- ML2 et ML5 touchent les correctifs O-097 et O-107.

**Doute.** Chaque mutant n'a été lancé que contre les oracles ciblés de la colonne 3, pas contre toutes les suites (consigne de charge). Pour les survivants, une recherche dans les fichiers d'oracles concernés n'a trouvé aucun autre cas qui exerce le chemin muté. Un oracle d'un autre item (IT-07, IT-08) n'est pas exclu par exécution.

## 4. D-025, relecture isolée

**Avis : conforme.** Le changement est purement de forme. Une réserve de traçabilité, qui ne tient pas à D-025 lui-même.

**Ce que j'ai vérifié :**

- **Le diff.** L'ancienne version gelée (`90ce4e6c…c173`) a été retrouvée comme objet git non référencé, copiée dans `review-lot4/oracle_lot3_gel_90ce.py`. Sa comparaison avec la version de `089ed04` (`f287dfc5…c851`) ne montre qu'un changement, à la ligne 439. `JupiterHttp(api_key="jup-doublure-cle", max_requests_per_sec=1)` passe sur quatre lignes, avec le commentaire `# secret-scan: allow clé factice de la doublure`.
- **Le sens.** Les AST des deux fichiers sont identiques (`ast.dump`). Aucun changement de sens possible : mêmes arguments, mêmes assertions.
- **Les empreintes.**
  - `FEATURES.json` (ligne 165) porte `f287dfc5…`. La copie non suivie `.ahhh/run/tmp/d024/test_d024_renfort_lot3.py` a la même empreinte.
  - L'oracle du lot 2 (`ffea6f9d…`) et les deux doublures hostiles (`42e57064…`, `3b204baa…`) correspondent aussi à `FEATURES.json` et à leurs copies.
  - `sha_candidat_lot3.txt` garde l'ancienne empreinte `90ce…`, celle sur laquelle le journal rouge a été produit.
- **La portée de la marque.** Elle est ligne par ligne (`scripts/secret_scan.py:112,124`) : elle n'exempte que cette ligne. La clé est factice et n'est pas réutilisée ailleurs.
- **Le journal rouge.** `rouge_avant_lot3.txt` donne `28 failed, 13 passed`, cohérent avec « 28 rouges, 13 gardes ».

**Réserve de traçabilité.**

- L'oracle « gelé avant les correctifs » entre dans git **dans le même commit que les correctifs** (`089ed04`). La version d'origine n'existe que comme objet non référencé, qu'un `git gc` supprimera.
- Les preuves du rouge avant correctif (`rouge_avant_lot3.txt`, `sha_candidat_lot3.txt`) sont dans `.ahhh/run/tmp/`, non suivi.
- On ne peut donc pas montrer, depuis l'historique, que l'oracle précède le code.
- Recommandation pour la suite (Kalshi, Polymarket) :
  - committer l'oracle gelé seul, avant les correctifs ;
  - ou au moins committer le journal rouge et l'empreinte candidate ;
  - pour celui-ci, conserver l'objet `90ce…` par une référence ou une note.

## 5. Qualité des oracles D-024

**Points solides.**

- **Doublures hostiles.** Ce sont des sous-classes des doublures gelées, sans modification de celles-ci. Leurs empreintes sont tenues dans `FEATURES.json` et je les ai vérifiées.
- **Scénarios en temps réel contre un vrai nœud Nautilus** (`/execute` lent, arrêt pendant l'envoi). Ils attrapent la classe O-109 (attente dans `_submit_order`). Le premier essai vert (`vert_lot3_run1.txt`) a bien échoué : 13 `/order` pour 4 fenêtres. L'oracle a donc fait son travail.
- **Classification Swap après envoi ambigu**, paramétrée sur cinq enchaînements. MS4 est tué par quatre cas.
- **PnL du jour** (référence, veille, redémarrage, papier et live séparés). Ces tests sont précis : ML3, ML4 et ML8 sont tués.
- **Masquage des journaux** (`basicConfig` d'une stratégie). Tenu (ML6).
- **Rouge avant correctif documenté**, avec 13 gardes contre les mutants de l'auteur.

**Faiblesses**, de la plus coûteuse à la moins coûteuse.

1. **Parité JUPPRED presque vide.**
   - Le renfort du lot 3 n'a que deux cas JUPPRED (`predict_trapped…`, `predict_stop_during_long_execute…`), plus un cas de limite de débit. IT-10 est antérieur et inchangé.
   - Aucun oracle ne tient, pour JUPPRED :
     - un ordre à la fois (MP1 survit) ;
     - vente permise et achat refusé sous kill switch (MP2 survit) ;
     - trace présente au démarrage (MP3 survit) ;
     - tolérance de prix (MP7 survit).
   - Ce sont précisément des lignes de D-024. La survie ne tient pas à mon choix de cibles : aucun test JUPPRED de ces fichiers ne pose le kill switch avant un ordre, n'écrit de trace avant le démarrage, ni n'envoie deux ordres concurrents (vérifié par recherche).
2. **IT-10 gèle un comportement contraire à D-024.** `test_definitive_failure_is_rejected_without_resubmission` exige un rejet net sur `Failed` et 400 après `/execute` (M2). Le renfort D-024 ne l'a pas réexaminé.
3. **Pièges trop grossiers.**
   - Le drain vaut 1 SOL, soit 100 fois la tolérance de frais. Toute tolérance relâchée jusqu'à 0,99 SOL survit (MP6b).
   - Il manque un cas à la tolérance plus un lamport.
   - Aucun piège :
     - Token `Transfer` signé par le wallet (MS2 survit, le cas `[approve]` ne l'exerce pas) ;
     - `CreateAccount` (MS1 survit) ;
     - frais de priorité (M3) ;
     - jeton d'un autre mint.
   - Dans la transaction réaliste (`legit_full`), Compute Budget n'est jamais chargé à un prix élevé.
4. **Les oracles de transaction piégée ne vérifient pas la raison du refus.** Un refus pour une autre cause (programme inconnu, par exemple) les satisfait aussi. Un trou de borne peut donc rester masqué par l'allowlist côté Swap, et n'apparaître que côté JUPPRED, qui n'en a pas.
5. **Liquidation testée sur le bac à sable FAKE, à fills instantanés.**
   - Le lot 2 vérifie bien les tranches, l'abandon après trois refus et la poussière.
   - Le renfort du lot 3 a un cas live (`kill_flatten_sells_the_position_on_jupiter`), mais d'une seule tranche et sans `/execute` lent.
   - L'interaction « rejet occupé, puis trois refus » (M1) est donc invisible.
6. **Cas absents :**
   - « trois refus **de suite** » : un fill qui ne remet pas le compteur à zéro passe (ML2 survit) ;
   - poussière du côté de la liquidation. L'oracle N11 passe par `TvSignal`, qui arrondit déjà à l'appelant (`tv_signal.py:42`). L'arrondi interne de `_floor` (`base.py:194`), seule défense pour `_bro_flatten_step` (`base.py:722`) et `base.py:586`, n'est tenu par rien : ML5 survit, alors que `0,3 − 0,1` donne 0,199 avec le mutant et 0,200 sans lui ;
   - trace illisible (ML7 survit) ;
   - remplissage partiel JUPPRED ;
   - `Failed` qui atterrit ;
   - kill posé pendant `/order` ;
   - effacement de trace après un statut inconnu (m2) ;
   - fsync.
7. **Coût d'exécution.** Le renfort du lot 3 prend environ 9 min pour 41 cas et mesure des délais réels. Sous charge, des faux rouges sont possibles. C'est acceptable pour un gel, gênant pour une boucle de mutation.

**Pour la suite :**

- ajouter une parité JUPPRED test par test sur les cas Swap (busy, kill achat et vente, trace au démarrage, trace illisible) ;
- ajouter des pièges à la limite exacte des bornes, avec assertion de la raison ;
- ajouter une liquidation live multi-tranches sur `/execute` lent ;
- rouvrir IT-10 `[failed]` et `[400]` par décision.

## 6. Ce que je n'ai pas pu vérifier

- **Comportement réel des API Jupiter.** Aucun appel réseau n'a été fait (consigne), donc je n'ai pas pu vérifier :
  - si `/execute` de Prediction peut répondre `Failed` ou 4xx pour une transaction diffusée qui atterrit ensuite (M2 repose sur l'absence de garantie dans la spec, pas sur une observation) ;
  - si `failed` peut suivre `partiallyfilled` ;
  - si `/order` de Swap fixe en pratique des frais de priorité élevés (M3 est une question de défense contre une réponse piégée, pas d'usage normal).
- **Suites complètes non lancées** (consigne de charge). Chaque mutant a été jugé sur les oracles ciblés que j'ai choisis (liste dans `mutants.py`), pas sur tous les oracles.
  - Pour les survivants, j'ai vérifié par recherche qu'aucun autre test des fichiers d'oracles concernés n'exerce le chemin muté.
  - Un oracle hors de ces fichiers (IT-07, IT-08, tests unitaires) pourrait en tuer un. Je ne l'ai pas exclu par exécution.
- **Pas de nœud Nautilus pour les défauts d'adaptateur.** Mes scénarios d'adaptateur (`copy/tests/review/harness.py`) remplacent `ExecutionClient.__init__` et enregistrent les `generate_order_*`.
  - Ils vérifient la logique de l'adaptateur, pas les transitions d'état de Nautilus 2.0rc10.
  - Seul M1 est rejoué sur le vrai nœud, par la fixture de l'oracle gelé.
- **Durabilité (m8).** Raisonnement seulement, aucune coupure simulée.
- **Tables d'adresses (ALT) dans `inspect`.** Je n'ai pas vérifié le cas d'un compte source Token chargé par une table d'adresses. Le wallet, signataire, est forcément en clé statique.
- **Documentation Jupiter.** Seules les copies du dépôt ont été lues, pas les pages en ligne.
- **Hors périmètre :** Kalshi, Polymarket, lots 0 et 1 ; le lot 3 en dehors du diff.
