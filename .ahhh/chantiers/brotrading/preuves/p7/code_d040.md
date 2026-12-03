# D-040 — suites de l'audit final (P7) : oracle de renfort, puis le code

- Worktree : `/home/user/BroTrading/.claude/worktrees/agent-a57c18b47fd577702`, branche
  `worktree-agent-a57c18b47fd577702`, avancée en avance rapide de `909eec5` sur `e35fcb3` avant tout travail.
- Commits (rien de poussé) :
  1. `9d557f0` — oracle seul : `tests/acceptance/test_d040_renfort.py` (29 tests), doublures neuves
     `tests/fixtures/kalshi/kalshi_d040.py` et `tests/fixtures/fake/fake_d040.py`, preuve
     `.ahhh/chantiers/brotrading/preuves/p7/rouge_d040.txt` ;
  2. `788201c` — le code (8 fichiers de `src/`) ;
  3. `5d16019` — `.ahhh/chantiers/brotrading/preuves/p7/vert_d040.txt`.
- Aucun test ni aucune doublure existants modifiés ; ni README, ni GESTES_PROD, ni `scripts/verify.py`, ni CI.
  `ruff check --no-cache src tests scripts` propre ; `scripts/secret_scan.py --staged` : 0 constat aux deux
  commits.

## Point par point

### 1. M-1 — prix NON miroir (Kalshi)
- Code (`strategies/base.py`) :
  - `_bro_mirror_quote` (nouveau) : NON = 1 − OUI calculé en `Decimal` sur la cotation OUI, ramené à la
    précision de l'instrument NON (prix acheteur vers le bas, prix vendeur vers le haut ; sur une grille au
    centime, c'est exact). `_bro_reference_price` l'utilise quand l'instrument n'a pas de cotation propre.
  - `_decimals()` (nouveau) : `_bro_price` juge le nombre de décimales sur `round(price, 12)`. 0,1 + 0,2
    (0,30000000000000004) passe et part à 0,3000 ; 0,30004 sur une précision 4 reste refusé (D-036 D intact).
- Tests :
  - `test_1_flatten_of_an_unwatched_no_position_completes` (nœud live Kalshi, doublure D-040, carnet OUI
    0,41 / 0,42) : position NON de 5 au registre et chez Kalshi, NON jamais suivi, `kill --flatten` ⇒ un POST
    `bid 0.4200 × 5.00`, position Kalshi 0, « liquidation terminée », aucun « à solder à la main ».
  - `test_1_take_no_without_watching_no_is_sent_on_the_grid` : `take(NO, BUY, 3)` sans `watch(NO)` ⇒ POST
    `ask 0.4100 × 3.00`, rempli à 0,59.
  - `test_1_computed_price_with_float_noise_is_sent_but_a_finer_price_is_refused` : 0,1 + 0,2 et 0,47 − 0,2
    partent à 0,3000 et 0,2700 ; 0,30004 refusé « hors de la grille », jamais envoyé.
  - `test_1_every_cent_mirror_price_and_computed_price_reaches_the_order_on_the_grid` (stratégie hors nœud,
    instruments Kalshi réels) : les 98 cotations au centime, achat et vente NON tirés du OUI, `1 − p` et
    `p − 0,01` calculés par la stratégie : prix envoyé au centime exact ; `p + 0,00004` refusé.
  - Ce qu'une mise en œuvre fautive ferait échouer : miroir corrigé seul (prix calculés par la stratégie
    refusés) ; `_bro_price` qui arrondit à la précision (0,30004 accepté) ; correction du seul `take`.

