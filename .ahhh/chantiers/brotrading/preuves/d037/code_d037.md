# Code de D-037 : rapport

Brief : `.ahhh/chantiers/brotrading/preuves/lot7/brief_code_d037.md`. Contrat : REGISTRE `### D-037` (33 points de
`preuves/lot7/brief_oracle_d037.md`, précisions de `preuves/lot7/oracle_d037.md`), sur `### D-033`.

## Branche et commits

- Worktree `/home/user/BroTrading/.claude/worktrees/agent-a72a7ce2547f66b17`, branche `worktree-agent-a72a7ce2547f66b17`.
- Le worktree a été créé sur `909eec5` (commit initial), pas sur `ff299bd` : la branche a été avancée en avance
  rapide (`git merge --ff-only ff299bd`, arbre propre, `909eec5` ancêtre de `ff299bd`), puis le travail est parti
  de `ff299bd`.
- Commits (sur `ff299bd`) :
  - `47fe842` d-037 : webhook borné (16 connexions, délai total, 16 Kio d'en-têtes), TA en pause commune,
    recherche bornée (10 fichiers de `src`) ;
  - `8951a77` d-037 : preuve verte (`.ahhh/chantiers/brotrading/preuves/d037/vert_d037.txt`).
- Rien n'est poussé. Aucun test ni aucune doublure modifiés (`git diff ff299bd -- tests` vide). Le prototype de
  l'écrivain des oracles (`scratchpad/d037/proto`) n'a pas été ouvert.

## Fichiers changés

`src/brotrading/signals/webhook.py` (réécrit en grande partie), `signals/ta.py`, `signals/hub.py`, `pool.py`,
`net.py`, `research/__init__.py`, `research/firecrawl.py`, `node.py`, `config.py`, `strategies/base.py`
(`BroServices`, propriété `research`, filtre `_bro_signal_for_me` seulement). Pas touchés : `rules.py`, `risk.py`,
`venues/`, `secrets.py` (pas nécessaire), `doctor.py`, la doc.

## Point par point

### Webhook (`signals/webhook.py`)

La requête est maintenant lue à la main par un gestionnaire `socketserver.BaseRequestHandler` : celui de
`http.server` lit les en-têtes sans délai total ni budget et répond en HTML en recopiant l'entrée. Le serveur
reste un `ThreadingHTTPServer` (D-015) dont seuls `process_request`, `server_bind`, `handle_error`,
`service_actions` et `server_close` sont remplacés. Toutes les réponses sont écrites d'un bloc
(`_response`) : JSON `{"ok": …}`, `Content-Length`, `Connection: close`, jamais l'entrée.

1. **16 connexions servies au plus** : `BoundedSemaphore(16)` pris sans attendre dans `process_request` (thread
   d'écoute). Sans place : 503 JSON écrit tout de suite par le thread d'écoute, `shutdown(SHUT_WR)`, puis le
   socket est vidé et fermé par `service_actions` (appelé à chaque tour de `serve_forever`), au plus 1 s et au
   plus 128 sockets en vidange : aucun thread de plus. La place est rendue dans le `finally` du thread de
   requête. `request_queue_size` passe à 64.
2. **Délai total** : une échéance `read_timeout` posée à l'acceptation (dans le thread d'écoute) ; un
   `_DeadlineReader` (`io.RawIOBase`) règle le délai du socket au temps restant avant chaque `recv`. Une seule
   échéance couvre ligne, en-têtes **et** corps (un client goutte-à-goutte ne la prolonge pas). 408 au-delà.
3. **Budget de 16 Kio** (`MAX_HEAD_BYTES`) pour ligne + en-têtes, compté ligne par ligne (`readline(reste + 1)`) :
   431 dès qu'il est dépassé, même en-têtes non terminés ; 414 si la ligne de requête seule le dépasse ; plus de
   100 en-têtes : 431. Toute réponse est suivie d'une vidange courte (`_drain`, 1 s), pour que le client la
   reçoive (pas de RST).
4. **Corps goutte-à-goutte** : couvert par l'échéance unique du point 2 (408 à `read_timeout`).
5. **`hmac.compare_digest`** appelé par attribut du module `hmac` (`hmac.compare_digest(candidat, attendu)`),
   sur 200 comme sur 401.
6. **Port** : `allow_reuse_address = os.name != "nt"` (POSIX : redémarrage immédiat malgré TIME_WAIT) ; sous
   Windows, `SO_EXCLUSIVEADDRUSE` posé dans `server_bind`, jamais `SO_REUSEADDR`. `server_bind` ne fait plus
   de résolution DNS inverse (`getfqdn`).
7. **Surrogate isolée** : secret reçu encodé en `utf-8` avec `surrogatepass` (le secret attendu aussi) : 401
   propre, WARN « secret invalide ».
8. **Requête mal formée** : méthode `[A-Z]{1,16}`, version `HTTP/1.0` ou `HTTP/1.1`, exactement trois mots, sinon
   400 « ligne de requête invalide » ; URI trop longue : 414. Réponses en JSON français, sans écho.
9. **`Expect: 100-continue`** : `100 Continue` envoyé seulement après les contrôles de chemin, de méthode, de
   `Content-Length` et de taille ; donc 404 ou 413 sans `100 Continue`.
10. **Un seul des deux suffit** : `instrument` ou `symbol` vide est toléré si l'autre est une chaîne non vide ; un
    type autre que chaîne (hors `null`) reste 422. La cible du INFO « reçue » est le champ valide.
11. **`NaN`, `Infinity`, `-Infinity`** : `json.loads(parse_constant=…)` qui lève, et `parse_float` qui refuse un
    nombre non fini (`1e999`) : 400. **Caractères de contrôle** (catégorie Unicode `Cc` : codes 0 à 31 et 127 à
    159) dans `action`, `instrument`, `symbol` ou `strategy` : 422. `strategy`, s'il est donné, doit être une chaîne.
12. **WARN regroupés** : `WarnWindow` (dans `signals/hub.py`), une fenêtre par statut HTTP : le premier refus part
    tout de suite, les suivants sont comptés pendant 10 s, le WARN suivant dit « (et N autre(s) refus HTTP 401
    depuis le message précédent) » ; `stop()` écrit le reste (`flush`).
13. **`WebhookServer`** refuse lui-même (`ValueError`, sans recopier le secret) un secret de moins de 16
    caractères après `strip()`, et un hôte vide. La config refuse aussi un `tradingview.webhook.host` vide.
14. **Exception imprévue** : rattrapée dans le gestionnaire (WARN avec le type seul, réponse 500 « erreur interne
    du récepteur ») et, en dernier recours, `_Server.handle_error` (type seul) : plus de trace sur stderr.
15. **Arrêt** : `WebhookServer.stop_accepting()` (drapeau `accepting`) ; `node._run` l'appelle à la demande
    d'arrêt (fin de `--duration`, SIGTERM/SIGHUP/SIGBREAK) **avant** `handle.stop()`, et à toute sortie de `_run`
    (Ctrl+C qui annule la tâche, nœud arrêté de lui-même). Dès lors : nouvelles connexions refusées en 503 par
    le thread d'écoute, et une requête déjà en cours reçoit 503 au lieu d'être déposée. Après `webhook.stop()`,
    `_report_undelivered` écrit le WARN « webhook TradingView : N alerte(s) non livrée(s) à la stratégie (arrêt
    du bot ou stratégie suspendue) » si la file n'est pas vide (`SignalHub.pending_signals()`). Le webhook n'est
    plus démarré si un signal d'arrêt est arrivé pendant la construction du nœud (m-6).
16. **Nœud** : comportement gardé (désactivé = aucun port ; port pris = ERROR et le bot tourne ; hôte exposé =
    WARN ; arrêté avec le nœud). En plus : `ValueError` du constructeur rattrapée (ERROR, le bot tourne).

### Stratégie (`strategies/base.py`, changements localisés)

17. `BroServices.strategy_name` (posé par le nœud : `prepared.strategy.name`, le nom du registre). Le filtre
    accepte le nom du registre et l'attribut `name` de la classe ; le nom de la classe Python seulement si aucun
    des deux n'est connu (stratégie créée à la main sans `name`).
18. `BroServices.hub` vaut par défaut une `SignalHub` neuve (`default_factory`) : une stratégie construite sans
    services a sa file, donc sa minuterie de vidange, et `self.research` (créée à la demande avec les valeurs par
    défaut de `ResearchConfig`) dépose ses résultats dans cette file : ils arrivent dans `on_research`. Si
    quelqu'un passe explicitement `BroServices(hub=None)`, `self.research` lève une `RuntimeError` en français
    (« recherche indisponible : services créés sans file … »).

### Analyse technique (`signals/ta.py`, `pool.py`)

19. Inchangé sur le fond (erreur : nouvel essai après `ttl` seulement ; WARN une fois par passage ; INFO au retour).
20. **Pause commune** après un HTTP 429 ou 5xx (statut lu dans `exc.response.status_code`, ou dans le texte
    « HTTP status code: NNN » de `tradingview_ta`) : `_pause_until` commun à toutes les clés, durée
    `max(ttl, 1 s) × 2^(n-1)` plafonnée à 15 min, remise à zéro à la première lecture réussie. La pause est
    vérifiée à la mise en file **et** au début réel de la lecture (une lecture déjà en file ne part pas). Un seul
    WARN par pause ; les clés retenues par la pause passent « indisponible » (raison : pause commune) sans WARN
    chacune.
21. `started` est noté au début réel de la lecture (dans le thread), `None` tant qu'elle attend en file. Au
    « délai dépassé » (début + `timeout_secs` + 1 s), la lecture passe « indisponible » et un seul nouvel essai
    est permis `ttl` plus tard ; un numéro de génération fait ignorer le résultat de la lecture abandonnée. Avant
    ce nouvel essai, un résultat tardif reste accepté (IT-14).
22. `DaemonPool.submit` rattrape l'échec de `Thread.start()` (rend False, ne garde que les threads lancés, relance
    les manquants au travail suivant) ; `close()` ne joint que les threads lancés et ne lève pas. `latest` rend
    alors « indisponible » (« lecture impossible à lancer (threads épuisés) ») et réessaie après `ttl`.
