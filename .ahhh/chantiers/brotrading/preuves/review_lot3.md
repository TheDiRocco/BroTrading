# Relecture indépendante du lot 3 (Jupiter Swap : données et exécution signée)

- Code relu : `0bc6199` (oracles gelés), `8446da4` (données), `7753461` (exécution), à HEAD `7fbd9c8` (le lot 2 a touché `venues/jupiter/__init__.py` et `strategies/base.py` depuis).
- Oracles gelés : sha256 de `test_it07_jupiter_data.py`, `test_it08_jupiter_exec.py` et `jupiter_double.py` identiques à `FEATURES.json` ; aucun changement depuis `0bc6199`.
- Base : les 21 tests IT-07 + IT-08 passent sur une copie de HEAD (`21 passed in 196.50s`).
- Preuves : copie `git archive HEAD` dans `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review-lot3/`. Scénarios de relecture dans `tests/review/test_review_lot3.py` et doublure hostile `tests/review/evil_double.py` (dérivée de la doublure gelée). Sorties dans `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review_tests.log` et `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/review_tests2.log`. Mutants dans `/tmp/claude-0/-home-user-BroTrading/165c273c-b234-5fbe-a4cc-375086c3cfe3/scratchpad/mutants/`.
- Aucun fichier suivi modifié par cette relecture. Aucun appel réseau vers Jupiter ni vers un RPC Solana.
- À la fin de la relecture, l'arbre de travail portait des changements non commités du lot 4 : `cli.py`, `config.py`, `markets.py`, `rules.py`, `venues/__init__.py`, `venues/jupiter_predict/`. Ils sont hors périmètre et non relus. Mes constats portent sur le contenu commité à `7fbd9c8`.

## Verdict

**Non conforme.** Le chemin nominal est propre et fidèle à la spec. Mais quatre chemins réalistes font partir plusieurs swaps pour une seule intention, ou rejettent un swap qui a pu atterrir sans poser le kill switch. Les contrôles avant signature ne regardent pas la transaction elle-même.

---

## Bloquants

### B1. Un ordre en vol est invisible pour les stratégies : plusieurs swaps pour une seule intention
- **Défaut.** `JupiterExecutionClient._submit_order` (`execution.py:220-228`) émet `generate_order_submitted` puis garde l'ordre SUBMITTED pendant `/order` + signature + `/execute` (et les reculs sur 429). Il ne l'accepte qu'au fill (`_fill`, l. 344) ou dans `_unknown`. Or les trois stratégies intégrées n'attendent que les ordres « ouverts » (`cache.orders_open_count()` : `demo.py:34`, `threshold.py:36`, `ema_cross.py:47`), et un ordre SUBMITTED n'en fait pas partie. Les ordres suivants s'empilent derrière `self._lock` et partent tous, l'un après l'autre.
- **Preuves.**
  - `test_defect_inflight_order_not_open_demo_buys_again` : `/execute` répond en 2,5 s (la doc annonce environ 2 s pour JupiterZ), `demo` à son intervalle par défaut de 2 s. Résultat : 2 achats envoyés (`01:10:20` et `01:10:22`), 2 fills, puis `SELL 0.026586668`, soit le double de l'intention (`review_tests2.log`).
  - `test_defect_shutdown_during_execute` : `/execute` de 12 s, 4 achats envoyés en 4 s (`ordre envoyé : MARKET BUY 2.000000` à 01:07:00, :01, :02 et :03), 4 swaps confirmés, puis `Residual Position(LONG 0.053173336 SOL/USDC.JUPITER)`, soit 4 fois l'intention (`review_tests.log`).
  - Scénario 429 sur `/execute` : pendant 6 s de recul, 5 nouveaux ordres sont empilés (`O-…-2` à `O-…-6`). Ils n'ont été rejetés que parce que le premier a fini en statut inconnu. Si le premier avait réussi, ils seraient tous partis.
