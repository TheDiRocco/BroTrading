# Relecture indépendante du lot 7a (BroTrading)

Objet : commits `4be8356` (oracles IT-13, IT-14, IT-15 gelés) et `29429af` (code), branche
`claude/loving-einstein-ag5cc1`. Contrat : REGISTRE D-033 (Webhook, Analyse technique, Recherche),
D-015, O-020, O-003 ; RECHERCHE F-041, F-042, F-061, F-062.

Méthode : lecture du diff `src`, des trois oracles, de `tradingview_ta/main.py`, de `http/server.py`,
`socketserver.py`, `socket.py`, `urllib/request.py` et `httpx/_utils.py` ; essais sur une copie
(`git archive 29429af`, scratchpad `review-lot7/copy`), avec des serveurs sur 127.0.0.1 seulement et
des doublures (`FETCH`, `TA_Handler` remplacé, `MockTransport`) ; mutants sur une seconde copie
(`review-lot7/mut`). Rien n'a été modifié dans `/home/user/BroTrading`. Aucun appel à TradingView,
Firecrawl ou une API de trading.

Empreintes : les sha256 des trois oracles à `29429af` sont celles de `FEATURES.json` (`oracles`), et
`git diff 4be8356 29429af -- tests` est vide (oracles et `conftest.py` intacts). Ruff passe sur les
fichiers changés.

## Verdict

**Conforme avec réserves.**

Aucun bloquant. Le contrat D-033 est tenu pour l'essentiel :
- secret comparé en temps constant avant tout autre champ ;
- ni corps ni secret au journal ;
- signal neuf, filtré, livré sur le thread du nœud ;
- `latest` et la façade de recherche ne font jamais attendre ;
- adaptateur Firecrawl et deux formes de `search` corrects ;
- arrêt jamais retenu par une source bloquée.

Cinq réserves majeures :
- **M-1** : le webhook peut être épuisé (threads illimités, en-têtes sans délai total, jusqu'à 6 Mio par connexion) ;
- **M-2** : un signal adressé à la stratégie qui tourne est jeté quand elle ne définit pas `name` ;
- **M-3** : le port reste pris environ 60 s après l'arrêt sous POSIX ;
- **M-4** : sous Windows avec un proxy système, Firecrawl local passe par le proxy, avec la clé ;
- **M-5** : trois mutants de la liste du brief survivent (`==`, délai par paquet, nouvel essai immédiat), ainsi que 15 des 16 mutants ajoutés.

À lever avant la fusion : M-1, M-2 et M-5 (renfort des oracles par une entrée tracée, comme D-030).
M-3 et M-4 sont des correctifs courts. 22 mineurs.

## Bloquants

Aucun. Je n'ai trouvé aucun chemin où un signal passe sans le bon secret, où le secret du webhook
apparaît dans un journal, une réponse ou une exception, où le récepteur touche un objet Nautilus ou
passe un ordre, ni où `latest` ou la façade de recherche font attendre le thread du nœud.

## Majeurs

### M-1 · Webhook : threads illimités, aucun délai total sur la ligne de requête et les en-têtes, en-têtes jusqu'à 6 Mio

- **Où** :
  - `src/brotrading/signals/webhook.py:40-43` : `ThreadingHTTPServer` sans borne, un thread par connexion ;
  - `src/brotrading/signals/webhook.py:56-58` : `self.timeout` est un délai **par `recv`**, pas un délai total ;
  - `http.server` lit jusqu'à 100 lignes d'en-tête de 64 Kio chacune (`http.client._MAXHEADERS`, `_MAXLINE`).
  Le délai total (`_read_body`, `webhook.py:141-159`) ne couvre que le corps.
- **Scénarios mesurés** (`exp/e_webhook.py`) :
  - `read_timeout=1.0` ; le client envoie une ligne d'en-tête toutes les 0,7 s : la connexion tient encore après 8,4 s, et elle tiendrait indéfiniment ;
  - 300 connexions qui n'envoient que la ligne de requête : 224 threads vivants une seconde plus tard (2 avant), et le nombre suit celui des connexions ;
  - 99 en-têtes de 65 Ko (6,2 Mio) puis silence : pas de réponse, la mémoire reste prise tant que le client entretient la connexion.
  Ce sont les « connexions lentes », « en-têtes géants » et « nombre de threads » de la question 2.
- **Conséquences** :
  - le nœud tourne dans le même processus. Mémoire ou threads épuisés : arrêt brutal du bot, positions ouvertes sans surveillance ;
  - en chaîne : le premier `self.ta.latest()` ou `self.research.*` doit créer les threads de son pool. S'il échoue, voir m-9 (`latest` lève dans la stratégie, pool cassé pour toujours, `close()` lève à l'arrêt) ;
  - des milliers de threads disputent aussi le GIL au thread du nœud.