### 2. M-4 — délai d'attente de l'arrêt
- Code (`node.py`) : `STOP_TIMEOUT_SECS = 2 × TIMEOUT_SECS de Polymarket (30) + STOP_MARGIN_SECS (30)` =
  90 s, calculé depuis le réglage que Polymarket pose sur le constructeur (délai d'après-arrêt et délai de
  déconnexion). Un dépassement lève `StopTimeout` (exception dédiée : un `TimeoutError` venu du nœud
  lui-même n'est plus pris pour un arrêt trop long), avec un ERROR clair et le code 1 comme avant.
- Test : `test_2_duration_stop_with_polymarket_stop_delays_ends_cleanly` (papier FAKE, doublure
  `install_stop_delays(30, 30, 28)` : délais de Polymarket en live, client de données qui met 28 s à se
  déconnecter) ⇒ « arrêt propre », code 0, aucune `TimeoutError`, ~61 s. Une marge trop courte (30, 45 ou
  60 s) échoue.
- Observé : à `e35fcb3`, `wait_for` annule la tâche à 30 s ; Nautilus finit alors son arrêt gracieux, puis
  l'exception remonte (« arrêt après erreur », code 1, `dispose()` sauté).

### 3. m-1 — clé YAML en double
- Code (`config.py`) : `_UniqueKeyLoader` (dérivé de `yaml.SafeLoader`) refuse une clé en double dans un
  même bloc, à tout niveau, y compris en style `{a: 1, a: 2}` ; les clés reçues par fusion (`<<: *ancre`)
  restent redéfinissables. Message : « configuration invalide : clé « risk » en double (ligne 8 ; déjà
  ligne 3). Gardez-la une seule fois dans ce bloc : la seconde écraserait la première. » Une clé qui
  ressemble à un secret est masquée (`<valeur masquée>`), une clé longue est tronquée.
- Tests : `test_3_config_duplicate_key_is_refused_with_key_and_line[racine|imbriquee|profonde|en_ligne|
  strategie]` (clé et ligne de la seconde occurrence nommées), `test_3_run_refuses_…` (rien ne démarre,
  aucun journal), gardes `test_3_duplicate_key_that_looks_like_a_secret_is_not_shown` et
  `test_3_config_without_duplicate_still_loads`. Les blocs YAML du README et la config d'exemple passent
  le nouveau chargeur (vérifié).
- Non fait (hors contrat D-040) : afficher `max_order_usd` / `max_daily_loss_usd` dans `config check`.

### 4. m-2 — Ctrl+C ou fin d'entrée aux invites
- Code (`cli.py`) : `InputCancelled` levée par `_confirm_live` (invite `LIVE`) et `_read_key` (`wallet import`,
  `secret set`) sur `KeyboardInterrupt` ou `EOFError`. `run --live` : « confirmation du live annulée : rien
  n'est lancé. », code 1, rien d'autre (ni verrou, ni journal, ni nœud). `wallet import` : « import annulé :
  rien n'a été envoyé ni rangé. », code 1 ; même chose pour `secret set` (« enregistrement annulé … »).
- Tests (pseudo-terminal réel, POSIX ; Windows sauté) : `test_4_ctrl_c_or_eof_at_the_live_prompt_…[ctrl_c|
  ctrl_d]` et `test_4_ctrl_c_or_eof_at_wallet_import_…[solana|evm × ctrl_c|ctrl_d]` : invite vue, touche
  tapée, aucune trace, code > 0 (sortie propre, pas un signal), « annul » dans le message, coffre vide,
  aucun journal du bot.
- Choix : code 1 (comme `polymarket setup` et `probe kalshi` quand on abandonne), et pas de repli sur le
  papier : un Ctrl+C à l'invite arrête tout.

### 5. m-3 — messages du kill switch
- Code : `kill` dit « Le bot refuse tout achat et annule ses ordres ouverts [; il liquide aussi ses
  positions]. » puis « Les ventes qui réduisent une position restent permises. » ; `unkill` : « Kill switch
  retiré : les achats sont de nouveau permis. » ; aide de `kill` : « plus aucun achat (les ventes qui
  réduisent une position restent permises) ». Journal (`strategies/base.py`) : CRITICAL au démarrage et à la
  pose « achats refusés … ; les ventes qui réduisent une position restent permises », WARN au retrait « les
  achats sont de nouveau permis » ; CRITICAL de suspension : « stratégie suspendue jusqu'au redémarrage
  (plus aucun ordre de sa part) … la liquidation (`kill --flatten`) reste possible ».
- Tests : `test_5_kill_and_unkill_commands_…` (CLI et aide), `test_5_kill_switch_log_messages_…` (nœud
  papier : CRITICAL au départ et en cours de route, WARN au retrait, et le comportement qui va avec : achat
  KILL_SWITCH, vente réductrice acceptée), garde `test_5_readme_still_says_…`.

### 6. m-5 — une seule liste des monnaies comptées comme dollars
- Choix (le plus sûr) : la liste la plus courte, `brotrading.risk.USD_LIKE = {USD, USDC, USDT, PUSD}`,
  seule source ; `venues/jupiter` et `doctor` l'importent. PYUSD et USDS ne comptent plus comme un dollar
  nulle part : `doctor --deep` dit « pas cotée en USDC ou USDT » sans demander d'ordre à blanc, le papier
  Jupiter ne crédite rien dans ces monnaies ; le RiskGuard les refusait déjà (NO_USD_PRICE). L'autre choix
  (élargir le RiskGuard à PYUSD/USDS) aurait permis de nouveaux ordres valorisés à 1 USD sans contrôle de
  parité : écarté.
- Tests : `test_6_one_usd_like_list_without_pyusd_or_usds`, `test_6_paper_jupiter_credits_no_dollar_
  balance_in_pyusd` et `test_6_doctor_deep_does_not_sign_on_a_pair_quoted_in_pyusd` (ces deux derniers en
  sous-processus : le registre des devises de Nautilus est global au processus, un PYUSD enregistré
  ferait refuser la config d'un autre test).

### 7. m-6 — stratégie suspendue
- Code (`BroStrategy.submit_order`) : une stratégie suspendue reçoit `SUSPENDED` (WARN espacé) pour tout
  ordre, achat comme vente, par les aides comme par `submit_order`, quel que soit l'appelant (minuterie
  `self.clock.set_timer`, après `unkill`, fichier `KILL` impossible à écrire). Seul l'ordre de la
  liquidation du kill switch (`_bro_flatten_current`) passe.
- Tests : `test_7_suspended_strategy_sends_nothing_from_an_unwrapped_timer[kill_illisible|unkill]` (8 chemins
  essayés depuis une minuterie non encadrée, sans kill switch : tous refusés, rien de simulé après la
  panne, position intacte) ; garde `test_7_flatten_still_liquidates_a_suspended_strategy` (une mise en
  œuvre qui refuserait tout casserait la liquidation : ce test l'attrape).
- Choix : « aucun ordre » (contrat) plutôt que « aucun ordre non réducteur » (audit) : une stratégie qui a
  levé `max_strategy_errors` exceptions ne vend plus non plus ; seule la liquidation demandée par
  l'humain le fait.

### 8. m-7 — ordres en vol à l'arrêt
- Code (`_bro_cancel_own_at_stop`) : `cache.orders_open()` + `cache.orders_inflight()` de la stratégie,
  dédoublonnés ; INFO « arrêt : annulation de N ordre(s) ouvert(s) ou en vol » (le motif gelé de D-036 B
  reste reconnu).
- Test : `test_8_order_in_flight_at_stop_is_canceled_too` (doublure `install_slow_ack` : exécution FAKE qui
  n'accuse réception qu'après 60 s, délai d'après-arrêt de 2 s comme en live) : la plateforme reçoit
  l'annulation, ne garde rien à la déconnexion, « arrêt propre », code 0.
- Observé à `e35fcb3` : l'ordre reste « working » chez la plateforme et Nautilus 2.0 finit en erreur
  (« Submission recovery incomplete at shutdown: unresolved client order IDs », code 1).

### 9. m-16 — code mort
- `PendingVenueSpec` et `_secret_hint` retirés de `venues/__init__.py` (et la phrase du docstring, et les
  imports `SOLANA_KEY` / `EVM_KEY` devenus inutiles). Aucun test gelé ni script ne les importait (grep sur
  `tests/`, `scripts/`, `src/`, docs). Les branches `store is None` citées aussi par l'audit restent (hors
  du contrat D-040).

## Rouge, vert, non-régression
- Rouge sur `e35fcb3` (copie `git archive e35fcb3 src`, oracle du commit 1) : **25 failed, 4 passed**, chaque
  échec sur le défaut visé (« prix 0.5800000000000001 hors de la grille » puis « à solder à la main » ;
  `TimeoutError` ; « configuration valide » malgré le doublon ; trace `KeyboardInterrupt`/`EOFError` ;
  « refuse tout nouvel ordre » ; PYUSD crédité et signé à blanc ; « buy : accepté d'une stratégie
  suspendue » ; ordre en vol jamais annulé). Les 4 verts sont des gardes voulues (pas de faux positif, clé
  secrète masquée, phrase du README, liquidation d'une stratégie suspendue). Détail : `rouge_d040.txt`.
- Vert : 29 passed, trois courses de suite (175,9 s, 175,8 s, 175,9 s).
- Non-régression (une course chacun) : it20 22, it12 22, it05 28, it03 11, it02 8, it01 10, it06 3, it11 22,
  d037 79 (+1 sauté), it17 25, d022 31 : verts. d032 : 44 passed, 1 failed = `test_m1_signing_failure_is_
  rejected_at_once` (attendu, corrigé par D-039). d036 : 1 failed (B, ordres « Residual … PENDING_CANCEL »)
  sur la course demandée — **course aléatoire déjà présente à e35fcb3** (ce test seul, 6 fois sur e35fcb3 :
  2 rouges ; 6 fois sur D-040 : 6 verts ; le fichier entier relancé : 24 passed). En plus : d024 lot 2 (27),
  it16 doctor (55), d020 lot 1 (22), it04 (7) : verts. Détail : `vert_d040.txt`.

## Ce qui reste fragile
- **D-036 B est aléatoire en papier, avant comme après D-040** : le nœud papier n'a aucun délai d'après-arrêt
  (`with_delay_post_stop_secs(0)`, `node.py`), et une annulation émise à l'arrêt n'est parfois pas traitée
  par le Sandbox avant la vérification du cache (« Residual … PENDING_CANCEL »). Sans effet sur l'argent (le
  papier est simulé ; en live le délai vaut 10 s par défaut, 30 s pour Polymarket), mais le geste B4 de
  GESTES_PROD (« tout passe ») peut tomber dessus. Piste, non faite ici (hors contrat, à oracler) : un délai
  d'après-arrêt d'1 à 2 s en papier. Même course vue avec un client d'exécution Python en papier (m-7) :
  « Error canceling order » si le délai est nul ; d'où le délai de 2 s de la doublure `install_slow_ack`,
  comme en live.
- m-7 n'est prouvé que sur une doublure (client Python FAKE à accusé tardif), pas sur le client Polymarket
  de Nautilus (Rust). Nautilus 2.0 a sa propre « submission recovery » à l'arrêt : sur la doublure, un ordre
  en vol non annulé fait finir le nœud en erreur ; le comportement exact avec Polymarket live reste à voir
  (geste E5 suggéré par M-3 de l'audit).
- M-4 : `STOP_TIMEOUT_SECS` vaut 90 s, tiré de `TIMEOUT_SECS` de Polymarket ; une future plateforme aux
  délais plus longs devra le relever (pas lu sur le constructeur, qui ne rend pas ces valeurs). Un `run
  --live --duration N` avec Polymarket met donc jusqu'à ~60 s à s'arrêter, c'est normal.
- M-1 : seul le miroir Kalshi est quantifié en `Decimal` ; les prix des aides restent des flottants, jugés
  sur 12 décimales. Une plateforme à plus de 12 décimales de prix verrait un prix plus fin accepté puis
  arrondi par `Price` ; aucune n'en a (Kalshi et Polymarket 4, FAKE 2, Jupiter ≤ 16 mais au marché).
- m-2 est testé sur un pseudo-terminal POSIX ; la console Windows (Ctrl+C, Ctrl+Z puis Entrée) n'est pas
  testée ici (le code attrape les mêmes exceptions).
- m-6 change un comportement : une stratégie suspendue ne peut plus vendre elle-même pour réduire une
  position (seule `kill --flatten` le fait). Voulu (contrat : « ne peut plus envoyer d'ordre »).
- m-5 change un comportement : une paire Jupiter cotée en PYUSD ou USDS n'a plus de solde papier et
  `doctor --deep` la refuse (les ordres réels y étaient déjà refusés, NO_USD_PRICE).

## Messages à reporter au README (non modifié ici)
- l.118-121 (« Modifier la config ») : « en double, la dernière l'emporte, sans message, et la première est
  perdue » devient faux : `config check` et `run` refusent le fichier en nommant la clé et la ligne.
- l.611 : « `kill` : plus aucun nouvel ordre » → « plus aucun achat (les ventes qui réduisent une position
  restent permises) », comme la sortie de `kill` et son aide ; `unkill` dit maintenant « les achats sont de
  nouveau permis ».
- l.235-238 (suspension) : ajouter qu'une stratégie suspendue n'envoie plus aucun ordre, même depuis une
  minuterie `self.clock.set_timer` ou après `unkill`, et que seule la liquidation (`kill --flatten`) vend
  encore ; l.633 (« erreurs de stratégie ») peut le rappeler.
- D-036 B (annulation à l'arrêt, l.597 « ordres au repos annulés ») : « et les ordres en vol ».
- Facultatif : `run --live` et `wallet import` / `secret set` : Ctrl+C ou fin d'entrée à l'invite annule
  sans rien lancer ni ranger (code 1).
- l.127 et l.291 (USD, USDC, USDT, pUSD ; paires en USDC ou USDT) sont déjà conformes au choix de m-5.
