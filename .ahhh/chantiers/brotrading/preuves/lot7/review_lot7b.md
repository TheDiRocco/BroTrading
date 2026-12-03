# Relecture indépendante du lot 7b (doctor et sondes, commit a36ae9c) et relecture courte du lot 8 (54b9c9e)

Relecteur indépendant, 2026-12-03. Dépôt `/home/user/BroTrading`, branche `claude/loving-einstein-ag5cc1`.
Aucun fichier du dépôt modifié. Tout le travail est dans
`scratchpad/review-lot7b/` : la copie (`copy/`, par `git archive a36ae9c`), les mutants (`mut/`, `mutants.py`,
`res/`) et les expériences (`exp/`).

## Verdict

**Lot 7b : conforme avec réserves.**

Sur les points qui touchent l'argent, le code est solide :
- `doctor`, avec ou sans `--deep`, ne peut émettre que des GET, et ne joint ni `/execute` ni un RPC ;
- `probe kalshi` ne peut pas écrire sur la production, ni avant un « oui » exact ;
- la garde de `probe polymarket` arrête **toutes** les écritures du SDK 0.20.0 avant l'envoi : POST,
  DELETE, relais, et JSON-RPC Polygon, essayés un par un ;
- aucun chemin de fuite de secret n'a été trouvé ;
- l'oracle tue tous les mutants dangereux : 44 tués sur 57, 7 équivalents, 6 survivants sans danger.

Les réserves :
- un majeur : la question « oui » de `probe kalshi` est posée **dans** la boucle asyncio. Dans une vraie
  console, le premier Ctrl+C est avalé. Si l'utilisateur tape ensuite « oui », l'ordre part, puis la sonde
  meurt sur une trace `KeyboardInterrupt`, sans annulation ni consigne. C'est reproduit dans un pty ;
- des mineurs sur la robustesse (trace Python, délais, ordre rempli, issue ambiguë) et sur le contrat
  (montant de `--deep` non borné à 10 USD).

**Lot 8 (relecture courte) : les constats de la première relecture sont traités.** Il y a un **constat
nouveau, bloquant tant que D-036 B n'est pas livré** : le README promet que Ctrl+C annule les ordres au repos
(`README.md:589`). C'est faux à `a36ae9c` : rien n'est annulé à l'arrêt (M-2 de la relecture du lot 6). La
section « Diagnostic : doctor et sondes » dit vrai sur le code du lot 7b.

| Gravité | Lot 7b | Lot 8 (nouveaux) |
|---|---|---|
| Bloquant | 0 | 1 (conditionnel : D-036 B) |
| Majeur | 1 | 0 |
| Mineur | 12 | 2, plus 3 mentions anodines |

Oracle IT-16 sur la copie intacte : **55 passed in 6.53s** (06:37Z, `run_serial.sh`).

---

## Réponses aux questions du brief

1. **Lecture seule de `doctor`** : aucune requête autre que GET n'est possible, quelle que soit l'erreur, la
   réponse ou la config.
   - Toutes les lectures passent par `_get` (`doctor.py:224-244`, `client.get`), sans suivre les
     redirections (défaut httpx).
   - Firecrawl : `health()` = GET `/health/liveness` (`research/firecrawl.py:32-33`).
   - `--deep` : `JupiterHttp.order` → `_read` = GET (`venues/jupiter/http.py:143-201`). `execute` n'est
     jamais appelé, et rien n'est construit pour le RPC.
   - `missing()` ne fait aucun appel réseau (lu pour les 5 plateformes).
   - Le SDK Polymarket n'est pas chargé par `doctor`.
   - Une config inhabituelle (marché ou URL Firecrawl qui viseraient `/execute`) ne change pas la méthode.