- **Scénario qui casse.** Clé gratuite (1 req/s) ou sans clé (0,5 req/s) : le `/order` attend dans le limiteur derrière les cotations, `/execute` prend 1 à 3 s, `threshold` reçoit une cotation ou `demo` un tick. Le bot rachète, et l'exposition est doublée ou triplée. Le plafond par ordre ne l'empêche pas.
- **Correction.**
  1. Émettre `generate_order_accepted` dès l'entrée dans `_submit_order`, avec un `VenueOrderId` provisoire. L'ordre compte alors comme ouvert, et les stratégies et `pending()` le voient.
  2. Côté stratégies, compter aussi `orders_inflight_count()`.
  3. Ajouter un oracle : `/execute` lent, et un seul swap par intention.

### B2. Après un premier envoi ambigu, une réponse « définitive » à la resoumission est crue
- **Défaut.** `classify(reply, first=False)` ne traite `first` que pour le code -1 (`execution.py:86`). À la resoumission, un HTTP 4xx (l. 90-91) ou un `Failed` avec un code de `DEFINITIVE_CODES` (l. 50, 95-96) donne « definitive ». L'ordre est alors rejeté, sans kill switch et sans CRITICAL, alors que le premier envoi a pu atterrir. La stratégie repart aussitôt avec un nouveau `/order` : c'est exactement O-050 et I4.
- **Preuve.** `test_defect_definitive_after_ambiguous_rejects_and_reorders`, pour les plans `timeout → failed:-2003`, `500 → 400:-2` et `timeout → failed:-1005` :
  - le journal montre `execute req-1` deux fois, puis `rejeté … swap refusé par Jupiter : code -2003` (ou `HTTP 400 (code -2)`) ;
  - `kill engagé : False` ;
  - puis `order req-2` (nouvel achat) une seconde plus tard.
- **Scénario qui casse.** Le premier `/execute` dépasse le délai client de 15 s pendant que Jupiter atterrit le swap. À la resoumission, Jupiter répond « quote expired » (-2003, RFQ) ou « invalid » au lieu de « Success », par exemple après la purge de son cache ou en RFQ après `expireAt`. La doc ne garantit pas le contraire : elle dit seulement qu'on peut resoumettre pendant 2 minutes pour connaître le statut. Le bot croit le swap refusé et rachète.
- **Correction.**
  - Après un premier envoi ambigu, seul « Success » conclut. Tout le reste reste inconnu.
  - Mieux : lever le doute sur la chaîne. Pour une route Metis, la signature est connue avant l'envoi (`_transaction_id`, l. 273). Pour toutes les routes, `/execute` rend la signature (spec, réponses 200 et 500). Le client RPC est déjà là. Interroger `getSignatureStatuses` (avec `searchTransactionHistory`) jusqu'à l'expiration du blockhash, puis conclure.
  - Ajouter un oracle sur ces trois plans.

### B3. Toute exception après l'envoi est classée « avant envoi » : rejet net, puis nouvel ordre
- **Défaut.** Le `try/except Exception` de `_submit_order` (`execution.py:224-228`, commentaire « avant /execute, toute erreur = rejet net ») couvre tout `_execute_order`, y compris `/execute`, la resoumission et `_fill`. Une exception après l'envoi produit `OrderRejected("erreur interne avant envoi")`, sans kill switch.
- **Preuve.** `test_defect_exception_after_execute_is_reported_as_before_send` injecte une panne dans `_fill` :
  - le journal de la doublure montre 8 swaps exécutés (`execute … success`) ;
  - le bot affiche 8 fois `ERROR exécution Jupiter interrompue avant envoi : RuntimeError` puis `rejeté … erreur interne avant envoi` ;
  - `kill engagé : False` ;
  - un nouvel achat part chaque seconde.
- **Déclencheurs réels possibles (non exhaustifs).**
  - `self._http` passé à `None` par `_disconnect` (l. 185) avant la resoumission (l. 282), ce qui lève `AttributeError`.
  - `httpx.DecodingError` ou `RuntimeError("client has been closed")`, qui ne sont pas des `TransportError`.
  - `ValueError` de Nautilus dans `Quantity.from_str`, `Price.from_str` ou `Money`. Vérifié : `Quantity` refuse au-delà de 34 028 236 692 093 et `Money` au-delà de 17 014 118 346 046, ce qu'un mème-jeton à 9 décimales peut atteindre.
  - Un montant renvoyé sous une forme inattendue, par exemple `"2000000.0"`, qui fait échouer `int()`.
  - Un déclencheur systématique répète le swap à chaque intervalle, sans limite.