23. `TaReading.summary` et `.indicators` sont des `MappingProxyType` sur une copie (`__post_init__`).
24. Clé normalisée : bourse et symbole en majuscules, espaces retirés.
25. Gardé : l'erreur remplace la lecture ok.

### Recherche (`research/`, `net.py`, `config.py`, `node.py`)

26. `net.client` et `net.async_client` montent un transport direct (montage httpx à `None`) pour `localhost`,
    `127.0.0.1`, `[::1]` et l'hôte de `base_url` s'il est de bouclage (`127.0.0.0/8`, `*.localhost`) : ces montages
    par hôte passent avant ceux du proxy (`http://`, `https://`) tirés de l'environnement ou du registre Windows.
    Les hôtes externes gardent le proxy du système (D-021). Rien n'est écrit dans `os.environ`.
27. Toute réponse hors 2xx est une `ResearchError` ; un 3xx dit « redirection refusée (HTTP 302) » (redirections
    jamais suivies, comme avant).
28. Validateur de `research.firecrawl_url` : `@` dans la partie hôte refusé, message sans l'URL.
    `FirecrawlProvider` ne montre plus l'URL qu'expurgée de ses identifiants (repr, erreurs).
29. Clé Firecrawl hors ASCII visible (contrôle, espace, accent) : jamais envoyée ; `FirecrawlProvider.key_problem`
    est posé, chaque appel lève une `ResearchError` qui le dit sans recopier la clé, et le nœud écrit ce message
    en WARN au chargement (il nomme `firecrawl_api_key` et la variable `BROTRADING_FIRECRAWL_API_KEY`). En plus,
    une `httpx.LocalProtocolError` n'est plus recopiée dans l'erreur.
