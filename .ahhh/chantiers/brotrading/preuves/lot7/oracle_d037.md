# Oracles de D-037 : rapport de l'écrivain

Brief : `.ahhh/chantiers/brotrading/preuves/lot7/brief_oracle_d037.md`. Branche `claude/loving-einstein-ag5cc1`,
HEAD `2cf9cc3` au début, `f417f4c` à la course rouge finale (oracles D-036 commités par une autre session à 07:34Z ;
les modules touchés par D-037 sont identiques à `2cf9cc3`). Rien n'est commité par moi ; aucun fichier existant du
dépôt n'est modifié par moi (les changements de `src/brotrading/venues/…` du `git status` viennent de la session
D-036).

## Livrables

- `tests/acceptance/test_d037_renfort.py` : 80 tests (paramétrages compris), ruff propre (110 colonnes),
  scan de secrets propre (`scripts/secret_scan.py`, `scan_text` sur le fichier). Aucune doublure séparée : les
  doublures (faux Firecrawl, faux proxy, `TA_Handler` qui lève l'exception de la bibliothèque, `SignalHub` qui
  lève, fournisseur de recherche bloqué) sont dans le fichier.
- `.ahhh/chantiers/brotrading/preuves/lot7/rouge_d037.txt` : la course rouge, une ligne par test.

## Courses

Toutes par `run_serial.sh`, `BROTRADING_KEYRING=memory`, `-p no:cacheprovider`.

| Course | Code | Résultat |
|---|---|---|
| rouge (code de la branche), 07:45Z | `src` de la branche | 60 failed, 19 passed, 1 skipped in 78.56s ; une première course (07:30Z) donne les mêmes statuts, sauf `test_06` (corrigé depuis, voir doutes) |
| vert, prototype jetable (×4) | `PYTHONPATH=<scratchpad>/d037/proto/src` | 79 passed, 1 skipped, quatre fois (76,7 à 80,4 s) ; trois sur la version finale du fichier |
| mutants de la relecture (gardes) | copie de HEAD (`d037/mut`) | 13 tués sur 14 ; M23 survit (voir doutes) |
| mises en œuvre fautives plausibles des points rouges | prototype muté (`d037/run_proto_mutants.py`) | 9 tuées sur 9 |

Le prototype (`scratchpad/d037/proto`, jamais dans le dépôt) est une mise en œuvre rapide de D-037 écrite
seulement pour vérifier que chaque oracle peut passer au vert, et sans instabilité. Ce n'est pas un livrable ni
une proposition de code.

Durée du fichier : ~80 s (rouge comme vert), sous la cible de 3 minutes. Les plus longs : point 12 (fenêtre de
10 s, ~11 s au vert), point 15 (nœud réel, ~10 s), points 16, 17, 29, 32 (nœuds réels, 3 à 6 s chacun).

## Les tests, ce que chacun prouve

Les numéros sont ceux du contrat D-037. « Garde » = le code actuel passe déjà ; le test fixe le comportement
et tue un mutant de la relecture.

### Webhook (vrais sockets sur 127.0.0.1)