- **Exposition** :
  - directe avec `host: 0.0.0.0` (un WARN existe) ;
  - derrière un tunnel, elle dépend de ce que le tunnel tamponne. Cloudflare limite et tamponne les en-têtes, d'autres tunnels moins. Le débit de requêtes concurrentes reste transmis.
- **Correction proposée** :
  1. borne de concurrence dans `_Server.process_request` : un `BoundedSemaphore` (16, par exemple). Au-delà, réponse 503 immédiate et fermeture, sans créer de thread ;
  2. délai total pour la ligne de requête et les en-têtes, par exemple une échéance posée dans `setup()` et vérifiée à chaque lecture, ou une lecture des en-têtes à la main ;
  3. budget d'octets d'en-tête (16 Kio au total, par exemple), avec 431 au-delà.
  Oracles à ajouter : en-têtes au goutte-à-goutte coupés après `read_timeout` au total, N connexions qui gardent un nombre de threads borné, 32 Kio d'en-têtes refusés. Le mutant M29 survit faute d'un tel test.

### M-2 · Signal destiné à la stratégie qui tourne ignoré quand elle ne définit pas `name`

- **Où** : `src/brotrading/strategies/base.py:285-292`. `mine = self.name or type(self).__name__`. Le registre nomme pourtant la stratégie `cls.name or path.stem` (`strategies/registry.py:54-55, 109`), et c'est ce nom que l'utilisateur écrit dans `strategy:` de la config.
- **Scénario démontré** (`exp/e_name.py`) :
  - fichier `strategies/ma_strat.py`, classe `MaStrat` sans `name`, config `strategy: ma_strat` ;
  - alerte `{"strategy": "ma_strat", …}` : `_bro_signal_for_me` rend False, avec l'INFO « alerte TradingView ignorée : destinée à la stratégie ma_strat » ;
  - toutes les alertes adressées à la bonne stratégie sont jetées, avec un message qui nomme la stratégie qui tourne.
  D-033 ne demande de jeter que celles qui visent « une autre stratégie que celle qui tourne ».
- **Correction** : transmettre le nom du registre au service (`BroServices.strategy_name = entry.name`, posé dans `node._build_node`) et comparer à ce nom. On peut aussi accepter `cls.name` et l'identifiant Nautilus. Oracle : stratégie sans `name` dans `ma_strat.py`, alerte `strategy: ma_strat` livrée.

### M-3 · Port encore pris après l'arrêt (POSIX) : `allow_reuse_address = False`

- **Où** : `src/brotrading/signals/webhook.py:43`.
- **Scénario démontré sous Linux** (`exp/e_webhook.py rebind`) :
  1. `start`, un POST 200, `stop` ;
  2. nouveau `start` sur le même port : `OSError [Errno 98] Address already in use`.
  Le serveur ferme la connexion le premier et garde donc des sockets en TIME_WAIT pendant environ 60 s. Un redémarrage du bot dans la minute qui suit une alerte donne l'ERROR « port déjà pris ». Le bot tourne alors sans webhook jusqu'au redémarrage suivant, et les alertes sont perdues. `test_stop_frees_the_port` ne vérifie qu'un refus de connexion, pas un nouveau `bind`.
- **Sous Windows**, la cible : le problème n'existe pas. `bind()` réussit malgré le TIME_WAIT, et poser `SO_REUSEADDR` y serait dangereux (vol du port). C'est exactement la politique de CPython dans `socket.create_server` (`/usr/local/lib/python3.13/socket.py:923-935`).
- **Correction** : `allow_reuse_address = os.name != "nt"`. Sous Windows, poser en plus `SO_EXCLUSIVEADDRUSE` dans `server_bind` : un autre processus du même utilisateur ne peut alors plus se lier au port avec `SO_REUSEADDR` et intercepter les alertes, secret compris. Oracle : arrêt après un POST, puis redémarrage immédiat sur le même port.