- **Correction.** Marquer « envoyé » juste avant le premier `/execute`. Après cette marque, toute exception doit passer par `_unknown` (kill switch et CRITICAL), jamais par `_reject`. Garder une référence locale au client HTTP plutôt que relire `self._http`.

---

## Majeurs

### M1. Les contrôles avant signature ne regardent que le JSON, pas la transaction (O-052 annoncé, non tenu)
- **Défaut.** `_check_and_sign` (`execution.py:291-323`) vérifie `inAmount` et `inputMint`/`outputMint` dans le JSON, qui vient de la même source que la transaction. Si le JSON omet ces champs, la valeur par défaut est la valeur attendue (l. 305), donc le contrôle passe. Le code vérifie aussi la version v0 et la présence du wallet parmi les signataires. Il ne regarde pas les instructions, les programmes appelés, les comptes débités, le payeur des frais, le destinataire, ni `otherAmountThreshold` comparé au prix coté.
- **Preuve.** `test_defect_drain_transaction_is_signed_and_sent`. La doublure hostile renvoie une transaction qui contient, en plus, `SystemProgram.transfer` de 1 SOL du wallet vers un tiers. Le journal montre `program_ids: ['MemoSq4…', '11111111111111111111111111111111']`, puis `execute … success, sig_ok: True` et `ordre rempli`. Le wallet a signé le virement.
- **Scénario.** Une réponse altérée : compromission ou bug côté API, proxy TLS d'entreprise, DNS détourné, ou mauvais `base_url`. Le bot signe ce qu'on lui tend. La gravité dépend du modèle de menace. Si la confiance TLS en `api.jup.ag` suffit, ce point est majeur. Pour la promesse d'O-052 (« refus … d'une transaction piégée »), il est bloquant.
- **Correction.**
  - Simuler la transaction avant de signer (`simulateTransaction`, `sigVerify: false`, `accounts` = comptes du wallet). Vérifier que le jeton d'entrée baisse au plus de `amount` (plus les frais), que le jeton de sortie monte d'au moins `otherAmountThreshold`, que la baisse de SOL est bornée, et qu'aucun autre compte du wallet ne bouge.
  - À défaut, n'accepter que des programmes d'une liste blanche (JUP6…, moteur JupiterZ, ComputeBudget, Token, Token-2022, ATA, System limité à la création d'ATA et au wrap).
  - Rejeter un `outAmount` hors d'une bande autour de la dernière cotation.
  - La doublure gelée ne permet aucun de ces tests : sa transaction est un mémo.

### M2. Un échec on-chain ordinaire, un 429 ou un code pré-envoi non listé posent le kill switch
- **Défaut.** `classify` (`execution.py:88-97`) classe tout ce qui n'est ni `Success` ni dans `DEFINITIVE_CODES` comme « ambiguous ». Sont concernés :
  - les codes programme positifs, comme 6001 « Slippage tolerance exceeded » (`ultra/response.mdx:193-200`), où la transaction a atterri et échoué avec une signature ;
  - -1007 « Gasless unsupported wallet », -4 et -5 ;
  - un 429 sur `/execute`, alors que `http.py:190` dit lui-même qu'un 429 « n'a rien exécuté ».
  Deux réponses de ce type font CRITICAL, puis kill switch, puis arrêt jusqu'à `brotrading unkill`.
- **Preuves.** `test_defect_onchain_program_failure_engages_kill_switch[6001]` et `[-1007]` donnent `CRITICAL statut inconnu après resoumission (statut 'Failed', code 6001 …)` et `kill engagé : True`. `test_defect_execute_429_engages_kill_switch` montre 8 envois en 429, puis le kill switch.
- **Scénario.** Avec `max_slippage_bps: 75`, un marché qui bouge fait échouer un swap. Le bot se coupe alors pour une issue connue et sans risque.
- **Correction.**
  - `Failed` avec `signature` et code programme positif : échec définitif, rien d'exécuté. Il faut tout de même relire les soldes, car les frais sont payés.
  - -1007, -4 et -5 : définitifs.
  - 429 sur `/execute` : rien n'est parti. Rejet, ou nouvel essai plus tard avec les mêmes octets, mais pas de kill.
  - Ajouter les oracles correspondants. Aujourd'hui, aucun ne couvre un `Failed` hors liste (mutant M04 ci-dessous).

### M3. Arrêt du nœud pendant un `/execute` : aucun kill switch, aucune trace durable, et des ordres envoyés après la demande d'arrêt
- **Défaut.**
  - `_disconnect` (`execution.py:177-186`) annule la tâche des soldes, ferme le RPC et libère le client HTTP partagé. Il n'attend pas l'ordre en vol et ne pose rien sur disque.
  - Les rapports de réconciliation sont des bouchons vides (l. 190-200).
  - Aucun journal durable (requestId, signature, ordre) n'est écrit avant `/execute`. `_query_order` renvoie à « voir le journal de l'exécution » (l. 213), qui n'existe pas.
- **Preuves.**
  - `test_defect_shutdown_with_long_execute` : `/execute` de 30 s, arrêt à 3 s. Le nœud sort en code 1 sur `RuntimeError: Submission recovery incomplete at shutdown: unresolved client order IDs ["O-…-1"]`, avec `kill engagé : False` et sans CRITICAL de BroTrading. Le swap, déjà remis à Jupiter, peut atterrir après la sortie. Au redémarrage, rien ne le sait.
  - `test_defect_shutdown_during_execute` (12 s) : `durée atteinte (4 s) : arrêt du nœud` à 01:07:04, puis 4 `swap Jupiter confirmé` à 01:07:12. Les ordres empilés derrière le verrou partent après la demande d'arrêt.
- **Correction.**
  - Écrire un journal sur disque avant `/execute` : requestId, signature si connue, ordre, horodatage.
  - Au démarrage, une entrée non résolue doit être tranchée par `getSignatureStatuses`, ou poser le kill switch.
  - À l'arrêt, refuser les ordres encore en file (drapeau « stopping » relu sous le verrou) et attendre l'ordre en vol ; s'il reste en vol, kill switch et CRITICAL.
  - C'est aussi le critère 6 du contrat (« rapports de réconciliation »), qui n'est tenu que de forme.

### M4. `brotrading kill --flatten` ne peut jamais liquider sur Jupiter
- **Défaut.** `_execute_order` rejette tout ordre quand le fichier KILL existe (`execution.py:234-236`). Pourtant le RiskGuard laisse passer les ordres qui réduisent l'exposition (`risk.py:108-110`), et la liquidation par tranches du lot 2 compte sur ce passage.
- **Preuve.** `test_defect_kill_flatten_cannot_sell_on_jupiter`. Après un achat, KILL est posé avec `flatten=True`. On voit `liquidation des positions demandée` puis `rejeté par la plateforme : kill switch posé` une fois par seconde (6 en 6 s), et aucun `/order` de vente.
- **Correction.** Laisser passer une vente qui réduit une position tenue quand `kill.flatten` est vrai. L'information doit venir de la stratégie (tag d'ordre) ou d'une vérification de position dans le client. Ajouter l'oracle.

