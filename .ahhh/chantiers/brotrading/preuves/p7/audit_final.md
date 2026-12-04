# Audit final indépendant (P7) — BroTrading

- **Objet** : branche `claude/loving-einstein-ag5cc1`, commit `0f74f2a` (code et tests), relu dans un worktree détaché
  (`scratchpad/audit-0f74f2a`). Docs relues dans l'arbre principal (HEAD `e35fcb3`, qui n'ajoute que des
  documents depuis `0f74f2a` : README §Limites, GESTES_PROD, RECHERCHE ; D-039 en cours, non commité).
- **Relecteur** : agent neuf, n'a écrit ni le code ni les tests. Aucun appel réseau vers une plateforme, aucun
  fichier du dépôt modifié, rien de commité.
- **Méthode** : lecture des chemins d'argent (`venues/*/execution.py`, `solana_tx.py`, `risk.py`, `rules.py`,
  `strategies/base.py`, `modes.py`, `node.py`, `cli.py`), des secrets (`secrets.py`, `logs.py`, `redact.py`,
  `wallet.py`), de la config, des tests et de la doc ; contrôle des 44 empreintes d'oracles (toutes égales à
  `FEATURES.json`, aucun test hors gel) ; trois sondes ciblées sur copie, par `run_serial.sh`
  (`scratchpad/audit_p7/`, sortie `batch.out`).

## Verdict de readiness : **pas prêt** (à `0f74f2a`), **prêt avec réserves** dès que B-1 et B-2 sont levés

Les chemins d'argent tiennent bien les invariants (papier sans client réel, triple consentement, règles puis
RiskGuard avant tout `submit_order`, kill switch relu juste avant l'envoi, aucun second envoi après une issue
ambiguë pour Jupiter, Jupiter Prediction et Kalshi, inspection avant signature, secrets masqués). Rien de ce
que j'ai trouvé n'envoie un ordre réel sans les trois consentements ni au-delà du plafond par ordre.
Mais deux défauts bloquent le **premier** geste de `GESTES_PROD.md` tel qu'il est écrit :
- B-1 : le code ne peut pas arriver chez l'humain dans la bonne version (bundle périmé, GESTES non finalisé) ;
- B-2 : un test gelé est rouge à `0f74f2a` ; le geste B4 (« un échec ⇒ STOP ») s'arrêterait là.
Les deux sont courts à lever. Ensuite : papier, sondes, démo Kalshi et premier ordre Jupiter de 4 USD peuvent
partir ; M-1 (Kalshi), M-3 et M-4 (Polymarket) sont à traiter avant le live sur ces plateformes ; M-5 dès le premier achat Jupiter Prediction (programme à épingler).

## Constats

### Bloquants

**B-1 · Livraison : le bundle que GESTES_PROD fait cloner est périmé, et GESTES_PROD est encore un brouillon**
- Où : `/home/user/BroTrading/brotrading.bundle` (non suivi, ignoré par `*.bundle`) ; `GESTES_PROD.md:1,5,20,29,35,59`.
- Constat : `git bundle list-heads brotrading.bundle` → `397fce9` (« handoff de fin du lot 2 », 2026-12-02 23:43),
  63 commits avant `0f74f2a` : ni Jupiter, ni Kalshi, ni Polymarket, ni doctor. Le push reste refusé (D-006),
  donc A1 « avec le fichier `brotrading.bundle` reçu dans l'application Claude » livrerait ce code-là si on
  envoie ce fichier. GESTES_PROD dit encore « BROUILLON », « commit `eee4b4d` », « commit à relever en P7 »
  (A1 demande de comparer à ce commit), R7 « à faire (lot 7b) » alors que 7b est livré, R1 « à relever ».
- Scénario : l'humain clone le bundle, installe, et fait tourner une version du lot 2 ; ou ne peut pas vérifier
  qu'il a la bonne version.