30. `Research` : au plus 32 requêtes acceptées non finies (en cours comprise) ; au-delà, identifiant rendu et
    résultat `ok=False` « trop de recherches en attente (32 au plus) » déposé aussitôt. WARN de refus, d'échec et
    de résultat perdu regroupés (`WarnWindow`) ; `close()` écrit le reste.
31. Gardé (WARN « résultat de recherche perdu (file pleine) », le premier toujours écrit) ; fermeture des pools
    TA et recherche dans un `try/finally` imbriqué.
32. `node._read_secret` / `_secret` enregistrent au masque toute valeur rendue, coffre absent compris (lecture de
    l'environnement). Coffre `keyring` en panne : `_load_secrets` ne plante plus (lecture du wallet rattrapée),
    un seul WARN avec le message du coffre, et le bot tourne sur les variables d'environnement.

### Divers

33. `signals.ta.INTERVALS` est la seule liste ; `config.TA_INTERVALS = Literal[INTERVALS]` (même validation,
    même message de pydantic).

## Courses

Toutes par `run_serial.sh`, `BROTRADING_KEYRING=memory`, `PYTHONPATH=<worktree>/src`, le `.venv` du dépôt
principal, `-p no:cacheprovider`, sous un seul verrou (script `scratchpad/d037_code/runs.sh`, sorties dans
`scratchpad/d037_code/out/`). Code = commit `47fe842` (aucun fichier de `src` modifié après 08:40:35Z).

| Course | Départ | Résultat |
|---|---|---|
| D-037, course 1 | 08:42:12Z | 79 passed, 1 skipped in 76.87s |
| D-037, course 2 | 08:43:29Z | 79 passed, 1 skipped in 76.03s |
| D-037, course 3 | 08:44:46Z | 79 passed, 1 skipped in 76.29s |
| `test_it13_tv_webhook.py` | 08:46:02Z | 28 passed in 32.60s |
| `test_it14_tv_ta.py` | 08:46:35Z | 8 passed in 12.21s |
| `test_it15_research.py` | 08:46:48Z | 12 passed in 13.07s |
| `test_it16_doctor.py` | 08:47:01Z | 55 passed in 7.40s |
| `test_it17_docs.py` | 08:47:09Z | 25 passed in 5.46s |
| `test_it04_strategies.py` | 08:47:15Z | 7 passed in 7.82s |
| `test_it06_paper_e2e.py` | 08:47:23Z | 3 passed in 14.66s |
| `test_it01_config.py` | 08:47:38Z | 10 passed in 0.45s |
| `test_it00_socle.py` | 08:47:39Z | 6 passed in 1.11s |

Le sauté est `test_06_windows_listening_socket_cannot_be_hijacked_with_so_reuseaddr` (Windows seulement). Une
course exploratoire (08:40:07Z) donnait déjà 79/1 ; `node.py` a été retouché pendant celle-ci (fermeture de la
porte du webhook aussi sur Ctrl+C), elle n'est pas comptée.

Contrôles : `ruff check --no-cache src tests scripts` propre ; `scripts/secret_scan.py --staged` : 0 constat sur
les deux commits. Ruff et le scan ont été lancés avec le `.venv` du dépôt principal (même interpréteur) plutôt que
par `uv run`, qui aurait créé et synchronisé un `.venv` dans le worktree.

Aucun test ne m'a paru faux : rien à signaler sur les oracles.

## Choix faits là où le contrat laissait de la latitude

- Une seule échéance pour toute la requête (ligne, en-têtes, corps), comptée depuis l'acceptation (D-033 ne
  parlait que du corps ; D-037 de la ligne et des en-têtes).