---

## Mineurs

1. **429 : `x-ratelimit-reset` ignoré.** La doc Jupiter (`portal/rate-limits.mdx`) documente `x-ratelimit-reset`, un horodatage Unix, et pas `Retry-After`. `http.py:168,200` ne lit que `Retry-After`. `test_defect_x_ratelimit_reset_ignored` donne un nouvel essai 0,55 s après un 429 qui annonçait une libération à +5 s. Avec une fenêtre glissante de 60 s, `READ_ATTEMPTS=6` abandonne après environ 15 s, et un `/order` d'exécution est alors rejeté. L'oracle IT-07 valide un en-tête non documenté (R-001). La doc dit aussi qu'il n'y a pas de pénalité après un 429 : l'impact est donc limité à des essais perdus. Correction : lire `x-ratelimit-reset`, et garder `Retry-After` en repli.
2. **Signature de transaction inutilisable sur les routes RFQ.** Selon la doc, le teneur de marché JupiterZ co-signe après `/execute` (`swap/order-and-execute.mdx:183-184,337`, `swap/jupiterz/index.mdx:8`). L'index 0 est donc vide au moment de signer. `_transaction_id` (l. 56-63) renvoie alors la signature par défaut, `1111…`, que le message CRITICAL donne au lecteur humain. La doublure fait pré-signer le teneur dès `/order`, ce qui n'est pas fidèle à la doc et masque le problème.
3. **Une seule resoumission immédiate.** La doc permet de resoumettre pendant 2 minutes pour connaître le statut. Le contrat impose une seule resoumission, mais avec un délai client de 15 s, chaque lenteur de Jupiter finit en kill switch. Suggestion : relancer le sondage jusqu'à l'expiration du blockhash, puis lever le doute par RPC (voir B2).
4. **O-059 annoncé « test unitaire du lot » : absent** (`tests/unit/` est vide). Mon scénario `test_rpc_down_at_start_blocks_orders` montre un comportement sûr : aucun `/order`, et `ERROR … aucun ordre tant que l'état du compte n'est pas connu`. Le comportement n'est cependant pas gelé.
5. **Précision des soldes.**
   - `Money(float(amount), unit)` (`execution.py:154`) perd des unités : `98765432.987654321 SOL` devient `98765432.987654336`.
   - Au-delà de ±17 014 118 346 046, `Money` lève une `ValueError` qui n'est pas une `RpcError`. Elle fait échouer `_connect` ou tue en silence `_refresh_loop`.
   - Correction : passer par `Money.from_str` ou un `Decimal`, et capturer toute exception.