- Correction : au commit final, `git bundle create brotrading.bundle claude/loving-einstein-ag5cc1`, puis
  `git bundle verify` et `list-heads` ; écrire dans GESTES_PROD le commit final et le sha256 du bundle, à
  vérifier par l'humain (`Get-FileHash`) ; retirer « BROUILLON », mettre à jour R1, R7 et le relevé. Supprimer
  `BroTrading-ahhh.bundle` et l'ancien `brotrading.bundle` de l'arbre pour qu'aucun ne parte par erreur.

**B-2 · Un oracle gelé est rouge à `0f74f2a` ; GESTES_PROD B4 exige « tout passe »**
- Où : `tests/acceptance/test_d032_renfort.py::test_m1_signing_failure_is_rejected_at_once` ; `GESTES_PROD.md:86-91`.
- Constat : défaut de l'oracle (il compte la lecture des ordres au repos faite à la connexion), déjà diagnostiqué
  (`preuves/d032/oracle_signature.txt`, `vert2.log` : 1 failed, 44 passed). Sonde de cet audit sur `0f74f2a` :
  `1 failed` (`test_d032_renfort.py:1161: AssertionError`), alors que le code rejette bien net (« signature
  impossible (ValueError) : rien n'est parti »). D-039 (09:47Z) applique une version stricte, **non commitée** au moment de l'audit
  (`git status` : `M tests/acceptance/test_d032_renfort.py`, `M test_it20_kalshi_exec.py`).
- Scénario : à B4, l'humain voit un échec et s'arrête (consigne « un échec ⇒ envoie-moi la sortie ») ; la
  non-régression P7 sur `0f74f2a` aura aussi ce rouge.
- Correction : commiter D-039 avec les empreintes, relancer au moins `test_d032_renfort.py` et
  `test_it20_kalshi_exec.py` sur un worktree propre du commit final, et ne livrer que ce commit (B-1).

### Majeurs

**M-1 · Régression de D-036 D : un prix NON tiré du carnet OUI (Kalshi) est refusé « hors de la grille » ;
la liquidation d'une position NON peut être abandonnée à tort**
- Où : `strategies/base.py:700` (miroir `1.0 - mirror[1]` en flottant) → `take` `:543,553` → `limit` `:516`
  → `_bro_price` `:439-445` (refus si la représentation décimale du flottant a plus de décimales que
  l'instrument, 4 pour Kalshi) ; liquidation `:919,931`.
- Constat : avant D-036 D, `Price(float, précision)` absorbait le bruit de flottant ; depuis, 40 prix OUI sur 99
  (0,01 à 0,99) donnent un prix NON miroir refusé (ex. 1 − 0,07 = 0,9299999999999999). Le miroir sert dès que
  l'instrument NON n'est pas suivi (le client de données ne publie que les instruments abonnés,
  `kalshi/data.py:169-209`). Sonde de cet audit (`audit_p7/mirror_price.py`, code de `0f74f2a`) : OUI 0,33/0,34 → prix d'achat NON 0.6699999999999999, « hors de la grille : 4 décimale(s) au plus » ; OUI 0,57/0,58 → 0.43000000000000005, refusé ; OUI 0,06/0,07 → 0,94, accepté.
- Scénario : sous `kill --flatten`, une position NON (gardée dans `positions.json` d'une session précédente,
  ou achetée par une stratégie qui ne suit que le OUI) a une référence miroir non nulle, donc n'est jamais
  « surveillée » (`:920-924`) ; chaque tour, `take` est refusé, compté comme échec (`:938`), et au 3e l'instrument
  est abandonné : CRITICAL « position à solder à la main ». Même refus pour un achat `take(NO, …)` sans `watch(NO)`.
  Aussi : toute stratégie maison qui calcule un prix (`bid + 0.01`, `1 - p`) est refusée au hasard des flottants
  (0,57 − 0,01 = 0,5599999999999999), sans que le README le dise.
- Correction : calculer le miroir en `Decimal` et le ramener à la précision de l'instrument (c'est un prix de
  marché, pas un prix choisi) ; dans `_bro_price`, juger le nombre de décimales sur `round(price, 12)` (comme
  `_floor` le fait déjà) pour ne refuser que les vrais prix plus fins que la grille. Oracle : flatten d'une
  position NON non suivie, et `take(NO)` sans `watch(NO)`, sur les prix OUI qui produisent le bruit.

**M-2 · Le harnais et la CI ne lancent pas les renforts récents : leur « vert » ignore ~200 tests de sécurité**
- Où : `scripts/verify.py:183-189` (`--fast` = vérifications des items `passing`) ; `FEATURES.json` `items[].verification` ;
  `.github/workflows/ci.yml:20,37,39`.
- Constat : les vérifications des items ne citent que `test_it*`, `test_d020`, `test_d022`, `test_d024_*`. Ni
  `test_d027_renfort.py` (expiration et `Failed` de Jupiter Prediction), ni `test_d032_renfort.py` (issue ambiguë
  Kalshi), ni `test_d036_renfort.py` (modify refusé, annulation à l'arrêt, kill sur toute stratégie, grille),
  ni `test_d037_renfort.py` (webhook borné), ni `test_d038_renfort.py` (sondes) ne sont lancés par
  `verify.py --fast|--full` ni par la CI. Leurs empreintes sont contrôlées, pas leur résultat.
- Scénario : une régression sur un invariant d'argent corrigé en D-027 à D-038 passe la CI et `verify.py`.
- Correction : ajouter chaque renfort à la vérification de son item (IT-10 ← d027 ; IT-20 ← d032 ;
  IT-05/IT-11 ← d036 ; IT-13 à IT-15 ← d037 ; IT-16 ← d038), ou faire lancer tout `tests/acceptance` par
  `--full`. Revoir `timeout-minutes: 30` de la CI (la suite prend 60 à 75 min ici).

**M-3 · CA-4 : le cycle live ordre limite → annulation Polymarket n'est prouvé nulle part, et GESTES_PROD n'a pas le geste**
- Où : `FEATURES.json` `_verification_humaine.CA-4` (« probe polymarket + premier ordre minuscule (D-014) ») ;
  `GESTES_PROD.md:134-147,182` ; `probe.py` (`probe polymarket` est en lecture seule).
- Constat : D-014 confie la preuve live de CA-4 à une sonde humaine avec un « premier ordre minuscule ». La partie
  E ne fait que `polymarket setup` et `probe polymarket` (lecture) ; la partie G propose ensuite Jupiter
  Prediction et Kalshi, pas Polymarket. Le cycle « placé et annulé » en live, cœur de CA-4, ne serait donc
  jamais vu avant un usage réel.
- Correction : ajouter un geste E5 : config live Polymarket, une stratégie (ou un script) qui pose un achat GTC
  au plus bas prix de la grille, à la taille minimale, puis Ctrl+C ; attendu : « annulation de 1 ordre(s) ouvert(s) »
  et aucun ordre restant sur polymarket.com. Ou dire franchement au rapport que CA-4 live reste non prouvé.

**M-4 · Arrêt par `--duration` avec Polymarket en live : délai d'arrêt (30 s) ≥ `STOP_TIMEOUT_SECS` (30 s)**
- Où : `venues/polymarket/__init__.py:226` (`with_delay_post_stop_secs(30)` et déconnexion 30 s) ; `node.py:51,279`
  (`asyncio.wait_for(task, 30)`) ; `node.py:409-413`.
- Constat : Nautilus attend `delay_post_stop` après l'arrêt du trader, puis déconnecte (défauts lus ici :
  10 s et 10 s ; Polymarket les porte à 30 et 30). `wait_for` coupe à 30 s : `TimeoutError`, tâche du nœud
  annulée avant la déconnexion des clients, « le nœud s'est arrêté sur une erreur », code 1, `dispose()` sauté.
  Sonde de cet audit (FAKE en papier, seul changement : `with_delay_post_stop_secs(30)` comme Polymarket live) :
  `--duration 3` → « durée atteinte » à 10:12:30, puis à 10:13:00 « le nœud s'est arrêté sur une erreur :
  TimeoutError », « arrêt après erreur », code 1 après 33,2 s (au lieu de « arrêt propre », code 0).
- Scénario : `run --live --duration N` avec Polymarket activé finit toujours en erreur ; les clients Kalshi et
  Jupiter éventuellement actifs ne passent probablement pas par leur `_disconnect` (tâche annulée) (Kalshi : annulations finales et WARN
  « ordre resté chez Kalshi » sautés). Ctrl+C et Ctrl+Pause ne passent pas par ce `wait_for`.
- Correction : `STOP_TIMEOUT_SECS` ≥ délai d'après-arrêt + délai de déconnexion + marge (par exemple 75 s), ou
  calculé depuis le constructeur ; oracle sur un nœud papier avec un délai d'après-arrêt de 30 s.

**M-5 · Jupiter Prediction : la transaction peut appeler n'importe quel programme avec le wallet**
- Où : `venues/jupiter_predict/execution.py:574-585` (`allowed_programs=None`) ; `solana_tx.py:163-183`.
- Constat : limite acceptée par D-024 (programme non documenté), seulement journalisée. L'inspection ne décode
  que les instructions System et Token de premier niveau ; un programme inconnu qui reçoit la signature du
  wallet peut, par appel interne, débiter tout compte de jeton dont le wallet est l'autorité.
- Scénario : une réponse de `/orders` fausse (API bêta compromise ou boguée) fait signer une transaction qui
  vide le wallet ; la seule borne est le contenu du wallet dédié.
- Correction : au premier achat réel de G, relever l'identifiant du programme Jupiter Prediction (WARN « programme
  non standard ») et l'épingler (liste fermée comme pour Swap, réglable) ; à défaut, `simulateTransaction` avec
  contrôle des variations de solde du wallet avant signature. Garder le wallet dédié peu provisionné.