- Statuts des requêtes mal formées : 400 (ligne invalide), 414 (ligne trop longue), 431 (en-têtes), 411
  (`Transfer-Encoding` sans `Content-Length`), 500 (exception imprévue).
- Une vidange courte (1 s au plus) après **toute** réponse, succès compris : le serveur ferme toujours le premier
  sans RST.
- WARN regroupés par statut HTTP (webhook) et par nature (recherche) ; le nombre tu est donné au WARN suivant ou
  à l'arrêt (pas de minuterie).
- Point 15 : refus par 503 (porte fermée, port encore ouvert) plutôt que fermeture du port avant l'arrêt du nœud :
  `stop_accepting()` ne bloque pas la boucle du nœud, alors que `server.shutdown()` attend jusqu'à 0,2 s.
- Point 18 : la voie « ça marche » (file par défaut) plutôt que le refus ; refus clair seulement pour
  `hub=None` explicite.
- Point 20 : base de la pause = `ttl` (au moins 1 s), plafond 15 min ; un 429 reçu pendant une pause déjà posée ne
  la double pas (lectures parties avant la pause).
- Point 21 : nouvel essai `ttl` après l'instant du « délai dépassé » (début + délai + 1 s).
- Point 26 : contournement du proxy appliqué aussi à `async_client` (mêmes raisons pour un service local, par
  exemple un RPC sur `localhost`) ; aucun changement pour un hôte externe.
- Point 29 : clé gardée à l'écart (pas d'exception à la construction) pour que la stratégie reçoive une erreur
  claire à chaque appel plutôt qu'un 401 de Firecrawl sans clé.

## Ce qui reste fragile

- **Non vérifiable ici** : `SO_EXCLUSIVEADDRUSE` (test Windows sauté), proxy du registre Windows (simulé par les
  variables), comportement des tunnels, RST sous Windows quand le serveur ferme (la vidange courte est là pour
  ça, mais non observée sous Windows).
- **Ctrl+C sous Windows** : la porte du webhook se ferme dans le `finally` de `_run` (tâche annulée), donc avant
  l'annulation du nœud par `asyncio.run` ; seul `--duration` est testé.
- **Pool TA de 2 threads** : deux lectures bloquées pour toujours occupent les deux threads ; le nouvel essai d'une
  troisième clé reste alors « en attente » (le délai ne court qu'au début réel). Pas de thread de remplacement.
- **`TaReading`** : `summary` et `indicators` en `MappingProxyType` ; `dataclasses.asdict(reading)` lèverait
  (deepcopy d'un mappingproxy). Rien dans le dépôt ne l'appelle.
- **`doctor`** (hors champ) compte encore la longueur du secret du webhook sans `strip()` : un secret de 16 espaces
  y est « OK » alors que le nœud le refuse.
- **TA et recherche créées à la demande** par une stratégie sans services ne sont pas fermées à l'arrêt (threads
  démons) ; hors des 33 points.
- **`BroServices.hub` par défaut** : toute stratégie créée à la main a désormais une minuterie de vidange
  (0,25 s), sans effet visible sur les oracles lancés.
- **M23** (`stop()` sans `server_close()`) reste sans test qui le tue ; le code appelle bien `server_close()`.