### M-4 · Firecrawl local envoyé au proxy du système sous Windows, clé comprise (conditionnel)

- **Où** :
  - `src/brotrading/net.py:30-37` : `httpx.Client` avec `trust_env` par défaut ;
  - `src/brotrading/research/firecrawl.py:73`.
- **Mécanisme** :
  1. httpx 0.28.1 lit `urllib.request.getproxies()` (`httpx/_utils.py:30-47`). Sous Windows, sans variable d'environnement, cette fonction lit le proxy du registre ;
  2. `getproxies_registry()` ne rend pas la liste d'exclusion (`ProxyOverride`, `<local>`) sous la clé `no`, et httpx n'appelle pas `proxy_bypass`.
  Avec un proxy système (poste d'entreprise, Fiddler, certains VPN ou antivirus), `http://localhost:3002` part donc au proxy.
- **Démontré par le même chemin** (`exp/e_fc.py proxy`, avec `HTTP_PROXY` et sans `NO_PROXY`) : le proxy reçoit `GET http://localhost:3002/health/liveness` avec `Authorization: Bearer fc-…`.
- **Conséquences** :
  - la recherche est toujours « indisponible », avec un message peu clair (réponse du proxy) ;
  - la clé Firecrawl part en clair à un tiers.
  D-021 veut le proxy système pour les hôtes externes, pas pour un service local.
- **Correction** :
  - pour un hôte de bouclage, `trust_env=False`, ou des montages `all://localhost`, `all://127.0.0.1` et `all://[::1]` sans proxy (paramètre `trust_env` de `net.client`) ;
  - sinon, une option `research.proxy` explicite.
  Oracle : `HTTP_PROXY` posé, `NO_PROXY` absent, Firecrawl sur 127.0.0.1 joint en direct.

### M-5 · Oracles : trois mutants de la liste du brief survivent

Détail dans la table des mutants : 14 mutants du brief, dont 11 tués et 3 survivants ; 16 ajoutés, dont 1 tué et 15 survivants.

- **M01 (`==`)** : `test_secret_comparison_is_constant_time` (`test_it13_tv_webhook.py:158-161`) cherche seulement la chaîne « compare_digest » dans la source du module. Or la docstring (`webhook.py:7`) la contient : n'importe quelle comparaison passe. Renfort : remplacer `hmac.compare_digest` du module par un espion et vérifier qu'il est appelé, avec le secret attendu, sur les chemins 200 et 401. Ou bien une vérification AST de `_secret_ok`.
- **M04 (délai par paquet)** : le client lent envoie 10 octets puis se tait ; un délai par paquet donne le même 408. Renfort : un octet toutes les 0,6 s avec `read_timeout=1.0`, et un 408 attendu en moins de 1,5 s.
- **M10 (nouvel essai immédiat après une erreur)** : aucun test ne compte les appels après une erreur. Renfort : source en erreur, `ttl` de 0,5 s, au plus 3 appels en 1 s. Ajouter « WARN une fois par passage » sur des erreurs répétées (M27 survit aussi).
- **Survivants hors liste** : chacun touche une clause de D-033 ou une question du brief que rien ne fixe :
  - délai des en-têtes (M29) et threads démons (M30), soit M-1 ;
  - `enabled: false` (M16), port pris = ERROR et le bot tourne (M24), WARN « exposé au réseau » (M25), webhook arrêté avec le nœud (M15) ;
  - pools fermés à l'arrêt (M22) ;
  - statut HTTP de Firecrawl ignoré (M26) : un 503 `{"status": "down"}` ferait passer `health()` ;
  - INFO au retour à « ok » (M28), erreur masquée par une lecture ok périmée (M17) ;
  - fausse ligne de journal (M19), WARN « résultat perdu (file pleine) » (M18), borne de 64 Kio (M20).
  Les oracles étant gelés, ces renforts passent par un fichier de renfort tracé (pratique du projet : `test_d0xx_renfort.py`, D-030).

## Mineurs

| # | Où | Scénario | Correction proposée |
|---|---|---|---|
| m-1 | `signals/webhook.py:231-238` | `"secret": "\ud800"` (surrogate isolée, JSON valide) : `given.encode("utf-8")` lève `UnicodeEncodeError`. Effets : trace de `socketserver.handle_error` sur stderr, hors du journal et de son masque, avec le caractère reçu ; aucune réponse HTTP ; aucun WARN 401. Sans le secret, à volonté. Démontré. | `encode("utf-8", "surrogatepass")` ou `except UnicodeEncodeError` → 401 ; voir aussi m-20. |
| m-2 | `signals/webhook.py:50-109` (pas de `send_error` surchargé) | Ligne de requête invalide, méthode inconnue, URI ou en-tête trop longs : `http.server` répond en HTML (400, 501, 414, 431), pas en `{"ok": false, "error": …}`, et renvoie l'entrée (méthode, version). Démontré : `Unsupported method ('FOO&lt;script&gt;MARK')`. Écart avec D-033 (« ne renvoient jamais l'entrée »). | Surcharger `send_error` : JSON en français, sans l'entrée. |
| m-3 | `signals/webhook.py:113-133` | `Expect: 100-continue` avec `Content-Length: 70000` : le serveur répond `100 Continue` puis `413`. Il invite donc le client à envoyer le corps qu'il va refuser. Démontré. | Surcharger `handle_expect_100` : chemin, `Content-Length` et taille vérifiés avant d'envoyer 100. |
| m-4 | `signals/webhook.py:257-265` | `{"instrument": "", "symbol": "SOLUSDT"}` donne 422, alors que D-033 n'exige que l'un des deux en chaîne non vide. Plus strict que le contrat. Démontré. | Aligner le code ou le contrat (ignorer un champ vide si l'autre est valide). |
| m-5 | `signals/webhook.py:243, 253-270` | Ni les caractères de contrôle des valeurs (`action`, `instrument`, `symbol`, `strategy`) ni `NaN`/`Infinity` ne sont refusés. Démontré : `amount_usd: NaN` arrive à la stratégie. `tv_signal.py:35` journalise `instrument` brut (`%s`), d'où une fausse ligne possible (il faut le secret). | `json.loads(..., parse_constant=…)` qui lève → 400 ; refuser les contrôles → 422. |
| m-6 | `node.py:360-375`, `strategies/base.py:779` | Le webhook s'arrête après le nœud. Pendant l'arrêt (en live : délai d'arrêt et réconciliation), il répond 200, mais `_bro_drain` ne vide plus (`_bro_stopping`) : alertes perdues sans un mot. Idem quand la stratégie est suspendue, jusqu'à 256 alertes. Arrêt demandé pendant `_build_node` : le webhook démarre quand même puis s'arrête. Ordre attendu par le brief : webhook, nœud, TA, recherche. | Passer le webhook en 503, ou l'arrêter, dès la demande d'arrêt (avant `handle.stop()`) ; ne le démarrer que si `flag.signum is None` ; WARN « N alertes non livrées » à l'arrêt. |
| m-7 | `signals/ta.py:185` | Aucun recul global après un 429 : chaque clé retente au bout de `ttl`. Mesuré : 20 symboles tous en 429, `ttl` 5 s, 60 appels en 11 s. Le contrat n'en demande pas plus, mais le 429 dure. | Pause commune au fournisseur après un 429 ou un 5xx, avec recul exponentiel. |
| m-8 | `signals/ta.py:143-152, 180-185` | Une lecture qui ne rend jamais la main laisse l'entrée en « délai dépassé » pour toujours, sans nouvel essai. Si les deux threads sont pris, une autre clé reste « délai dépassé » sans jamais être lue (démontré : C jamais appelée en 8 s). `started` est noté à la mise en file (l.144), si bien qu'une lecture qui attend son tour est déclarée en retard. Le délai de `requests` vaut par opération et ne couvre pas le DNS. | Noter `started` au début réel du travail ; après le délai plus `ttl`, permettre un seul nouvel essai par clé (compteur de génération qui ignore le résultat abandonné) ; documenter. |
| m-9 | `pool.py:41-47, 74-76` ; `signals/ta.py:144-146` ; `node.py:337-338` | Si `Thread.start()` échoue (threads épuisés, voir M-1) : `submit` lève dans `latest` (erreur de crochet, qui peut mener à la suspension) ; l'entrée reste `running=True` ; le pool garde un thread jamais démarré et ne recrée plus rien ; `close()` lève `RuntimeError: cannot join thread before it is started`, donc `research.close()` est sauté. Démontré (`exp/e_ta.py threadfail`). | Dans `submit` : `try/except RuntimeError`, retirer les threads non démarrés, rendre False. Dans `TaProvider` : remettre `running=False` sur exception. Dans `close` : ne joindre que les threads démarrés. `try/finally` entre les deux `close()` de `node.py`. |
| m-10 | `signals/ta.py:53-54, 153-154` | `TaReading` est figée, mais `summary` et `indicators` sont les dicts du cache. Démontré : `r.indicators["RSI"] = 99` modifie la lecture suivante. | `MappingProxyType` ou copie. |
| m-11 | `signals/ta.py:134-139` | La clé tient compte de la casse : `binance:SOLUSDT` et `BINANCE:SOLUSDT` donnent deux lectures du même marché. Démontré. | `exchange.upper()`, `name.upper()`. |
| m-12 | `pool.py:25` ; `research/__init__.py:96-118` | La file des requêtes en attente n'a pas de borne : une stratégie qui cherche à chaque cotation empile sans fin. Un WARN par échec, sans limite de débit. | Borne (32, par exemple), avec un résultat immédiat `ok=False` « trop de recherches en attente » ; WARN regroupés. |
| m-13 | `research/firecrawl.py:84-91` | Un 3xx avec un corps JSON objet compte comme un succès (redirections non suivies) : `health()` rend OK sur un 302. Démontré. | Erreur dès `status_code >= 300`. |
| m-14 | `research/firecrawl.py:28, 76-81` ; `config.py:325-333` | Une URL `http://user:mdp@hôte` passe la validation, puis apparaît dans `repr` et dans chaque `ResearchError`, et donc dans le WARN. Démontré. | Refuser les identifiants dans l'URL au validateur, ou les masquer. |
| m-15 | `research/firecrawl.py:79-81` | Une clé avec un caractère de contrôle (variable d'environnement, car `secret set` fait `strip()`) : l'erreur h11 « Illegal header value b'Bearer <clé>\n' » entre dans la `ResearchError` puis dans le WARN. La forme échappée ne correspond pas à la valeur enregistrée, donc elle n'est pas masquée. Démontré. Cas rare. | Valider la clé au chargement (ASCII imprimable) ; ne pas recopier `str(exc)` d'un `LocalProtocolError`. |
| m-16 | `node.py:51-54, 317-321` | Coffre indisponible : `_load_secrets` rend tout de suite, et la clé Firecrawl lue dans l'environnement n'est pas enregistrée au masque. Même lacune pour les autres secrets (antérieure au lot). | `register_secret` sur toute valeur rendue par `_secret()`. |
| m-17 | `signals/webhook.py:228-229, 251` | Un WARN par refus, sans limite : un flot de 401 fait tourner le journal (5 × 5 Mo) et en chasse les lignes d'ordres et d'exécutions. | Un WARN par fenêtre de 10 s, avec un compteur. |
| m-18 | `signals/webhook.py:174-175` ; `config.py:293-296` | `WebhookServer` accepte tout secret non vide : la règle des 16 caractères n'existe que dans `node.py:109`. Un secret de 16 espaces passe. `host: ""` écoute sur 0.0.0.0, avec l'URL `http://:port` au journal (WARN présent). | Vérifier la longueur et `strip()` dans `WebhookServer` ; valider `host` (non vide, IP ou nom). |
| m-19 | `strategies/base.py:264-283` | Sans services : `self.research` code l'URL en dur et crée une `SignalHub` privée que personne ne vide (la minuterie de vidange n'est posée que si `services.hub` existe), donc `on_research` n'est jamais appelé. TA et recherche créés à la demande ne sont jamais fermés. | Utiliser `services.hub` et la config, ou refuser clairement. |
| m-20 | `signals/webhook.py:40-47` | Toute exception imprévue d'un gestionnaire passe par `socketserver.handle_error`, qui écrit la trace sur stderr, hors du journal et du masque. | Surcharger `_Server.handle_error` : WARN avec le type de l'exception seulement. |
| m-21 | `config.py:299` ; `signals/ta.py:35` | Les intervalles sont définis deux fois (`TA_INTERVALS` et `INTERVALS`). | Une seule source. |
| m-22 | `pool.py:57-58` ; `signals/ta.py:189-201` | Une lecture tardive qui journalise pendant la finalisation de l'interpréteur (thread démon) peut produire « Logging error », voire un « Fatal Python error » sur le verrou de stdout. Non reproduit : à surveiller. | Couper le journal des pools après `close()` (drapeau vérifié avant de journaliser). |

## Ce qui change sous Windows

- **`SO_REUSEADDR` et `allow_reuse_address`** : le choix `False` est le bon sous Windows. `bind()` réussit malgré le TIME_WAIT, et `SO_REUSEADDR` permettrait de voler le port. Il est mauvais sous POSIX (M-3). Il manque `SO_EXCLUSIVEADDRUSE` sous Windows : sans lui, un autre processus du même utilisateur peut se lier au même port avec `SO_REUSEADDR` et recevoir les alertes.
- **IPv6** :
  - `::1` est géré (famille `AF_INET6`) ;
  - `localhost` se lie en IPv4 seulement. Un tunnel configuré sur `localhost` qui essaie `::1` en premier doit se replier sur IPv4 ; l'INFO donne bien `127.0.0.1`, à recommander ;
  - `::` est IPv6 seul sous Windows (`IPV6_V6ONLY` vaut 1) et double pile sous Linux.
- **Pare-feu** : 127.0.0.1 ne déclenche aucune invite. `0.0.0.0` déclenche l'invite du Pare-feu Windows Defender pour `python.exe` ; « Autoriser » expose le webhook au réseau local (le WARN existe ; à écrire dans le guide).
- **Proxy système** : voir M-4. `requests` (tradingview-ta) respecte la liste d'exclusion du registre ; httpx non.
- **Arrêt** : Ctrl+C lève `KeyboardInterrupt`, puis le `finally` de `_run_services` arrête le webhook, et les pools sont démons. Rien de propre à Windows trouvé.

## Questions du brief : synthèse

1. **Contrat** :
   - écarts : M-2 (stratégie visée), m-2 (réponses d'erreur HTML qui renvoient l'entrée), m-4 (instrument et symbol plus stricts), m-6 (ordre d'arrêt) ;
   - conforme : routes et codes, `{"ok": …}`, signal neuf sans `secret`, `action` en minuscules, `source`, `received_at` UTC, journaux INFO et WARN, démarrage conditionnel et messages du nœud, `TaProvider` et `TaReading`, `FETCH`, port `ResearchProvider`, adaptateur Firecrawl (routes, charges, deux formes de `search`, ordre web, news, images, erreurs nommées, Bearer), façade, configs et `EXAMPLE_YAML`.
2. **Sécurité du webhook** :
   - secret : comparé en temps constant (le temps suit la longueur du secret attendu, second argument), avant les autres champs, retiré du signal ;
   - journal : corps et secret absents à tout niveau, journal d'accès coupé, valeurs passées par `printable` (pas de fausse ligne côté webhook) ;
   - Nautilus : aucun objet touché, aucun ordre passé ;
   - démarrage : absent si `enabled: false`, sans secret ou avec un secret trop court ; autre stratégie : non livré ;
   - à corriger : épuisement (M-1), port sous POSIX (M-3), m-1, m-2, m-3, m-5, m-17, m-20.
3. **Jamais bloquant** :
   - `latest` et la façade ne font jamais attendre : seulement un verrou court, et `Thread.start()` à la première utilisation ;
   - l'arrêt n'est pas retenu : threads démons, `close()` borné à 0,5 s ;
   - pas de threads empilés côté TA et recherche, pas de lecture en double par clé (sauf la casse, m-11) ;
   - pas de WARN double ni manquant entre `latest` et `_refresh` : `_announce` est toujours appelé sous `_lock` ;
   - à corriger : entrée bloquée pour toujours (m-8, m-9), pas de recul global sur 429 (m-7).
4. **Recherche** :
   - conforme : parsing des deux formes, erreurs nommées (HTTP, `success: false`, non-JSON, injoignable, délai), clé absente de `repr` et du journal, `net.client()` et `TRANSPORT` ;
   - à corriger : proxy (M-4), 3xx (m-13), identifiants dans l'URL (m-14), clé mal formée (m-15), file sans borne (m-12).
   La façade : « file pleine » donne un WARN, et `close()` abandonne en silence les requêtes en file.
5. **Oracles** : voir la table des mutants.
6. **Arrêt** :
   - le pool est correct sauf m-9 ;
   - ordre réel : nœud, webhook, `dispose`, TA, recherche (m-6) ;
   - lecture en cours : abandonnée proprement (résultat tardif déposé dans une file que plus personne ne lit) ;
   - arrêt avant que le nœud tourne : géré (`_stopped_early`, `_run`), mais le webhook peut démarrer un instant (m-6).
7. **Mineurs** : messages en français et cohérents ; code lisible ; ruff propre ; voir le tableau.

## Table des mutants

Copie `review-lot7/mut` (`git archive 29429af`). Pour chaque mutant : une seule modification, puis
`BROTRADING_KEYRING=memory PYTHONPATH=<mut>/src .venv/bin/python -m pytest <fichiers> -q -p no:cacheprovider -x [-k …]`,
et restauration du fichier. Chaque course n'a démarré qu'après 20 s sans aucun autre pytest sur la
machine. Code 0 = survivant ; code 1 = tué.

| Id | Mutant | Liste du brief | Tests lancés | Résultat pytest | Verdict |
|---|---|---|---|---|---|
| M00 | témoin : code non modifié | non | IT-13 + IT-14 + IT-15 (fichier entier) | 48 passed in 57.00s | témoin vert |
| M01 | secret comparé avec == (docstring et commentaire gardés) | oui | IT-13 `-k "secret"` | 11 passed, 17 deselected in 17.67s | **survivant** |
| M02 | champs action vérifiés avant le secret | oui | IT-13 `-k "secret"` | 1 failed, 6 passed, 17 deselected in 1.43s | tué |
| M03 | corps lu avant le refus 413 | oui | IT-13 `-k "oversized"` | 1 failed, 27 deselected in 5.23s | tué |
| M04 | délai de lecture par paquet au lieu d'un délai total | oui | IT-13 `-k "slow_client or oversized"` | 2 passed, 26 deselected in 1.43s | **survivant** |
| M05 | secret laissé dans le signal | oui | IT-13 `-k "good_secret or symbol_alone or paper_node"` | 1 failed, 25 deselected in 0.22s | tué |
| M06 | corps journalisé en DEBUG | oui | IT-13 `-k "never_echo or paper_node"` | 1 failed, 26 deselected in 0.23s | tué |
| M07 | strategy non filtrée | oui | IT-13 `-k "paper_node"` | 1 failed, 27 deselected in 10.62s | tué |
| M08 | lecture TA lancée à chaque appel | oui | IT-14 `-k "never_waits or cached"` | 1 failed, 6 deselected in 2.63s | tué |
| M09 | « délai dépassé » oublié | oui | IT-14 `-k "never_waits or late_result or blocked_ta"` | 1 failed, 5 deselected in 2.63s | tué |
| M10 | nouvel essai tout de suite après une erreur | oui | IT-14 (fichier entier) | 8 passed in 12.23s | **survivant** |
| M11 | timeout non passé à TA_Handler | oui | IT-14 `-k "explicit_timeout"` | 1 failed, 7 deselected in 0.10s | tué |
| M12 | search : forme liste seulement | oui | IT-15 `-k "search or v2_routes"` | 1 failed, 1 passed in 0.06s | tué |
| M13 | URL ftp:// acceptée | oui | IT-15 `-k "config_default_url"` | 1 failed, 11 deselected in 0.14s | tué |
| M14 | webhook démarré avec un secret de 15 caractères | oui | IT-13 `-k "without_a_valid_secret"` | 1 failed, 1 passed, 26 deselected in 12.57s | tué |
| M15 | webhook jamais arrêté par le nœud | non | IT-13 `-k "paper_node or without_a_valid"` | 3 passed, 25 deselected in 26.48s | **survivant** |
| M16 | webhook démarré même si enabled: false | non | IT-13 `-k "paper_node or without_a_valid"` | 3 passed, 25 deselected in 26.66s | **survivant** |
| M17 | erreur TA masquée par la dernière lecture ok | non | IT-14 (fichier entier) | 8 passed in 11.89s | **survivant** |
| M18 | pas de WARN « résultat perdu (file pleine) » | non | IT-15 `-k "facade"` | 2 passed, 10 deselected in 1.19s | **survivant** |
| M19 | action et instrument bruts dans l'INFO (fausse ligne possible) | non | IT-13 `-k "never_echo or good_secret"` | 2 passed, 26 deselected in 0.43s | **survivant** |
| M20 | 413 dès 65 536 octets (borne) | non | IT-13 `-k "oversized or good_secret"` | 2 passed, 26 deselected in 0.43s | **survivant** |
| M21 | secret reçu accepté s'il commence par le bon | non | IT-13 `-k "secret"` | 1 failed, 2 passed, 17 deselected in 0.64s | tué |
| M22 | pools TA et recherche jamais fermés | non | IT-14 + IT-15 `-k "blocked_ta or on_research or switched_off_is_unavailable_and"` | 3 passed, 17 deselected in 17.86s | **survivant** |
| M23 | stop() sans server_close() | non | IT-13 `-k "stop_frees"` | 1 passed, 27 deselected in 0.23s | **survivant** |
| M24 | port pris : exception non rattrapée | non | IT-13 (fichier entier) | 28 passed in 32.36s | **survivant** |
| M25 | pas de WARN « exposé au réseau » | non | IT-13 (fichier entier) | 28 passed in 32.55s | **survivant** |
| M26 | Firecrawl : statut HTTP ignoré, seul success:false compte | non | IT-15 (fichier entier) | 12 passed in 12.91s | **survivant** |
| M27 | WARN TA à chaque erreur (pas une fois par passage) | non | IT-14 (fichier entier) | 8 passed in 12.01s | **survivant** |
| M28 | INFO « de nouveau disponible » supprimé | non | IT-14 (fichier entier) | 8 passed in 11.95s | **survivant** |
| M29 | aucun délai pendant la lecture de la ligne de requête et des en-têtes | non | IT-13 (fichier entier) | 28 passed in 32.56s | **survivant** |
| M30 | threads de requête non démons (un client lent retient la sortie) | non | IT-13 (fichier entier) | 28 passed in 32.56s | **survivant** |

Notes :
- Tous les mutants tués le sont par une assertion fonctionnelle (le message de l'échec est conservé dans `review-lot7/exp/results.jsonl`). M03 échoue sur sa durée (5,0 s contre moins de 2 s attendues) parce que le mutant lit vraiment le corps, pas à cause de la charge.
- Le témoin M00 (48 réussis sur 48) a démarré 4 s avant une course de `test_d032_renfort.py` d'une autre session : il est vert malgré ce chevauchement. Après la correction de méthode du coordinateur, les courses M01 à M30 ont attendu avec la même règle que `wait_pytest.sh` (seuls comptent `python -m pytest` et `pytest`). La série M10 à M30 a tenu le verrou `pytest.lock` de `run_serial.sh` pendant environ 5 min. Aucun test chronométré n'a échoué.
- M23 (`stop()` sans `server_close()`) est probablement équivalent sous CPython : `stop()` remet `_server` à None, et le ramasse-miettes ferme le socket d'écoute. Je ne l'ai pas prouvé.
- Scripts : `review-lot7/exp/mutants.py` (mutants), `review-lot7/exp/run_mutants.py` (exécution), `review-lot7/exp/e_*.py` (essais cités).

## Ce que je n'ai pas pu vérifier

- **Comportement réel sous Windows** :
  - TIME_WAIT et `bind`, `SO_EXCLUSIVEADDRUSE`, invite du pare-feu, proxy du registre (M-4 démontré par le même chemin de code, via `HTTP_PROXY`, pas sur un registre réel) ;
  - « Fatal Python error » à la finalisation (m-22).
- **Comportement des tunnels** (Cloudflare, ngrok) face aux connexions lentes et aux gros en-têtes. L'exposition de M-1 derrière un tunnel est une estimation.
- **Format réel des réponses de Firecrawl v2** : seulement RECHERCHE F-061 et F-062, et les doublures des oracles. Délai par défaut de `scrape` côté Firecrawl contre `timeout_secs` de 30 s, par opération dans httpx.
- **Réponse réelle de TradingView sur un 429** : seulement le code de `tradingview_ta/main.py:357-359`, qui lève une `Exception` avec le statut.
- **Équivalence de M23** : présumée (voir la note de la table).
- **Charge réelle** : pas de test de charge au-delà de 300 connexions ; épuisement mémoire non poussé jusqu'au bout, par égard pour la machine partagée.
- **Live** : durée réelle de la fenêtre d'arrêt (délai d'arrêt et réconciliation) de m-6.