| Test | Point | Prouve | Mutants / fautes tués |
|---|---|---|---|
| `test_01_beyond_16_connections_an_immediate_503_then_the_slots_come_back` | 1 | 16 connexions qui n'envoient que la ligne de requête ; la 17e reçoit 503 JSON (`ok: false`, `error`) en moins de 1,5 s (read_timeout 5 s), rien en file ; une fois les 16 fermées, un POST repasse en 200 en moins de 4 s | M-1 ; F5 (place jamais rendue) |
| `test_01_thread_count_stays_bounded_with_100_open_connections` | 1 | 100 connexions ouvertes : au plus 20 threads Python de plus (16 + marge) | M-1 (100 threads au rouge) |
| `test_02_request_line_and_headers_share_one_total_read_timeout` | 2 | une ligne d'en-tête toutes les 0,6 s, read_timeout 1 s : 408 ou fermeture en moins de 1,5 s depuis la connexion | M29 ; F2 (délai renouvelé à chaque ligne) |
| `test_03_headers_over_16_kib_are_refused_with_431_without_waiting` | 3 | ~20 Kio d'en-têtes sans ligne vide finale : 431 en moins de 2 s (read_timeout 5 s), donc sans attendre la suite | M-1 |
| `test_03_complete_request_with_18_kib_of_headers_is_431` | 3 | requête complète avec 18 Kio d'en-têtes : 431, rien en file | M-1 |
| `test_03_guard_12_kib_of_headers_are_still_served` | 3 (garde) | 12 Kio d'en-têtes : 200 (budget pas trop bas) | — |
| `test_04_body_one_byte_every_0_6_s_gets_408_in_under_1_5_s` | 4 (garde) | corps à un octet / 0,6 s : 408 en moins de 1,5 s | M04 |
| `test_05_secret_is_compared_by_hmac_compare_digest_on_200_and_401` | 5 (garde) | espion sur `hmac.compare_digest` (et sur `webhook.compare_digest` s'il existe) : appelé avec le secret attendu (str ou bytes) sur 200 et sur 401 | M01 |
| `test_06_a_new_server_starts_at_once_on_the_same_port_after_a_served_post` | 6 (POSIX) | POST servi, réponse lue jusqu'à la fermeture (le serveur ferme le premier : TIME_WAIT côté serveur), `stop()`, nouveau `WebhookServer` sur le même port : `start()` réussit et sert un 200 | M-3 |
| `test_06_windows_listening_socket_cannot_be_hijacked_with_so_reuseaddr` | 6 (Windows) | un socket avec `SO_REUSEADDR` ne peut pas se lier au port d'écoute (effet de `SO_EXCLUSIVEADDRUSE`), en boîte noire | sauté ici |
| `test_07_lone_surrogate_secret_is_a_clean_401` | 7 | `"secret": "\ud800"` : 401 JSON, WARN « secret invalide », ni `Traceback` ni `UnicodeEncodeError` sur stderr (capfd), rien en file | m-1 |
| `test_08_malformed_requests_get_a_json_error_that_never_echoes_the_input` ×4 | 8 | méthode `FOO<script>MARQUEUR`, version `HTTP/MARQUEUR`, ligne de 5 mots, URI de 70 000 octets : corps JSON `{"ok": false, "error": <texte non vide>}`, pas de HTML, aucun marqueur dans la réponse entière (ligne de statut comprise), pas de phrase anglaise de `http.server` | m-2 |
| `test_09_expect_100_continue_is_never_sent_before_a_refusal` ×2 | 9 | `Expect: 100-continue` : `Content-Length: 70000` → 413 sans « 100 Continue » ; autre chemin → 404 sans « 100 Continue » | m-3 |
| `test_09_guard_expect_100_continue_still_delivers_a_valid_alert` | 9 (garde) | une alerte valide avec Expect reçoit 200 (corps envoyé après 0,5 s, comme curl) | — |
| `test_10_one_non_empty_target_is_enough` ×2 | 10 | `instrument` vide et `symbol` valide (et l'inverse) : 200, le signal porte le champ valide, l'INFO « reçue » le nomme | m-4 |
| `test_11_nan_and_infinity_are_400` ×3 | 11 | `NaN`, `Infinity`, `-Infinity` : 400, rien en file | m-5 |
| `test_11_control_characters_in_routing_fields_are_422` ×6 | 11 | LF, DEL, CR, NUL, TAB, ESC au milieu de `action`, `instrument`, `symbol` ou `strategy` : 422 | m-5 |
| `test_12_a_flood_of_401_gives_one_warn_per_10_s_window_with_the_count` | 12 | premier refus : 1 WARN tout de suite ; 50 refus en moins de 5 s : toujours 1 WARN ; un refus 10,5 s après le premier : 1 ou 2 WARN de plus, dont un qui porte 49, 50 ou 51 | m-17 ; F6 (WARN sans le nombre) |
| `test_13_short_or_blank_secret_is_refused_by_the_server_itself` ×3 | 13 | 15 caractères, 16 espaces, 15 caractères entourés d'espaces : `ValueError` à la construction, message sans le secret | m-18 |
| `test_13_empty_host_is_refused` ×2 | 13 | `host=""` et `"   "` : `ValueError` | m-18 |
| `test_13_guard_a_16_character_secret_is_accepted` | 13 (garde) | 16 caractères acceptés | — |
| `test_14_unexpected_exception_is_a_warn_with_its_type_only_never_a_trace` | 14 | `SignalHub` dont `put_signal` lève `RuntimeError("MARQUEUR…")` : WARN qui contient `RuntimeError` et jamais le message, rien sur stderr | m-20 |

### Nœud réel (`brotrading run`, papier, FAKE)

| Test | Point | Prouve | Mutants / fautes tués |
|---|---|---|---|
| `test_15_webhook_stops_accepting_before_the_node_stops_and_counts_undelivered_alerts` | 15 | stratégie suspendue par une erreur (`max_strategy_errors: 1`), 2 alertes acceptées restent en file ; `on_stop` écrit un drapeau puis dort 3 s ; une alerte envoyée pendant `on_stop` reçoit 503 ou un refus de connexion, jamais 200 ; à la fin, une ligne WARNING « 2 alerte(s) non livrée(s) » | m-6 ; F7 (webhook arrêté après le nœud) |
| `test_16_disabled_webhook_opens_no_port_and_the_bot_runs` | 16 (garde) | `enabled: false` avec un secret valide : port jamais ouvert pendant la course (sonde toutes les 0,1 s), le bot tourne | M16 |
| `test_16_port_already_taken_is_an_error_and_the_bot_runs` | 16 (garde) | port en écoute ailleurs : ligne ERROR qui parle du webhook, le bot tourne, code 0, pas de trace | M24 |
| `test_16_31_exposed_host_warns_and_webhook_and_pools_stop_with_the_node` | 16, 31 (garde) | `brotrading.cli.main(["run", …])` dans un sous-processus : WARN « exposé au réseau » pour `0.0.0.0` ; après le retour de `main()`, dans le même processus : port fermé, aucun des threads nés pendant la course (webhook, pools TA et recherche) encore vivant | M15, M22, M25 |

### Stratégie

| Test | Point | Prouve | Mutants / fautes tués |
|---|---|---|---|
| `test_17_strategy_without_name_receives_alerts_addressed_to_its_registry_name` | 17 | `strategies/ma_strat.py` sans `name`, `strategy: ma_strat` : `{"strategy": "ma_strat"}` livrée, `{"strategy": "autre"}` ignorée avec l'INFO « ignorée … autre », jamais « destinée à la stratégie ma_strat » | M-2 ; F8 |
| `test_18_strategy_without_services_never_loses_a_research_result_silently` | 18 | stratégie construite sans services dans un `LiveNode` monté à la main (transport httpx factice) : `on_research` reçoit le résultat, ou `self.research` / `.health()` lève une erreur dont le message parle de « recherche » ou de « services » | m-19 |

### Analyse technique (`FETCH` ou `tradingview_ta.TA_Handler` remplacés)

| Test | Point | Prouve | Mutants / fautes tués |
|---|---|---|---|
| `test_19_failing_source_is_read_at_most_once_per_minimal_ttl` | 19 (garde) | `ttl_secs: 4.9` refusé par la config ; `TaProvider.from_config` avec `ttl_secs: 5` ; source en erreur, `latest` toutes les 5 ms pendant 1 s : 1 appel, jamais plus de 50 ms, un seul WARN | M10 |
| `test_19_warn_once_per_outage_and_info_on_recovery` | 19 (garde) | panne ×3, retour, panne (ttl 0,3 s) : journal exactement WARN, INFO, WARN | M27, M28 |
| `test_20_rate_limit_or_5xx_pauses_every_key_with_backoff` ×2 | 20 | 20 symboles, `TA_Handler` qui lève l'`Exception` de la bibliothèque (« HTTP status code: 429. » ou 503), ttl 1 s, `latest` sur tous toutes les 50 ms pendant 3 s : moins de 20 appels au total | m-7 ; F1 (pause vérifiée seulement à la mise en file : 20 appels) |
| `test_21_a_reading_waiting_for_a_worker_is_not_declared_late` | 21 | deux lectures bloquées 2,6 s prennent les 2 threads ; la 3e clé, en file, n'est jamais « indisponible » et finit « ok » | m-8 |
| `test_21_after_a_timeout_one_retry_after_ttl_and_the_abandoned_result_is_ignored` | 21 | timeout 0,3 s, ttl 2 s : un nouvel essai, un seul (2 lectures en tout), au moins 1,8 s après le début, qui rend « ok » ; le résultat de la lecture abandonnée (SELL), libéré après, est ignoré | m-8 ; F4 (nouvel essai dès le délai dépassé) |
| `test_22_thread_start_failure_makes_latest_unavailable_and_not_stuck` | 22 | `Thread.start` qui lève : `latest` ne lève pas, rend « indisponible » avec une raison ; une fois `start` rétabli, « ok » en moins de 3 s (ttl 0,3 s) | m-9 |
| `test_22_close_does_not_raise_after_a_thread_start_failure` | 22 | après un `start` raté, `close()` ne lève pas | m-9 |
| `test_23_reading_dicts_cannot_alter_the_next_reading` | 23 | affectation, `clear()` sur `indicators` et `summary` (erreur tolérée) : la lecture suivante garde RSI 55,5 et BUY 12 | m-10 |
| `test_24_exchange_and_symbol_case_does_not_split_the_key` | 24 | `binance:SOLUSDT`, `BINANCE:solusdt`, `Binance:SolUsdt`, `SOLUSDT` : une seule lecture | m-11 ; F9 (bourse seule non normalisée) |
| `test_25_an_error_after_an_ok_reading_is_not_masked` | 25 (garde) | ok puis erreur : « indisponible » avec la raison, et pas la vieille lecture ok | M17 |

### Recherche

| Test | Point | Prouve | Mutants / fautes tués |
|---|---|---|---|
| `test_26_local_firecrawl_goes_direct_never_through_the_system_proxy` ×2 | 26 | `HTTP_PROXY` et `HTTPS_PROXY` vers un faux proxy local, toute variable `*_proxy` / `no_proxy` retirée, vrai transport httpx : Firecrawl sur `127.0.0.1` ou `localhost` reçoit `GET /health/liveness` avec la clé, le proxy ne reçoit rien | M-4 |
| `test_26_guard_external_firecrawl_still_uses_the_system_proxy` ×2 | 26 (garde) | `http://firecrawl.example.invalid` : le proxy reçoit `GET http://…/health/liveness` ; en https : `CONNECT firecrawl.example.invalid:443` (D-021), sans réseau réel | — |
| `test_27_redirect_or_503_with_a_json_object_is_a_research_error` ×9 | 27 | 302, 307 (avec `Location` vers un autre hôte) et 503 `{"status": "down"}`, sur `health`, `scrape`, `search` : `ResearchError` qui nomme Firecrawl et le statut, redirection jamais suivie | m-13 ; M26 (cas 503, gardes) |
| `test_28_firecrawl_url_with_credentials_is_refused_by_config_validation` ×2 | 28 | `BroConfig` refuse `http://utilisateur:mdp@…` et `http://jeton@…` ; les messages de validation (`errors()[*].msg`) ne contiennent pas le mot de passe | m-14 |
| `test_28_config_check_names_the_field_and_never_echoes_the_password` ×2 | 28 | `brotrading config check` : code 2, nomme `firecrawl_url`, ne recopie pas le mot de passe (`user:mdp@` est déjà refusé par la détection de secrets : garde) | m-14 |
| `test_29_firecrawl_key_with_a_control_character_is_never_sent_nor_echoed` ×2 | 29 | clé avec `\n` ou `\x1b` contre un faux Firecrawl local : refus à la construction, ou `ResearchError` à l'appel, sans recopier la clé ; la clé n'est jamais envoyée | m-15 |
| `test_29_node_refuses_a_firecrawl_key_with_a_control_character_at_load` | 29 | `BROTRADING_FIRECRAWL_API_KEY` avec `\n` : un message au chargement nomme `firecrawl_api_key` (ou « clé Firecrawl »), la clé n'apparaît ni dans la sortie ni dans `brotrading.log`, elle n'est jamais envoyée, pas de trace | m-15 |
| `test_30_at_most_32_pending_research_requests_beyond_that_an_immediate_failure` | 30 | `max_parallel=1`, fournisseur bloqué, 50 demandes : chaque appel rend en moins de 50 ms, 17 ou 18 résultats `ok=False` « trop de recherches en attente » arrivent tout de suite, au plus 2 WARN ; une fois débloqués, les 32 ou 33 autres arrivent `ok=True` | m-12 ; F3 (un WARN par refus) |
| `test_31_full_hub_warns_that_a_research_result_is_lost` | 31 (garde) | `SignalHub(maxsize=1)`, 3 résultats : WARN « résultat de recherche perdu (file pleine) » | M18 |
| `test_32_env_secret_is_masked_when_the_vault_cannot_be_opened` | 32 | `SecretStore()` lève `SecretStoreError` (sous-processus), `brotrading run` : la clé Firecrawl de l'environnement, écrite au journal par la stratégie, n'apparaît ni dans la sortie ni dans `brotrading.log` | m-16 |
| `test_32_env_secret_is_masked_and_the_bot_runs_when_the_vault_fails` | 32 | coffre `keyring` en échec (`PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring`) : le bot tourne (code 0), la clé est masquée, pas de trace | constat neuf (voir plus bas) |

### Divers

| Test | Point | Prouve |
|---|---|---|
| `test_33_guard_config_and_ta_accept_the_same_intervals` | 33 (garde) | chaque intervalle de `signals.ta.INTERVALS` est accepté par la config et par `TaProvider` ; `3h`, `1w`, `1y`, `2d`, `""` refusés par les deux |
| `test_33_ta_intervals_are_written_in_one_place_only` | 33 | analyse statique (ast) du paquet importé : une seule liste littérale (tuple, liste, ensemble ou `Literal[...]`) contient les intervalles (rouge : `config.py:299` et `signals/ta.py:35`) |

## Mutants de la relecture

Rejoués avec les remplacements de `review-lot7/exp/mutants.py`, sur une copie de HEAD (les modules visés n'ont
pas changé depuis `29429af`) : `scratchpad/d037/run_mutants.py`, résultats dans `d037/mutants.out`.

- Tués par les gardes : M01 (`test_05`), M04 (`test_04`), M10 (`test_19_failing…`, 194 appels en 1 s), M15
  (`test_16_31`, port encore ouvert), M16 (`test_16_disabled…`), M17 (`test_25`), M18 (`test_31`), M22
  (`test_16_31`, threads `brotrading-research-*` et `brotrading-ta-*` vivants), M24 (`test_16_port…`, trace),
  M25 (`test_16_31`), M26 (`test_27 … 503`), M27 et M28 (`test_19_warn…`).
- M29 (aucun délai sur les en-têtes) : le code actuel est déjà de cette famille (délai par `recv`), `test_02` est
  rouge ; F2 (délai renouvelé par ligne) est tué au vert.
- M23 (`stop()` sans `server_close()`) : survit à `test_16_31` (sur la copie de HEAD) et à `test_06` (sur le prototype). Probablement équivalent
  sous CPython, comme la relecture le pensait : `stop()` lâche la dernière référence au serveur, le ramasse-miettes
  ferme le socket.
- M19 (valeurs brutes dans l'INFO) : n'est plus atteignable une fois le point 11 en place (les caractères de
  contrôle sont refusés en 422 avant l'INFO) ; non visé.
- M20 (413 dès 65 536 octets) et M30 (threads non démons) : hors de D-037, non visés.

Fautes plausibles des points rouges, injectées dans le prototype (`d037/run_proto_mutants.py`) : F1 à F9 ci-dessus,
toutes tuées.

## Précisions de contrat tranchées

1. **Point 1** : « servies » = acceptées et en cours de traitement ; mesuré avec 16 connexions qui n'envoient que la
   ligne de requête. « Immédiate » = moins de 1,5 s avec `read_timeout` 5 s. Threads bornés : au plus 20 threads
   Python de plus (16 + 4 de marge) pour 100 connexions. Les places doivent revenir quand les clients ferment.
2. **Point 2** : le chronomètre part à la connexion ; 408 ou fermeture acceptés ; plafond d'observation 5 s.
3. **Point 3** : 431 attendu aussi pour des en-têtes non terminés (preuve du « sans lire plus » : réponse en moins
   de 2 s alors que `read_timeout` vaut 5 s). Garde à 12 Kio pour qu'un budget trop bas ne passe pas. Le client doit
   recevoir le 431 : un serveur qui ferme avec des octets non lus doit vider la connexion (comme `_reply_and_linger`).
4. **Point 8** : statut non imposé (400, 414, 431, 501…) ; la réponse entière, ligne de statut comprise, ne doit
   contenir ni la méthode, ni l'URI, ni la version reçues ; corps JSON, pas de HTML, pas de message anglais de
   `http.server`. Une réponse sans ligne de statut (forme HTTP/0.9) est lue comme un corps seul.
5. **Point 10** : testé dans les deux sens (instrument vide ou symbol vide). L'oracle gelé IT-13 (`instrument: ""`
   seul → 422) reste compatible.
6. **Point 11** : caractère de contrôle placé au milieu de la valeur (pour qu'un `strip()` ne change rien) ; TAB
   compte (code 9). `1e999` (qui donne `inf` sans le mot `Infinity`) n'est pas couvert : hors du texte du contrat.
7. **Point 12** : le WARN « avec le nombre » peut arriver au refus suivant ou par minuterie ; le test accepte 1 ou
   2 WARN après la fenêtre et cherche 49, 50 ou 51 dans l'un d'eux. Coût : 10,5 s d'attente.
8. **Point 13** : le message de la `ValueError` ne doit pas recopier le secret.
9. **Point 14** : l'exception imprévue est provoquée par une `SignalHub` (sous-classe) dont `put_signal` lève ; la
   réponse HTTP n'est pas imposée.
10. **Point 15** : faisable sur un vrai `brotrading run --duration` sans fragilité : la stratégie est suspendue (une
    erreur, `max_strategy_errors: 1`) pour garder des alertes en file, et `on_stop` écrit un drapeau puis dort 3 s
    pour ouvrir la fenêtre d'arrêt. Motif du WARN : `N alerte(s) non livrée(s)` ou `N alertes non livrées`, au
    niveau WARNING, N = 2. Seul l'arrêt par `--duration` est testé (pas SIGTERM ni Ctrl+C).
11. **Point 16** : « port libre après la fin de `brotrading run` » est trivial dans un sous-processus (la sortie du
    processus libère tout) ; il est donc testé dans le processus, après le retour de `cli.main()`. `0.0.0.0` sur
    tous les systèmes, comme le contrat (voir doutes pour Windows).
12. **Point 18** : deux issues acceptées, comme le contrat : résultat reçu par `on_research` (ok ou non), ou erreur
    levée dont le message parle de « recherche » ou de « services » (heuristique pour « clair, en français »).
13. **Point 19** : le ttl minimal est lu par la config (`ttl_secs: 5` ; 4,9 refusé). Le second test passe un ttl de
    0,3 s au constructeur, comme l'oracle gelé IT-14 le fait déjà.
14. **Point 20** : « pas 20 appels par ttl » vérifié sur le total : moins de 20 appels en 3 ttl. Aucune exigence sur
    la durée de la pause ni sur le retour (la base du recul n'est pas fixée par le contrat).
15. **Point 21** : « au bout de ttl » accepte les deux lectures plausibles (ttl compté depuis le « délai dépassé »,
    soit 3,3 s, ou depuis le début plus le délai, soit 2,3 s) : borne basse 1,8 s, qui exclut un essai dès le délai
    dépassé (1,3 s). « Un seul nouvel essai » = exactement 2 lectures dans la fenêtre observée.
16. **Point 26** : sans registre Windows ici, le proxy du système est simulé par les variables d'environnement,
    comme la relecture l'a fait.
17. **Point 28** : l'URL avec un seul jeton (`http://jeton@hôte`) compte comme « avec identifiants ». Le message est
    contrôlé dans `errors()[*].msg` de pydantic et dans la sortie de `config check` ; `str(ValidationError)` de
    pydantic recopie l'entrée par construction, il n'est pas contrôlé.
18. **Point 29** : au niveau de l'adaptateur, refus à la construction ou `ResearchError` à l'appel (la fuite est le
    vrai danger) ; au niveau du nœud, un message au chargement est exigé (il nomme `firecrawl_api_key` ou dit « clé
    Firecrawl »), sans imposer que le bot continue (code de sortie non vérifié).
19. **Point 30** : « en attente » peut compter ou non la requête en cours : 32 ou 33 acceptées sur 50 avec
    `max_parallel=1`. « WARN regroupés » = au plus 2 WARN pendant la rafale.
20. **Point 32** : « coffre indisponible » testé de deux façons. La seconde (coffre `keyring` en échec, le cas réel
    d'un Gestionnaire d'identification ou d'un Secret Service en panne) exige aussi que le bot tourne : à garder ou
    à retirer par l'auteur avant le gel (voir le constat ci-dessous).
21. **Point 33** : non observable en boîte noire ; analyse statique (ast, pas de recherche de texte : les docstrings
    ne comptent pas), plus une garde de comportement.

## Constat hors relecture

`brotrading run` plante quand le coffre `keyring` est en erreur à la lecture : `node.py:64`
(`store.get(SOLANA_KEY)`, hors du `try`) laisse passer `SecretStoreError` ; trace, code 1. Reproduit avec
`PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring` et `BROTRADING_KEYRING` vide. Le message de l'erreur dit
pourtant « utilisez les variables d'environnement BROTRADING_<NOM> ». `test_32_…_when_the_vault_fails` le fixe.

## Doutes

- **Non testable ici** : `SO_EXCLUSIVEADDRUSE` (test Windows sauté sous Linux) ; proxy du registre Windows (M-4). Une
  mise en œuvre qui poserait `NO_PROXY` dans `os.environ` passerait `test_26` mais, sous Windows, ferait ignorer le
  proxy du registre par `urllib.request.getproxies()` pour tous les hôtes (D-021) : à vérifier en relecture.
- **Windows** : `test_16_31` lie `0.0.0.0` (`noqa: S104`). Sur un poste Windows, la première fois, le Pare-feu peut
  afficher son invite pour `python.exe` (le test passe quand même : la connexion locale ne dépend pas de la
  réponse). La CI Windows n'est pas interactive. `test_06` (POSIX) est sauté sous Windows : avec
  `SO_EXCLUSIVEADDRUSE`, un redémarrage pendant TIME_WAIT peut y échouer, et le contrat ne le demande que sous POSIX.
- **`test_26` en cas de faute** : un hôte externe envoyé en direct déclencherait une résolution DNS de
  `firecrawl.example.invalid` (domaine réservé, jamais résolu) ; aucun appel sinon.
- **Couplages** : `test_05` remplace `hmac.compare_digest` (une comparaison par un autre module, par exemple
  `secrets.compare_digest`, ne serait pas vue) ; `test_18` dépend de l'API `LiveNode.builder` de Nautilus 2.0.0rc10 ;
  `test_22` remplace `threading.Thread.start` le temps d'un appel ; `test_32` remplace `SecretStore.__init__` dans
  un sous-processus ; `test_16_31` suppose qu'aucun thread Python né pendant la course ne doit survivre (constaté :
  aucun avec le code actuel).
- **Chronométrés** (marges) : point 2 (0,5 s de marge sur 1 s, mesuré à 1,00 s au vert), point 4 (idem), point 1
  (1,5 s pour un 503 mesuré à quelques ms), point 21 (fenêtre de 0,5 s pour voir la faute de file d'attente ; aucune
  attente serrée au vert), point 12 (fenêtre de 10 s), point 15 (drapeau sur disque, `on_stop` de 3 s). Quatre
  courses vertes complètes sur le prototype, sans échec (07:31Z, 07:34Z, 07:37Z, 07:38Z), pendant que d'autres
  sessions travaillaient sur la machine ; deux courses rouges aux statuts identiques.
- **`test_06` (POSIX)** : vert à tort dans la première course rouge : le client fermait le premier (lecture
  arrêtée à la réponse complète), donc pas de TIME_WAIT côté serveur. Il lit maintenant jusqu'à la fermeture du
  serveur : rouge sur la branche (`Errno 98`), vert sur le prototype.
- **M23** : survivant, probablement équivalent (voir plus haut).
- **Point 15** : un arrêt par SIGTERM ou Ctrl+C n'est pas testé (seulement `--duration`) ; l'ordre est le même dans
  le contrat, mais le chemin de code peut différer (`_on_stop_signals`).