2. **`probe kalshi`** :
   - La production est impossible. `environment` doit valoir `demo` (`probe.py:98-103`, code 2), et l'hôte
     est la constante `DEMO_URL` (`probe.py:131`), quels que soient `mode` et la clé.
   - Avant « oui », seulement trois GET : statut, marché, solde.
   - Seul `oui` exact confirme, après `strip()`. Les mutants « o » et `startswith("o")` sont tués. Le
     mutant « OUI » (`.lower()`) survit, faute de cas en majuscules dans l'oracle (K02).
   - **Ordre rempli** : la sonde tente quand même l'annulation, puis dit « annulation refusée (…) : annulez
     l'ordre » (m4). C'est trompeur, mais en démo, pour 0,01 $.
   - **Annulation en échec** : le message est clair, avec l'identifiant de l'ordre et le site.
   - **Création ambiguë** (réseau coupé après l'envoi, 5xx) : la sonde rend le code 1 avec le
     `client_order_id`, sans chercher l'ordre par cet identifiant (m5).
   - **Ctrl+C** : voir MA1.
3. **Garde de `probe polymarket`** :
   - Toutes les `SyncTransport` du client synchrone sont créées dans `clients/secure.py` par le nom global
     `SyncTransport` du module. Ce nom est lu à chaque appel, il est donc gardé, y compris pour
     `bootstrap_clob`, `relayer`, `combos`, `builder_gateway`, `secure_clob` et le `rpc_transport` de
     `SyncJsonRpcClient` (`secure.py:800, 848-884, 3545, 3577`).
   - `public.py` n'est pas utilisé par la sonde.
   - Aucun code du SDK n'appelle `self._client` hors de `SyncTransport._request` (vérifié par grep). Toutes
     les méthodes (`get_json`, `post_json`, `delete_json`, `delete`) y passent.
   - Expérience `exp/guard_paths.py` : `post_json /submit`, `delete_json`, `delete /auth/api-key` et le
     JSON-RPC `eth_chainId` sont refusés, et rien n'arrive au transport. Seul le GET passe.
   - La garde est retirée dans le `finally`, même sur une exception imprévue (vérifié :
     `ZeroDivisionError` dans `create`, `SyncTransport is original` → True).
   - Les instances déjà créées restent gardées jusqu'à `close()`.
   - Limite : voir m7 (solidité face à une montée de version du SDK).
4. **Secrets** : aucun chemin de fuite trouvé.
   - `doctor` passe au masque toutes les valeurs de `KNOWN_SECRETS` avant la première ligne
     (`doctor.py:66-67`). Chaque ligne passe par `_clean`.
   - Les erreurs de lecture ne gardent que l'hôte, le chemin, le statut, ou le **nom** du type
     d'exception.
   - `probe kalshi` masque l'identifiant de clé et le PEM (`probe.py:119, 125`). `probe polymarket` masque
     la clé EVM sous trois formes, et les trois identifiants L2.
   - Ni `doctor` ni les sondes n'appellent `setup_logging` : `logs/brotrading.log` n'est pas écrit.
   - Reste :
     - une exception non prévue sort en trace Python **non masquée** (m2). Aucune trace observée ne porte
       de secret ;
     - la sortie normale des sondes n'est pas masquée (m11) ;
     - l'oracle compare des valeurs exactes : une clé tronquée d'un caractère passerait (M15).
5. **Codes et messages** : les codes sont conformes à D-033 et D-035.
   - `doctor` rend 0, 1 ou 2 ; `--deep` compte dans le code ; wallet, Firecrawl et webhook sont
     informatifs.
   - `probe kalshi` rend 2 (production, aucun marché), 1 (refus, clé absente, échec) ou 0.
   - `probe polymarket` rend 0, même avec des approbations manquantes, et 1 si les identifiants sont
     inactifs.
   - Les messages sont en français, avec la commande à lancer. Mais ils écrivent `brotrading …` alors que
     le README impose `uv run brotrading …` (m8).
6. **Windows** :
   - Ctrl+C à la question : voir MA1.
   - « oui » avec CRLF : `strip()` suffit, et `oui` est en ASCII, donc l'encodage de stdin ne joue pas.
   - Les accents de la sortie sont couverts par `_utf8_console`.
   - `private_key_path` : `%VAR%` et `~` sont développés. Mais un chemin Windows entre guillemets doubles
     casse le YAML (L8-N3).
   - Délais : `doctor` fait un essai de 10 s au plus par lecture, soit environ 50 s si tous les hôtes sont
     muets. `--deep` fait 6 essais avec recul : 25,8 s mesurés sur un 503, 160 s sur un 429 (m3).
     `probe kalshi` fait 6 essais de 15 s.
7. **Discrimination de l'oracle** : voir la table des mutants. Tous les mutants qui touchent l'argent ou la
   lecture seule sont tués. Les survivants sont équivalents, ou portent sur des comportements que l'oracle
   ne peut pas voir : délais, masque de défense en profondeur, garde laissée en place dans un processus qui
   se termine, garde partielle invisible avec le SDK 0.20.0.

---

## Lot 7b : constats

### Majeur

#### MA1. `probe kalshi` : Ctrl+C à la question est avalé ; un « oui » ensuite envoie l'ordre, puis la sonde meurt sans annuler
- **Où** :
  - `probe.py:131` : tout `_kalshi_steps` tourne sous `asyncio.run` ;
  - `probe.py:157-160` : `ask()` (`sys.stdin.readline()`) est appelé **dans** la coroutine ;
  - `probe.py:196-218` : le cycle création, relecture, annulation n'a aucune protection contre
    l'interruption.
- **Mécanisme** :
  - `asyncio.run` (3.11 et plus) pose son propre gestionnaire SIGINT. Le premier Ctrl+C ne lève pas
    `KeyboardInterrupt` : il demande l'annulation de la tâche principale, et `readline()` continue
    d'attendre.
  - L'`except (EOFError, KeyboardInterrupt)` de la ligne 159 ne voit donc que le **second** Ctrl+C.
  - L'annulation en attente tombe au premier `await` qui suit.
- **Reproduit dans un pty** (`exp/pty_ctrlc.py`, `exp/kalshi_runner.py`, `cli.main` réel, doublure locale) :
  - 1 Ctrl+C, puis « oui » : `POST /portfolio/events/orders` part. La sortie s'arrête sur « Ordre envoyé :
    ord-1. », puis vient une trace `KeyboardInterrupt` (statut SIGINT). Il n'y a **ni relecture, ni
    `DELETE`, ni consigne** : l'ordre reste au carnet de la démo.
  - 2 Ctrl+C : « abandon : aucun ordre n'a été envoyé. », **puis** une trace `KeyboardInterrupt`, au lieu
    du code 1.
  - Ctrl+C pendant le cycle (après le POST) : même effet que le premier cas, ordre laissé au repos.
- **Gravité** : majeur, pas bloquant.
  - Majeur, parce que c'est le mode d'emploi normal de la sonde (un humain dans une console Windows) et que
    l'oracle ne peut pas le voir (stdin en `StringIO`).
  - Pas bloquant, parce que c'est la démo seulement, et que rien ne part sans un « oui ». Sous Windows, la
    lecture de console sur Ctrl+C suit le même chemin (gestionnaire Python qui ne lève pas). C'est probable,
    mais non vérifié sur un vrai Windows.
- **Correction** :
  1. couper la sonde en trois temps : lectures (`asyncio.run`), puis question **hors** boucle (le
     gestionnaire SIGINT par défaut donne `KeyboardInterrupt`, donc abandon et code 1), puis cycle
     (`asyncio.run`, avec un `KalshiHttp` neuf : le client httpx asynchrone est lié à sa boucle) ;
  2. dans le cycle, attraper `KeyboardInterrupt` et `asyncio.CancelledError` une fois l'ordre créé :
     tenter `cancel_order`, puis dire « ordre <id> peut-être resté au carnet : annulez-le sur
     demo.kalshi.co » ;
  3. ajouter un test qui simule Ctrl+C (pty ou `signal.raise_signal`) : la question doit rendre le code 1
     sans trace, et sans POST.

### Mineurs

#### m1. `doctor --deep` : montant non borné à 10 USD (D-035 §7)
- **Où** :
  - `doctor.py:339-340` : `probe_amount` en monnaie de cotation de la **première** paire ;
  - `config.py:94` : `probe_amount` vaut seulement `gt=0`, sans plafond.
- **Scénario** (`exp/doctor_cases.py`) :
  - `probe_amount: 500` : `GET /swap/v2/order?amount=500000000&taker=…`, soit 500 USDC signés ;
  - paire `USDC/SOL` : `amount=10000000000`, soit 10 SOL (≈ 1 500 USD) signés.
  Rien n'est envoyé, donc aucun risque d'argent. Mais le contrat dit « au plus 10 USD ».
- **Correction** : borner le montant de `--deep` à `min(probe_amount, 10)` si la cotation est USDC ou USDT,
  sinon refuser (`[À FAIRE]` « cotez la première paire en USDC »), ou prendre une paire USDC fixe pour la
  signature à blanc.

#### m2. Traces Python au lieu d'une ligne `[INDISPONIBLE]`
- **Où** :
  - `doctor.py:339` : `pairs(cfg)[0]` est hors de tout `try`. `doctor --deep` avec `jupiter.enabled: true`
    et `pairs: []` (permis par `config.py:135-160`) donne une trace `IndexError` (reproduit,
    `exp/doctor_cases.py`). Sans `--deep`, la ligne dit « lecture impossible (IndexError) », sans conseil.
  - `doctor.py:362-367` : seul `Refused` est attrapé autour de `check_and_sign`. Une transaction mal formée
    qui ferait lever `solana_tx.inspect` (`keys[ix.program_id_index]`, `solana_tx.py:143`, hors `try`)
    sortirait en trace. Ce cas est déduit de la lecture, non reproduit.
  - `cli.main` n'a pas de filet général : une trace n'est pas masquée.
- **Correction** :
  - `missing()` de Jupiter : « aucune paire déclarée dans venues.jupiter.pairs » ;
  - dans `_deep`, `except Exception` → `[INDISPONIBLE]`, avec « transaction illisible (type) » (rien n'est
    signé) ;
  - en option, un filet dans `main()` qui affiche le type de l'exception, masqué.

#### m3. Délais : `--deep` et `probe kalshi` relancent, sans le dire
- **Où** : `doctor.py:345` (`JupiterHttp` : 6 essais, recul, débit de 0,5 req/s sans clé) et `probe.py:137`
  (`KalshiHttp._read` : 6 essais de 15 s).
- **Mesuré** (`exp/deep_delay.py`) :
  - `/swap/v2/order` en 503 : `doctor --deep` met **25,8 s** pour 6 essais, sans rien afficher pendant
    l'attente ;
  - 429 avec `x-ratelimit-reset` à +30 s : **160,4 s** pour 6 essais ;
  - le plafond par attente est de 120 s, soit jusqu'à environ 10 min en théorie.
  - Hôte muet : 6 × 10 s, plus le recul, soit environ 85 s.
  - `probe kalshi` sur une démo injoignable : 6 × 15 s, plus le recul, soit environ 105 s avant l'erreur.
  - Le message de `--deep` répète le chemin : « /swap/v2/order : /swap/v2/order : abandon après 6 essais ».
- **Correction** :
  - un seul essai pour le doctor, comme `_get` (`JupiterHttp(..., )` avec un nombre d'essais en
    paramètre) ;
  - ou bien afficher « signature à blanc : demande de l'ordre (jusqu'à N s)… » avant l'appel ;
  - ne pas préfixer deux fois le chemin.