6. **Devises globales écrasées.** `currency()` (`instruments.py:89`) réenregistre toute devise Nautilus. Un jeton déclaré `EUR` fait passer `EUR` de `2 FIAT` à `5 CRYPTO` (vérifié). Un jeton déclaré peut aussi remplacer SOL ou USDC intégrés (`instruments.py:228-229`). Deux jetons au même mint se marchent dessus dans `rpc.balances` (`by_mint`, `rpc.py:54,58`), et un alias du mint SOL fait passer SOL à 0.
7. **`markets jupiter`** propose de coller le premier résultat, même non vérifié. Sa clé (`_config_key`) peut porter le nom d'un jeton intégré, par exemple un faux « SOL ». Un avertissement existe, mais l'extrait reste dangereux. Mieux : préférer `isVerified` et refuser une clé qui masque un jeton intégré.
8. **Fill aux montants cotés** si `/execute` annonce un succès sans montants (`execution.py:328-331`). La position peut alors dépasser le réel, et la vente suivante échouer (`errorCode 1`). Mieux : relire les soldes par RPC ou utiliser `swapEvents`.
9. **`max_requests_per_sec` jusqu'à 50 accepté** alors que l'offre gratuite donne 1 req/s. L'avertissement ne part que sans clé (`__init__.py:84-91`).
10. **Tâches asyncio.** Les tâches annulées dans `_disconnect` (exécution et données) ne sont pas attendues. `SharedHttp.release` peut fermer le client sous une requête en vol, ce qui mène à B3.
11. **Doute (non vérifiable ici).** Le journal Rust de Nautilus n'est pas masqué (`logs.py:7`). Les raisons de rejet contiennent `_error_text`, qui ne masque que des motifs. Si Jupiter renvoyait la clé API dans un corps d'erreur 401, elle sortirait sur la console. Je n'ai pas pu voir le corps réel d'un 401.

## Ce qui est conforme (vérifié)