**M-6 · Frais réseau Jupiter hors PnL et hors limites, jusqu'à 0,01 SOL par transaction quelle que soit la taille**
- Où : `venues/jupiter/execution.py:558` (commission `Money(0, …)`) ; `solana_tx.py:59,148-161` ;
  `strategies/base.py:793-806`.
- Constat : les frais de signature et de priorité payés par le wallet sont bornés à 0,01 SOL par transaction
  (et aux frais annoncés par Jupiter), mais jamais comptés : le fill porte une commission nulle, donc
  `max_daily_loss_usd` ne les voit pas, et rien ne les rapporte à la taille de l'ordre.
- Scénario : une stratégie qui échange 4 USD toutes les minutes paie des frais (jusqu'à ~2 USD par swap à
  200 USD le SOL) qui vident le SOL du wallet sans jamais déclencher la perte du jour.
- Correction : compter dans la commission du fill les lamports de frais lus dans la transaction (connus à
  l'inspection) convertis en USD, et refuser de signer si les frais dépassent une part de la valeur de l'ordre
  (`risk.max_fee_bps`, par exemple 100). À défaut, le dire dans le README (limites connues).

### Mineurs

- **m-1 · Clés YAML en double acceptées en silence** (`config.py:471`, `yaml.safe_load`) : un second `risk:` collé
  en bas l'emporte sur le premier. Le README prévient (l.118-121), mais `config check` n'affiche pas les limites.
  Correction : chargeur qui refuse les doublons, et afficher `max_order_usd` / `max_daily_loss_usd` dans `config check`.
- **m-2 · Ctrl+C ou fin d'entrée à l'invite `LIVE` ou à `wallet import`** : `KeyboardInterrupt` / `EOFError`
  non attrapés (`cli.py:116-119,343-349`) → trace Python. Rien ne part (pas de live), mais c'est la seule trace
  brute de l'outil. Correction : attraper et dire « confirmation annulée : mode papier » / « import annulé ».
- **m-3 · Messages qui contredisent le README** : `cli.py:297` (« le bot refuse tout nouvel ordre ») et
  `strategies/base.py:754` (« aucun nouvel ordre ») alors que les ventes qui réduisent une position passent
  (README l.619, et c'est voulu pour la liquidation). Correction : « refuse tout achat ; les ventes qui
  réduisent une position restent permises ».
- **m-4 · Registre des positions jamais nettoyé** : README l.409-410 dit que le registre garde une position
  Kalshi réglée « jusqu'à une vente refusée », mais aucun code ne la retire (`risk.py:378-399`, pas de
  méthode d'oubli). Une position réglée (Kalshi, Jupiter Prediction) ou vendue à la main (Jupiter) reste dans
  `positions.json` : écart CRITICAL à chaque démarrage Kalshi, liquidation abandonnée après 3 refus, et sur
  Jupiter `kill --flatten` vendrait du SOL du wallet (la réserve de frais). Correction : commande
  `brotrading positions` (lister, oublier un instrument) ou procédure écrite ; corriger la phrase du README.
- **m-5 · Deux `USD_LIKE` divergents** : `risk.py:87` (USD, USDC, USDT, PUSD) et `venues/jupiter/__init__.py:21`
  (USDC, USDT, USD, PYUSD, USDS). `doctor --deep` accepte une paire cotée en PYUSD dont tout ordre est refusé
  (`NO_USD_PRICE`) ; le papier y crédite un solde. Correction : une seule constante.
- **m-6 · Une stratégie suspendue peut encore envoyer** : `submit_order` (`base.py:609-613`) ne regarde que
  `_bro_stopping`. Une minuterie posée par `self.clock.set_timer` (non encadrée, dit le README) continue ; si
  le fichier `KILL` n'a pas pu être écrit (`base.py:1024-1026`) ou après `unkill`, ses achats passent.
  Correction : refuser dans `submit_order` tout ordre non réducteur quand `_bro_suspended`.
- **m-7 · Annulation à l'arrêt limitée aux ordres « ouverts »** (`base.py:980`, `orders_open()`) : un ordre
  Polymarket soumis mais pas encore accepté au moment de l'arrêt n'est pas annulé et peut rester au repos.
  Correction : inclure `orders_inflight()` de la stratégie, ou relire après le délai d'après-arrêt.
- **m-8 · Kill switch déjà posé au démarrage, sans `--flatten`** : `_bro_before_start` (`base.py:751-759`)
  n'annule pas les ordres retrouvés par la réconciliation (EXTERNAL Polymarket) ; D-036 C ne joue qu'à la
  transition. Correction : appeler `_bro_cancel_all()` aussi dans ce cas.
- **m-9 · Kalshi live sans verrou de compte** : le verrou live porte sur l'adresse du wallet (`node.py:312-319`) ;
  une config Kalshi seule n'en pose aucun, deux dossiers de données peuvent trader le même compte. Correction :
  verrou sur l'identifiant de clé Kalshi (haché).
- **m-10 · Bannière « ARGENT RÉEL » même pour Kalshi en démo seule** (`modes.py:19-28`, `cli.py:364-366`) :
  elle ne dit pas quelles plateformes sont en démo. Correction : ajouter « Kalshi : démo » aux détails.
- **m-11 · Jupiter Swap sans garde de prix contre la dernière cotation** (`jupiter/execution.py:150-205`) : seul
  `inAmount` est contrôlé ; `outAmount` n'est comparé à rien (Jupiter Prediction le fait, `:545-558`).
  Correction : refuser si `outAmount` s'écarte de plus de `max_slippage_bps` de la cotation de référence.
- **m-12 · RPC Solana sans nouvel essai sur 429** (`jupiter/rpc.py:36-52`) : avec le RPC public par défaut, un
  refus passager met l'état du compte en « inconnu » (aucun ordre), et 3 refus de suite pendant la lecture de
  chaîne de Jupiter Prediction donnent un statut inconnu et le kill switch. Sûr, mais bruyant. Correction :
  un recul borné sur 429 ; conseiller un RPC privé dans GESTES_PROD C.
- **m-13 · Coffre Windows : erreurs hors `KeyringError` non traduites** (`secrets.py:81-90`) : une
  `pywintypes.error` inattendue du Gestionnaire d'identification sort en trace au lancement. Correction :
  attraper `Exception` dans `KeyringBackend._call` (sans recopier le message).
- **m-14 · GESTES_PROD §R et G** (`GESTES_PROD.md:175-178,192`) : « `kill --flatten`, puis Ctrl+C » sans attendre ;
  l'arrêt coupe la liquidation (`base.py:775`). Correction : « attendez “liquidation terminée” (ou le CRITICAL
  “à solder à la main”) avant Ctrl+C ».
- **m-15 · Achat Polymarket « marchand » (D-036 E) jugé sur les seules cotations vues par la stratégie**
  (`base.py:634`, `_bro_quotes`, pas le cache) : sans `watch`, la règle ne joue pas (Polymarket refuserait).
- **m-16 · Nettoyage** : `PendingVenueSpec` et `_secret_hint` sans usage (`venues/__init__.py:5,55-81`) ;
  branches `store is None` mortes (`SecretStore()` ne lève jamais `SecretStoreError` : `node.py:156-161`,
  `venues/__init__.py:38-39`, `venues/jupiter/__init__.py:25-26`) ; `.gitignore` encore .NET et dont le
  commentaire cite un `brotrading.example.yaml` absent ; `docs/PLANNING.md` §6 ne liste pas `secret set|list|forget`.

## Tableau des critères d'acceptation

| CA | Verdict | Preuve (et ce qui manque) |
|---|---|---|
| CA-1 papier sans clé sous Windows | **partiel** | Linux : IT-06 `test_paper_run_from_init`, IT-01, IT-00 ; Windows : seulement la résolution du lock (IT-18, roues `win_amd64`) et la CI écrite mais jamais exécutée (push 403). Vérification humaine B1 à B4 à faire. |
| CA-2 changer de stratégie | **tenu** | IT-04 (nom, `--strategy`, fichier maison, Params stricts), IT-01, D-020 ; exemple maison du README lancé par IT-17. |
| CA-3 Jupiter Swap | **tenu localement** ; réel à prouver | IT-07, IT-08 (devis, inspection, signature partielle 2 signataires, `/execute`, ambigu = mêmes octets puis kill), D-024 lot 3, D-027 ; `doctor --deep` (IT-16). Réel : C4 et G. |
| CA-4 Polymarket | **partiel** | IT-11 (configs Nautilus, cycle limite/annulation/positions sur Sandbox), IT-19 (setup), D-036 ; le cycle live ordre/annulation n'est prouvé par aucun test ni geste (M-3). |
| CA-5 Kalshi | **tenu localement** (après D-039) | IT-12 (vecteurs RSA-PSS/Ed25519, démo par défaut), IT-20, `test_d032_renfort.py` (1 oracle rouge à `0f74f2a`, B-2) ; défaut M-1 sur le prix miroir ; réel : `probe kalshi` en démo (D). |
| CA-6 Jupiter Prediction | **tenu localement** | IT-09, IT-10, `test_d027_renfort.py`, D-036 I ; réserve M-5 (programme non épinglé) ; réel : achat de 5 USD (G). |
| CA-7 TradingView | **tenu** | IT-13 (secret à temps constant, 401, 413, 503, POST réel sur nœud papier), IT-14 (TA non bloquante), D-037. |
| CA-8 wallet Phantom | **tenu localement** | IT-02 (base58, tableau JSON, EVM, `wallet show`, repr masqué, PEM trop long refusé), D-020, scan de secrets (IT-00) ; réel : C2. |
| CA-9 Firecrawl | **tenu** | IT-15 (port, Firecrawl v2, éteint = indisponible, nœud réel), IT-16 (doctor), D-037 (local sans proxy). |
| CA-10 limites, kill, double consentement | **tenu** | IT-03 (3 consentements, verrou), IT-05 (plafond, liste blanche, perte du jour, kill, 3 erreurs, plafond moteur contre une stratégie hostile), D-022, D-036 C ; réserve : Polymarket n'a pas de kill au niveau de l'adaptateur (chemin direct `Strategy.submit_order`, documenté). |
| CA-11 matrice API > CLI > MCP | **tenu** | README §Matrice, IT-17. |
| CA-12 audit open source | **tenu** | `AUDIT_FONDATION.md` (critères écrits avant la notation, notation, spike, addendum D-004 rejugée), gate G1. |

## Réponses aux questions du brief

- **Argent réel** :
  - *Ordre réel en papier* : non. En papier, chaque plateforme installe le Sandbox ; aucune clé, aucun signataire
    Kalshi, variables `POLYMARKET_*` retirées (I1, IT-03, IT-11).
  - *Live sans trois consentements* : non (`modes.py:31-58`, confirmation lue seulement sur un terminal).
    Seule réserve : `BROTRADING_I_UNDERSTAND_LIVE=yes` remplace la saisie (voulu, README l.556-558).
  - *Au-delà des plafonds* : non par `BroStrategy` (RiskGuard sur la valeur en USD, jamais sous-estimée ;
    liquidation par tranches de 95 % du plafond) ; par le chemin direct Nautilus, seul le plafond du moteur
    borne, et seulement les instruments déclarés (documenté). Les frais ne sont pas dans le plafond (M-6).
  - *Sous kill switch* : achats refusés par le RiskGuard et, pour Jupiter, Jupiter Prediction et Kalshi, une
    seconde fois par l'adaptateur juste avant l'envoi ; ventes réductrices permises. Polymarket : garde
    `BroStrategy` seulement.
  - *En double après une issue ambiguë* : non pour Jupiter (mêmes octets), Jupiter Prediction (aucune
    resoumission, chaîne relue) et Kalshi (recherche par `client_order_id` 30 s, puis statut inconnu) ; trace
    `inflight/` relue au démarrage. Polymarket : laissé au client Nautilus (D-031), non couvert par I4.
  - *Transaction qui vide le wallet* : Jupiter Swap, borné par la liste de programmes et l'inspection, sauf
    un programme connu qui débiterait plus (pas de simulation) ; Jupiter Prediction, non borné (M-5).
  - *Fusions récentes* : D-032, D-037, D-038 n'ont cassé aucun invariant relu ; **D-036 D en a cassé un usage**
    (M-1, liquidation Kalshi) ; D-036 A, B, C, E conformes, avec m-7, m-8, m-15 en marge.
- **Secrets** : rien trouvé qui fuie. Masque posé à la création de chaque enregistrement (`logs.py:77-92`),
  clés enregistrées avant toute construction (`node.py:57-109`, `polymarket/__init__.py:205-207`,
  `kalshi/__init__.py:66-72`), raisons de rejet masquées avant Nautilus, réponses du webhook sans écho,
  `KILL` et `inflight/` sans secret, erreurs de clé sans valeur. Restent hors masque : le journal Rust de
  Nautilus (documenté) et une trace Python brute (m-2, m-13 ; sans secret dans les cas relus).
- **Windows** : ce qui peut casser au premier lancement, par ordre de probabilité : (1) arrêt par Ctrl+C ou
  Ctrl+Pause sous `uv run` jamais vu sur un vrai Windows (B3) ; (2) RPC Solana public limité (m-12) ;
  (3) suite de tests de 60 à 75 min, jamais passée sous Windows (CI jamais exécutée) ; (4) coffre : erreur
  hors `KeyringError` (m-13) ; (5) proxy : httpx lit le registre (sans PAC), le client Rust Polymarket
  probablement pas. Pare-feu : rien sur 127.0.0.1 ; invite seulement avec `host: 0.0.0.0`. Chemins : PEM entre
  guillemets simples (documenté) ; aucun chemin installé au-delà de ~100 caractères (pas de souci MAX_PATH).
  Fermeture de la console : R-006.

## Risques résiduels à écrire dans le rapport final

Nommés par le registre (toujours ouverts) : R-001 ordre non voulu ; R-002 fuite de clé ; R-003 doublures contre
API réelles ; R-004 accès selon le pays ; R-005 Nautilus en préversion ; R-006 ordres au repos après fermeture
de la console ; R-007 API Kalshi connue par le code Nautilus ; O-047 `KILL` corrompu perd `flatten` ;
O-090 encaissement Jupiter Prediction manuel ; O-135 arrêt de Kalshi après statut inconnu non fixé par un oracle.

Non nommés (à ajouter) :
1. **Signature aveugle Jupiter Prediction** (M-5) et **programme connu qui débite plus** (Swap, pas de
   simulation) : la borne réelle est le solde du wallet dédié.
2. **Polymarket hors D-024** : pas d'« un ordre à la fois », pas de trace `inflight`, issue ambiguë laissée au
   client Nautilus, kill switch non relu par l'adaptateur.
3. **Frais réseau hors PnL** (M-6) ; **aucune limite de fréquence d'ordres ni de perte cumulée** :
   `max_daily_loss_usd` se remet à zéro chaque jour UTC.
4. **Veille, hibernation, redémarrage par Windows Update** : même effet qu'une console fermée (R-006), sans
   prévenir ; ordres GTC Kalshi et Polymarket au repos pendant ce temps.
5. **Secret du webhook = jeton au porteur** : stocké chez TradingView, transite par le tunnel ; rejouable ;
   avec `tv_signal`, quiconque le détient passe des ordres jusqu'aux plafonds.
6. **Coffre Windows lisible par tout programme de la session** (DPAPI protège des autres comptes, pas d'un
   logiciel malveillant de l'utilisateur) ; variables `BROTRADING_*` en clair.
7. **Dérive du registre** (m-4) : positions réglées ou soldées hors du bot gardées dans `positions.json`.
8. **Horloge du PC** : un décalage fait refuser les signatures Kalshi et fausse `min_ts` de la recherche
   d'un ordre ambigu (statut inconnu, kill switch).
9. **Dépendance au RPC Solana public** pour l'état du compte et l'issue on-chain (m-12).
10. **Compte Kalshi sans verrou d'instance** (m-9).
11. **Vérification automatique incomplète** (M-2) tant que les renforts ne sont pas dans le harnais.

## Ce qui doit être fait avant les gestes de prod

1. B-2 : commiter D-039, relancer `test_d032_renfort.py` et `test_it20_kalshi_exec.py` (et finir la
   non-régression P7) sur le commit final.
2. B-1 : bundle régénéré au commit final, vérifié, sha256 et commit écrits dans GESTES_PROD ; GESTES sans
   « BROUILLON », R1 et R7 à jour ; m-14 corrigé dans le texte.
3. Avant le live Kalshi : M-1 corrigé avec son oracle. Avant le live Polymarket : M-3 (geste) et M-4.
4. Recommandés avant de laisser tourner une stratégie automatique : M-2, M-5 (épingler le programme au premier
   achat), M-6, m-1, m-4, m-6.

## Sondes de cet audit (`scratchpad/audit_p7/`, sortie `batch.out`)

Lancées par `run_serial.sh` sur le worktree `audit-0f74f2a` (`PYTHONPATH=<copie>/src`, coffre en mémoire,
dossier de données à part), course de 10:12:25Z à 10:13:00Z, rc=0 :
1. `mirror_price.py` : `_bro_reference_price` puis `_bro_price` d'une stratégie hors nœud, instrument NON
   Kalshi à 4 décimales, OUI coté seul. Résultat : 0,94 accepté ; 0.6699999999999999 et 0.43000000000000005
   refusés « hors de la grille » (M-1). Calcul hors code : 40 prix OUI sur 99 donnent un miroir refusé.
2. `pytest tests/acceptance/test_d032_renfort.py -k test_m1_signing_failure_is_rejected_at_once` : 1 failed
   (B-2).
3. `stop_delay.py` : `brotrading init` puis `run --duration 3` en papier FAKE, avec la seule addition
   `with_delay_post_stop_secs(30)` : `TimeoutError`, code 1, 33,2 s (M-4).

Non-régression P7 de l'agent principal, lue en passant (`preuves/p7/regress.txt`, 10:13Z) : d020, d022,
d024 lot 2 et lot 3 verts ; le reste en cours.