#### m4. `probe kalshi` : un ordre rempli est annoncé comme une annulation ratée ; pas de `post_only`
- **Où** :
  - `probe.py:185-195` : pas de `post_only`, alors que l'adaptateur le pose pour un GTC
    (`kalshi/execution.py:489-490`) ;
  - `probe.py:205-211` : l'état `executed` n'est pas regardé avant l'annulation.
- **Scénario** : un marché dont l'offre OUI est à 0,01 (issue quasi certaine à NON) remplit l'achat.
  Expérience (`exp/kalshi_cases.py`, cas `filled`) : « Relu : executed. », puis « erreur : annulation
  refusée (not_found : order not found) : annulez l'ordre ord-1 sur demo.kalshi.co. ». L'utilisateur
  cherche un ordre qui n'existe plus, et détient 1 contrat de démo. Le plan affiché promettait pourtant
  « il reste au carnet sans être exécuté » (`probe.py:154-155`).
- **Correction** :
  - `"post_only": True` dans le corps : Kalshi refuse au lieu de remplir ;
  - si la relecture dit `executed`, l'écrire (« rempli à 0,01 $ : vous détenez 1 contrat de démo, rien à
    annuler »), puis code 1 ;
  - dans le plan, « il reste au carnet » devient vrai avec `post_only`.