- **`GET /swap/v2/order`** :
  - envoie `inputMint`, `outputMint`, `amount` (chaîne en plus petites unités), `taker` et `slippageBps` (entier), conformément à `swap.yaml:174-214` ;
  - n'envoie pas de taker pour coter (IT-07) ;
  - laisse `maxSupportedTransactionVersion` absent, soit v0, cohérent avec le refus d'un message qui n'est pas v0 ;
  - traite `transaction: ""` avec `errorCode` comme un rejet qui relaie la raison.
- **`POST /swap/v2/execute`** : le corps est `{signedTransaction, requestId}` (`swap.yaml:706-718`). Les mêmes octets sont resoumis, sans second `/order` (IT-08, mutant M07 tué).
- **Montants réels** : `totalInputAmount` et `totalOutputAmount` sont préférés, comme le recommande la doc (`order-and-execute.mdx`, « Use totalInputAmount and totalOutputAmount… »).
- **Codes `/execute`** :
  - -1 au premier envoi est classé définitif ; c'est correct, car rien n'a été diffusé.
  - -1000, -1001, -2000, -2001, 5xx, réseau et statut absent sont classés ambigus ; c'est correct.
  - -1002, -1003, -1004, -2002 et -2004 sont classés définitifs au premier envoi ; c'est raisonnable, car ils précèdent la diffusion. Seul problème : la resoumission (B2).
- **Signature** : elle est posée à l'index du wallet trouvé par sa clé publique, et les autres signatures sont gardées (IT-08, mutant M13 tué).
- **Secrets** :
  - `x-api-key` ne part que dans l'en-tête ;
  - le journal `httpx` est au niveau WARNING ;
  - `RpcError` ne contient pas l'URL ;
  - une `rpc_url` portant une clé est refusée en config ;
  - `JupiterExecutionClient.__repr__` ne montre que l'adresse ;
  - `repr(Keypair)` ne contient pas la clé : vérifié, il ne montre que la clé de vérification ;
  - la clé passe par fermeture, et aucune config Nautilus ne la porte ;
  - les clés enregistrées sont masquées dans les journaux Python.
- **Débit** :
  - un limiteur partagé entre données et exécution (`SharedHttp`), avec un verrou FIFO et aucune rafale (IT-07) ;
  - `/execute` a son propre limiteur, comme son quota chez Jupiter ;
  - les essais sont bornés.
- **Nautilus v2** : `submission_recovery_policy` vaut `RETAIN_UNRESOLVED` par défaut (vérifié). Le moteur ne passe donc pas en rejeté, localement, un ordre en vol.

## Mutants (copie de `src/`, appliquée via `PYTHONPATH`, oracles gelés IT-07 / IT-08)

Commande : `scratchpad/mutants/run_mutants.sh` (fabrique : `make_mutants.py`). Les journaux sont dans `scratchpad/mutants/<mutant>.log` et le bilan dans `scratchpad/mutants/summary.txt`. Chaque mutant est passé aux tests concernés, indiqués dans le tableau.

| Mutant | Changement | Tests lancés | Issue |
|---|---|---|---|
| M01 | contrôle des mints supprimé (`execution.py:305-307`) | IT-08 complet (10) | **survit** (10 passed) |
| M02 | contrôle « wallet signataire » supprimé (l. 317-318) | IT-08 `order_not_safe` ×3 | **survit** : `signers.index()` lève une exception, que le `except Exception` transforme en rejet. Le test `foreign` ne distingue pas les deux chemins. |
| M03 | code -1 toujours « définitif », même à la resoumission (l. 86) | IT-08 ambigus et définitifs (5) | **survit** (aucun oracle « ambigu puis -1 ») |
| M04 | tout `status: Failed` est « définitif » (l. 95) | IT-08 ambigus et définitifs (5) | **survit** : -1000 « failed to land » serait rejeté et la stratégie rachèterait. Aucun oracle sur un `Failed` hors liste. |
| M05 | fill sur `inputAmountResult`/`outputAmountResult` plutôt que `total*` | IT-08 nominal | **survit** (la doublure rend des valeurs égales) |
| M06 | fill aux montants cotés | IT-08 nominal | tué (`'13333333' == '13293334'`) |
| M07 | nouveau `/order` signé à la resoumission | IT-08 ambigus | tué |
| M08 | arrêt interne (`_halted`) supprimé, fichier KILL gardé | IT-08 ambigus | **survit** : l'arrêt « sans attendre le fichier KILL » promis par O-050 n'est pas testé (cas où le KILL ne peut pas s'écrire) |
| M09 | `to_units` arrondi vers le haut (risque de dépasser le montant demandé) | IT-08 nominal | **survit** (montants ronds) |
| M10 | Token-2022 ignoré dans les soldes | IT-08 `account_state` | **survit** |
| M11 | `/execute` partage le limiteur des lectures | IT-07 débit ×3, IT-08 nominal et ambigus | **survit** |
| M12 | pas de `generate_order_updated` après un achat en monnaie de cotation | IT-08 nominal | tué |
| M13 | signature posée à l'index 0 | IT-08 nominal | tué |
| M14 | kill switch non posé (seul l'arrêt interne reste) | IT-08 ambigus | tué |
| M15 | HTTP 400 classé ambigu | IT-08 définitifs | tué |
| M16 | `slippageBps` non envoyé | IT-08 nominal | tué (`KeyError: 'slippageBps'`) |
| M17 | `Retry-After` ignoré, recul exponentiel seul | IT-07 débit ×3 | **survit** : `Retry-After: 1` coïncide avec `_backoff(1) = 1,0 s`, et `Retry-After: 0` n'est contrôlé que par l'espacement minimal. Le respect de `Retry-After` n'est donc pas réellement testé. |

**Bilan : 10 survivants sur 17** (M01, M02, M03, M04, M05, M08, M09, M10, M11, M17), 7 tués. Les oracles tiennent bien le chemin nominal (montants réels, index de signature, slippage, pas de second `/order`). Ils ne tiennent ni la classification des issues hors des quelques codes choisis, ni les contrôles avant signature, ni le respect réel de l'en-tête de débit. Ils ne couvrent pas non plus les constats B1 à B3 et M1 à M4 : chacun passe les 21 oracles gelés à HEAD.

**Renforts d'oracles proposés** (D-016, à geler avant correctifs) :
- un `/execute` lent : un seul swap par intention (B1) ;
- `timeout` puis `failed:-2003`, et `500` puis `400:-2` : kill switch, aucun second `/order` (B2) ;
- une exception après l'envoi : kill switch (B3) ;
- une transaction avec instruction ajoutée : refus de signer (M1) ;
- `failed:6001` : rejet sans kill ; 429 ×8 sur `/execute` : sans kill (M2) ;
- un arrêt pendant `/execute` : kill switch ou trace durable, et aucun envoi après l'arrêt (M3) ;
- `kill --flatten` : vente envoyée (M4) ;
- un 429 avec `x-ratelimit-reset` seul, et un `Retry-After` distinct du recul (par exemple 3 s) ;
- `failed:-1000` (ambigu) ; `-1` après un premier envoi ambigu ;
- `totalOutputAmount` différent de `outputAmountResult` ;
- un jeton Token-2022 ;
- un `/order` sans `inputMint`, ou avec un autre mint.

## Ce que je n'ai pas pu vérifier

- Le comportement réel de `/execute` à la resoumission : codes rendus après un premier envoi qui a atterri, délai de cache du `requestId`, forme du corps d'un 401. Tout appel réel est interdit ici (O-058, R-001). B2 repose sur l'absence de garantie dans la doc, pas sur une réponse réelle observée.
- Si Jupiter envoie `Retry-After` en plus de `x-ratelimit-reset` : la doc ne le mentionne pas.
- La forme exacte d'une transaction JupiterZ réelle (ordre des signataires, index 0 vide) : déduite de la doc, non observée.
- Le comportement de `getTokenAccountsByOwner` sur le RPC public sous charge, et ses quotas.
- Windows (CI) : non relancé.