#### m5. `probe kalshi` : après une création ambiguë, la sonde ne cherche pas l'ordre
- **Où** : `probe.py:197-202`.
- **Scénario** : `ReadTimeout` ou 500 après l'envoi. Expérience : « ordre refusé ou issue inconnue (erreur
  réseau (ReadTimeout)). Vérifiez sur demo.kalshi.co qu'aucun ordre brotrading-probe-… n'est resté au
  carnet. » Le site de Kalshi n'affiche pas le `client_order_id`, à confirmer : l'utilisateur ne sait pas
  quoi chercher.
- **Correction** :
  - comme l'adaptateur (`_resolve`, `kalshi/execution.py:555-577`), relire `orders_for(ticker, shard)`
    deux fois, retrouver l'ordre par son `client_order_id`, et l'annuler ;
  - sinon, le décrire par ce que le site montre : « achat d'1 contrat OUI à 0,01 $ sur <ticker> ».

#### m6. `probe kalshi` : le marché par défaut vient de la production
- **Où** :
  - `probe.py:104` : premier de `venues.kalshi.markets` ;
  - `markets.py:117` : `markets kalshi` cherche en **production**.
- **Scénario** : un ticker de production absent de la démo donne « erreur : lecture impossible sur la démo
  de Kalshi : /markets/X : HTTP 404 … », sans conseil. Aucune commande de BroTrading ne liste les marchés de
  la démo. L'écart réel entre la démo et la production n'a pas pu être vérifié (aucun réseau).
- **Correction** : sur un 404 du marché, dire « marché absent de la démo : choisissez-en un sur
  demo.kalshi.co, puis `--ticker <ticker>` ». Le README peut le dire aussi (L8-N2).

#### m7. Garde Polymarket : solide sur 0.20.0, mais posée sur un seul point de passage
- **Où** : `probe.py:240-247`. La garde surcharge `_request`.
- **Risque** : une version future du SDK (aujourd'hui épinglé) pourrait envoyer par une autre méthode, ou
  par `self._client` directement. La garde ne verrait rien, sans échec visible. Une lecture JSON-RPC (POST)
  est refusée elle aussi : c'est sûr, mais le message serait trompeur (« le portefeuille … n'est pas prêt
  (… POST , refusé) », `probe.py:310-312`).
- **Correction** :
  - doubler la garde au niveau httpx : dans `GuardedTransport.__init__`, après `super().__init__`, ajouter
    à `self._client.event_hooks["request"]` un crochet qui lève `WriteRefused` sur toute méthode autre que
    GET ;
  - vérifier au chargement que `"_request" in vars(original)` (ou dans sa MRO), sinon refuser de lancer la
    sonde.

#### m8. Les messages disent `brotrading …`, le README `uv run brotrading …`
- **Où** : `doctor.py:63, 145, 150, 154, 181, 267, 333, 337` ; `probe.py:107-108, 115, 263, 278, 286, 308,
  312, 318` ; les `missing()`.
- **Effet** : sur un poste où l'environnement n'est pas activé (le cas du README), la commande copiée
  échoue (« n'est pas reconnu »).
- **Correction** : écrire `uv run brotrading …` dans les messages, ou une phrase du README : « les commandes
  citées par BroTrading se tapent `uv run brotrading …` ».

#### m9. Affichage des montants : un point d'un côté, une virgule de l'autre
- « Solde de démo : 250.00 USD. » et « Solde : 250.50 pUSD. » (`probe.py:177, 353`), à côté de « 0,01 $ »
  (`probe.py:154-156`).
- **Correction** : une virgule partout.

#### m10. Coffre illisible : les variables d'environnement sont ignorées par `missing()`
- **Où** :
  - `venues/__init__.py:36-42` : `has_secret` vaut False si `store is None` ;
  - `doctor.py:103-109` : `_secret` se rabat sur la variable.
- **Effet** : coffre en panne, mais clé en variable : `[À FAIRE]` « clé absente » à tort. Cas rare.
- **Correction** : construire `VenueContext` avec un `SecretStore` limité aux variables, ou se rabattre sur
  `env_name()` dans `has_secret`.

#### m11. Sondes : la sortie normale n'est pas masquée (le doctor, lui, masque chaque ligne)
- **Où** : `probe.py:85-363`. `out` et `err` sont les `print` de `cli.py:19-24`. Seuls les textes passés
  par `_clean` sont masqués. Dans `doctor`, au contraire, chaque ligne passe par `_clean`
  (`doctor.py:85-91`).
- **Preuve** : les mutants K15 et P13 affichent l'identifiant Kalshi ou la clé L2 par `out`. Le secret sort
  en clair, malgré `register_secret` (tués par `no_secret`). Aucun `out` actuel n'affiche de secret : c'est
  une défense en profondeur absente, pas une fuite.
- **Correction** : envelopper `out` et `err` dans les deux sondes (`lambda t: out(_clean(t))`), comme
  `_emitter` du doctor.

#### m12. Style : trois lignes vides avant `check_and_sign`
- **Où** : `venues/jupiter/execution.py:147-150`.
- `ruff check` passe, mais `ruff format --check` reformaterait. Sans effet.

### Refonte de `check_and_sign` (comparée à 569e2b4)
- **Équivalente.** La fonction de module reprend le corps de l'ancienne méthode, dans le même ordre :
  contrôles, inspection, rappel `on_programs` **avant** le test `report.problem`, puis signature.
- La méthode `_check_and_sign` passe `self._keypair`, `self._programs` et `on_programs=self._log_programs`.
  L'exécution live est donc inchangée.
- Preuves du chantier : IT-08 (10 passed) et `test_d024_renfort_lot3` (41 passed) sur l'arbre du lot 7b
  (`JOURNAL.md:233, 236`).

---

## Table des mutants (oracle IT-16 gelé, copie intacte, un mutant par course `run_serial.sh`, `-x`)

57 mutants : **44 tués, 7 équivalents, 6 survivants**. Les définitions sont dans
`review-lot7b/mutants.py`, les sorties dans `review-lot7b/res/<id>.txt`, le bilan dans `res/summary.txt`.
Le premier lancement a été arrêté par la limite de temps des tâches de fond après P09 : P09 à P14 ont été
relancés.

| Id | Mutation | Issue | Test qui tue (premier échec) |
|---|---|---|---|
| M01 | doctor : lecture publique en **POST** | tué | `test_doctor_all_green…` (`_only_get`) |
| M03 | `--deep` envoie la transaction signée à **`/execute`** | tué | `test_deep_signs…[simple]` (POST vu par le routeur) |
| M04 | `--deep` sans `taker` | tué | `test_deep_signs…[simple]` |
| M05 | `--deep` sur 1 000 USDC | tué | `test_deep_signs…[simple]` (≤ 10 USD) |
| M06 | `--deep` : refus d'inspection affiché OK | tué | `test_deep_refuses…[drain]` |
| M07 | `--deep` : refus hors du code de sortie | tué | `test_deep_refuses…[drain]` |
| M08 | Kalshi lu sur la démo en papier | tué | `test_doctor_all_green…` |
| M09 | Kalshi lu en production en live démo | tué | `test_kalshi_status…[live-demo]` |
| M10 | config invalide : **code 1** au lieu de 2 | tué | `test_missing_or_invalid_config…[absente]` |
| M11 | Firecrawl compte dans le code | tué | `test_wallet_firecrawl_and_webhook…[injoignable]` |
| M12 | wallet affiche la clé entière (masque en place) | équivalent | le masque la remplace : rien ne fuit (défense en profondeur) |
| M13 | masque des secrets rangés retiré (aucune fuite ajoutée) | équivalent | aucun chemin n'affiche de secret |
| M14 | aucun masque du tout (aucune fuite ajoutée) | équivalent | idem |
| M15 | wallet affiche la clé **moins 1 caractère** | **survit** | 63 caractères hex de la clé EVM, ni masqués (les motifs veulent 64), ni vus : `no_secret` cherche la valeur exacte |
| M16 | Jupiter jamais lu (« hors ligne ») | tué | `test_doctor_all_green…` |
| M17 | plateforme désactivée lue quand même | tué | `test_disabled_platforms…` |
| M18 | `missing()` toujours en live | tué | `test_doctor_all_green…` |
| M19 | `[À FAIRE]` hors du code de sortie | tué | `test_missing_prerequisite…[predict-sans-cle]` |
| M20 | erreur imprévue de lecture (hors `ReadError`) affichée **OK** | **survit** | aucun cas d'exception imprévue dans l'oracle |
| M21 | Jupiter Prediction lu sans clé | tué | `test_doctor_all_green…` |
| M22 | lecture publique Jupiter **avec** `taker` | tué | `test_doctor_all_green…` |
| M23 | `--deep` demande un ordre même Jupiter désactivé | tué | `test_deep_with_jupiter_disabled…` |
| M24 | `--deep` : programme Token ajouté aux permis | équivalent | déjà dans `JUPITER_SWAP_PROGRAMS` (`solana_tx.py:42-45`) |
| M25 | `READ_TIMEOUT` à 600 s | **survit** | aucun test de délai (m3) |
| M26 | 4xx traité comme une réussite | tué | `test_unreachable…[predict-http-401]` |
| K01 | confirme sur « **o** » | tué | `test_probe_kalshi_without_an_exact_oui…[o]` |
| K02 | confirme sur « **OUI** » (`.lower()`) | **survit** | aucune réponse en majuscules parmi les cas refusés |
| K03 | confirme sur tout ce qui commence par « o » | tué | `…exact_oui…[o]` |
| K04 | production permise | tué | `test_probe_kalshi_refuses_production…` |
| K05 | hôte pris de `environment` (garde démo en place) | équivalent | `environment == "demo"` donne `DEMO_URL` |
| K06 | ordre envoyé **avant** la question | tué | `test_probe_kalshi_buys…[paper]` |
| K07 | pas d'annulation | tué | idem |
| K08 | prix 0,02 | tué | idem |
| K09 | vente au lieu d'achat | tué | idem |
| K10 | 2 contrats | tué | idem |
| K11 | IOC au lieu de GTC | tué | idem |
| K12 | refus : **code 0** | tué | `…exact_oui…[non]` |
| K13 | pas de relecture après l'annulation | tué | `test_probe_kalshi_buys…[paper]` |
| K14 | pas de relecture avant l'annulation | tué | idem |
| K15 | identifiant de clé affiché par `out` | tué | `no_secret` (la sortie des sondes n'est **pas** masquée, m11) |
| K16 | `--ticker` ignoré | tué | `test_probe_kalshi_ticker_option…` |
| K17 | plan sans ticker ni prix | tué | `…exact_oui…[non]` (`_plan_shown`) |
| K18 | PEM non enregistré au masque | équivalent | aucun chemin n'affiche le PEM |
| P01 | **garde retirée** | tué | `test_probe_polymarket_inactive_credentials…[refusees]` |
| P02 | **garde posée trop tard** (après `create`) | tué | idem |
| P03 | garde qui laisse passer `POST /auth/…` | tué | idem |
| P04 | garde POST seulement (DELETE et PUT passent) | **survit** | la sonde ne fait aucun DELETE avec le SDK 0.20.0 : invisible |
| P05 | garde jamais retirée | **survit** | invisible : `monkeypatch` restaure, et le processus CLI se termine |
| P06 | garde sur la classe d'origine du SDK, pas celle du moment | tué | `test_probe_polymarket_shows…` (réseau réel → proxy mort) |
| P07 | sans le conseil `polymarket setup` | tué | `…inactive_credentials…[refusees]` |
| P08 | `WriteRefused` : code 0 | tué | idem |
| P09 | approbations toujours complètes | tué | `test_probe_polymarket_reports_missing_approvals…` |
| P10 | code 1 si des approbations manquent | tué | idem |
| P11 | solde à la mauvaise échelle | tué | `test_probe_polymarket_shows…` |
| P12 | identifiants L2 non masqués (aucune fuite ajoutée) | équivalent | aucun chemin ne les affiche |
| P13 | clé L2 affichée par `out` | tué | `no_secret` |
| P14 | identifiants L2 non passés (le SDK les crée) | tué | `test_probe_polymarket_shows…` (POST refusé par la garde, code 1) |

**Lecture des survivants.**
- Aucun ne touche la lecture seule, l'écriture avant « oui », la production, `/execute` ou la garde
  Polymarket telle que le SDK 0.20.0 s'en sert.
- Renforts possibles de l'oracle, à faire par D-016 (oracle gelé, à rouvrir seulement par décision) :
  - `OUI\n` dans les réponses refusées (K02) ;
  - un secret partiel, par exemple les 63 premiers caractères (M15) ;
  - une lecture qui lève une exception imprévue (M20) ;
  - un `DELETE` tenté par le SDK (P04) ;
  - `secure.SyncTransport` relu après la sonde (P05) ;
  - un Ctrl+C simulé (MA1, sans mutant possible ici).

---

## Relecture courte du lot 8 (README.md et install.ps1, `git diff eee4b4d 54b9c9e`)

### Constats de la première relecture traités
- **B1** (clé Jupiter pour Jupiter Prediction) : traité. Les lignes 80, du bloc `markets` et de la section
  Jupiter Prediction sont reprises.
- **M1** (console à rouvrir) : traité, dans le README et à la fin du script (`$uvInstalled`).
- **M2** (codes de sortie) : traité. `Invoke-Checked` suit chaque appel natif, `uv run --locked` est en
  place, et un conseil `uv self update` accompagne l'échec du sync.
- **M3** (activation) : traité, `uv run brotrading …` dans tous les blocs de code. Aucun bloc ne commence
  plus par `brotrading` (vérifié par awk).
- **M4** (kill depuis une autre console, `BROTRADING_HOME`) : traité.
- **M5** (reprise après le kill) : traité, avec les causes, les deux marches et la persistance de `KILL`.
- **M6** (`ema_cross` sur FAKE) : traité. `DEMO/USD.FAKE` et les paramètres existent
  (`strategies/builtin/ema_cross.py:11-14`).
- **M7** (premier ordre live) : traité. `demo` sur `SOL/USDC.JUPITER`, `amount_usd: 4` sous un plafond de
  5, `interval_secs: 60`, `--duration 90` : un achat, puis une revente. Les paramètres existent
  (`demo.py:11-13`).
- **M8** (YAML collé) : traité. `config check` affiche bien « plateformes activées » (`cli.py:90`).
- **M9** (jamais essayé en vrai) : traité.
- **M10** (`--flatten` limité au registre) : traité.
- **Mineurs m1 à m20** : traités, avec ces précisions :
  - m1 : le BOM est bien présent (`ef bb bf`) ;
  - m2 : x64 testé par `PROCESSOR_ARCHITECTURE`/`W6432` ;
  - m16 : la grille Kalshi n'est plus un écart, puisque D-032 refuse aussi en papier un prix hors grille
    (`REGISTRE.md`, D-032). Son absence de la liste est donc juste ;
  - m20 : `secret forget`, la mise à jour et le dossier `strategies\` sont ajoutés.

### Restants (anodins)
- Trois mentions en texte courant sans `uv run` : `README.md:259` (`brotrading wallet forget`), 643
  (`brotrading secret list` et `forget`) et 683 (`brotrading kill`). Il faudrait les aligner.

### Nouveaux
- **L8-N1, bloquant tant que D-036 B n'est pas livré.**
  - **Dit** : « Ctrl+C dans la console du bot, qui l'arrête proprement (ordres au repos annulés) »
    (`README.md:589`). Les lignes 82 et 681-683 l'impliquent aussi.
  - **Vrai à `a36ae9c`** : rien n'est annulé à l'arrêt.
    - `_bro_before_stop` (`strategies/base.py:727-736`) ne fait que journaliser.
    - `manage_stop` vaut False (`node.py:165`).
    - C'est le M-2 de la relecture du lot 6 (`preuves/lot6/review_lot6.md:110-119`). Le correctif est
      D-036 B (`tests/acceptance/test_d036_renfort.py:8-9`), oracles en cours, code pas encore écrit.
  - **Effet** : l'utilisateur coupe le bot par Ctrl+C en croyant ses ordres GTC Kalshi ou Polymarket
    annulés. Ils restent au carnet et peuvent être remplis : de l'argent réel.
  - **Correction** :
    - livrer D-036 B avant la livraison ;
    - sinon, écrire « Ctrl+C arrête le bot, mais **n'annule pas** ses ordres au repos : posez d'abord
      `uv run brotrading kill` (qui les annule), attendez la ligne CRITICAL, puis Ctrl+C ».
- **L8-N2, mineur. `probe kalshi` : prérequis non dits.**
  - La section « Diagnostic » ne dit pas que la sonde exige :
    - `environment: demo` ;
    - un `kalshi_api_key_id` et un PEM **de la démo** (lus même en papier : `probe.py:112-130`) ;
    - un marché qui existe sur la démo (`--ticker`, m6).
  - Le coffre n'a qu'un `kalshi_api_key_id` : un utilisateur déjà en production doit savoir comment sonder
    la démo sans écraser sa clé.
  - **Correction** : un fichier `probe-kalshi.yaml` à part (`environment: demo`, `private_key_path` vers le
    PEM de démo), lancé par `uv run brotrading probe kalshi --config probe-kalshi.yaml --ticker <ticker de
    la démo>`, avec `$env:BROTRADING_KALSHI_API_KEY_ID` posée pour cette console seulement.
- **L8-N3, mineur. `private_key_path` sous Windows : le YAML casse entre guillemets doubles.**
  - Le README met entre guillemets doubles ses autres valeurs (`funder: "0x…"`, `markets: ["…"]`).
  - Vérifié : `p: "C:\Users\moi\kalshi.pem"` donne `ScannerError` (`\U` est un échappement YAML). Sans
    guillemets, ou entre guillemets simples, c'est correct.
  - **Correction** : un exemple `private_key_path: 'C:\Users\vous\cles\kalshi.pem'   # guillemets simples`.

### La section « Diagnostic : doctor et sondes » dit-elle vrai sur le code du lot 7b ?
**Oui.**
- Les quatre états sont justes, avec la commande quand il manque quelque chose : `missing()`, wallet,
  webhook, clé Jupiter.
- `--deep` demande, inspecte et signe localement, sans jamais envoyer.
- `probe kalshi` en démo seulement : solde, « oui », 1 contrat au prix le plus bas, relu puis annulé.
- `probe polymarket` en lecture seule, et « aucune écriture ne peut partir » (vrai pour le SDK 0.20.0
  épinglé).
- Seule nuance : « sans rien écrire nulle part ». `doctor` crée le dossier de données s'il n'existe pas
  (`paths.py:25-26`, par `data_dir()`). Sans effet.

---

## Ce qui n'a pas pu être vérifié
- **Vrai Windows** :
  - Ctrl+C dans une console Windows pendant `sys.stdin.readline()` sous `asyncio.run` (MA1, reproduit
    seulement dans un pty Linux) ;
  - comportement de `uv run` quand il relaie Ctrl+C ;
  - exécution de `install.ps1` sous PowerShell 5.1.
- **Vraies plateformes** (aucun réseau, par consigne) :
  - un achat à 0,01 sur la démo de Kalshi reste-t-il au carnet ? `post_only` est-il accepté ?
  - les marchés de production existent-ils sur la démo ?
  - le site de démo montre-t-il le `client_order_id` ?
  - quotas et `x-ratelimit-reset` réels de Jupiter sans clé (m3) ;
  - forme réelle de `/health/liveness` de Firecrawl.
- **SDK Polymarket** : seule la version 0.20.0 installée a été lue. Une montée de version reste à relire
  (m7).
- **Robustesse de `solana_tx.inspect`** face à un message v0 mal formé (m2) : déduite de la lecture, non
  reproduite.
