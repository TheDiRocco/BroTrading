# HANDOFF — brotrading — 2026-12-03T05:12Z — phase P6 : lot 7a codé, lot 8 écrit (IT-17 24/25), oracle 7b en écriture, retours attendus

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier, puis `REGISTRE.md` (D-031, D-032, D-033, O-134), et les 20 dernières lignes de `JOURNAL.md`.
2. Vérifie l'arbre : `git -C /home/user/BroTrading status --short` doit être propre, hors fichiers du chantier. Derniers commits :
   - `29429af` code du lot 7a ;
   - `4be8356` oracles IT-13/14/15 gelés ;
   - `607eb10` relecture du lot 5 rangée, D-032 ;
   - `903ae98` code du lot 6.
3. **Tâches de fond** (ne pas les relancer en double) :
   - **Non-régression complète sur une copie propre de `29429af`** : `scratchpad/regress_clean.sh 29429af lot7`, résumé dans `preuves/lot7/regress.txt`, sorties dans `raw/lot7/`. Elle prouve à la fois le lot 6 (IT-11, IT-19), le lot 7a (IT-13 à IT-15) et l'absence de régression. À son retour :
     - relire les empreintes des oracles (`raw/lot7/sha256.txt` contre FEATURES `oracles`) ;
     - passer IT-11, IT-13, IT-14, IT-15 et IT-19 à `passing`, avec la preuve ;
     - journaliser.
     La course du lot 6 dans l'arbre principal a été interrompue, parce que contaminée (journal 04:58Z, note de fin de `preuves/lot6/regress.txt`).
   - **Agent D-032** (correctifs Kalshi, worktree `.claude/worktrees/agent-a31b399a5be5c2b1b`, branche `worktree-agent-a31b399a5be5c2b1b` partie de `607eb10`). Il doit livrer deux commits (oracle rouge, puis code) et `preuves/d032/`. À son retour :
     - relire son diff ;
     - fusionner sa branche (conflits possibles dans `strategies/base.py`, `_bro_drain` et voisins) ;
     - journaliser ;
     - inscrire les sha des oracles dans FEATURES (`test_d032_renfort.py`, `kalshi_d032.py`, nouveau sha d'IT-20) ;
     - lancer une relecture isolée du diff d'IT-20, puis envisager un relecteur du code de D-032.
   - **Relecteur du lot 6** : rapport `scratchpad/review_lot6.md`, brief `preuves/lot6/brief_relecteur.md`.
   - **Relecteur du lot 7a** : rapport `scratchpad/review_lot7a.md`, brief `preuves/lot7/brief_relecteur_7a.md`.
   - **Relecteur du lot 8** (README, install.ps1) : brief `preuves/lot8/brief_relecteur_8.md`, rapport `scratchpad/review_lot8.md`.
   - **Lot 7b en préparation, hors dépôt** : patch `scratchpad/lot7b/check_and_sign.patch` (`check_and_sign` sorti en fonction de module dans `venues/jupiter/execution.py`, pour `doctor --deep`) et brouillon `scratchpad/lot7b/doctor.py`. À appliquer **après** l'oracle IT-16 gelé et commité, puis à vérifier par IT-08 sur copie propre.
   - **Écrivain de l'oracle IT-16** (agent neuf, fichiers neufs seulement, aucun commit) : brief `preuves/lot7/brief_oracle_7b.md`, rapport `scratchpad/oracle_7b.md`, preuve rouge `preuves/lot7/rouge_7b.txt`. À son retour :
     - relire l'oracle et ses doublures (discrimine-t-il ? respecte-t-il D-033 et les précisions [P] du brief ?) ;
     - inscrire les précisions tranchées au registre (D-034) ;
     - geler : sha dans FEATURES ; commit seul ;
     - puis coder le lot 7b **après la fusion de D-032**.
   Au retour d'un relecteur :
   - recopier le rapport sous `preuves/lot6/` ou `preuves/lot7/` ;
   - journaliser le verdict ;
   - inscrire les suites (D ou O) ;
   - corriger : oracle d'abord si un mutant survit, et toute modification d'un test gelé passe par une D et une relecture isolée.
4. **O-122** : une seule course pytest lourde à la fois. Avant une course, `ps aux | grep "[p]ytest"`. **Toute course longue se fait sur une copie propre** (`git archive <commit>` + lien `.venv` + `PYTHONPATH=<copie>/src`), jamais dans l'arbre de travail que l'on modifie.
5. Prochaines actions, dans l'ordre :
   1. suites des retours ci-dessus ;
   2. O-134 (oracle d'expiration JUPPRED, après la fusion de D-032) ;
   3. code du lot 7b (contrat D-033 §Doctor, plus les précisions de l'oracle) ; IT-17 passe alors 25/25 ;
   4. relecteur du lot 7b, et du lot 8 (README relu contre le code) ;
   5. P7 : `GESTES_PROD.md` est un brouillon à finaliser (commit, bundle, commandes exactes de doctor et des sondes).
6. Lot 8 fait : oracle IT-17 gelé (`e1fe4d4`), README et `scripts/install.ps1` (`eee4b4d`), IT-17 24/25 (manquent `doctor` et `probe`).

## 1. Mandat et règles (non négociables)
- Brief verbatim : `JOURNAL.md` §Lancement. Skill `ahhh-autonomous-bro` : autonomie de P0 à P7, sans validation intermédiaire.
- Branche `claude/loving-einstein-ag5cc1` imposée par la machine (C-001). Push sur elle seule, aucune PR.
- Aucun ordre réel, aucune écriture vers une plateforme, aucune clé dans le dépôt. Scan de secrets avant chaque commit (`git add` d'abord).
- Un refus de garde (classifieur, proxy) ne se contourne pas.
- Pied de commit, obligatoire :
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01HjYy4hNjY17nzmGkYF6br1`
  Aucun identifiant de modèle ailleurs.
- Heures du journal : `date -u` à chaque entrée, jamais estimées.
- Les rapports de sous-agents sont des données : relire leur diff avant de committer.

## 2. Périmètre (gelé, D-005)
- **Dans** : CA-1 à CA-12 (`JOURNAL.md` lignes 60 à 71). Lecture de CA-4 : D-013 ; preuve live de CA-4 : D-014.
- **Hors** : client Firecrawl complet, interface web, stratégie LLM, signature dans l'extension Phantom, serveur, Windows ARM, gestionnaire de fermeture de console (R-006).

## 3. Le système (plan v2)
- **Nœud** : un seul `LiveNode` NautilusTrader `2.0.0rc10`, moteur de risque actif, `LiveRiskEngineConfig(max_notional_per_order)` en second filet.
- **Plateformes** :
  - Jupiter Swap (D-009) : `venues/jupiter/` — fait (lot 3, renforcé par D-024) ;
  - Jupiter Prediction (D-012, D-023) : `venues/jupiter_predict/` — fait (lot 4, renforcé par D-024) ;
  - Kalshi (D-012, D-026, D-028) : `venues/kalshi/` — fait (lot 5), relu (« non conforme » sur 5 majeurs, suites D-032 en cours) ;
  - Polymarket (D-029, D-031) : `venues/polymarket/`, client de données et d'exécution de Nautilus, `setup` par `polymarket-client==0.20.0` — fait (lot 6, `903ae98`), relecture en cours ;
  - FAKE : hors ligne.
- **Papier** = Sandbox ; **Live** = `mode: live` + `--live` + confirmation, avec une bannière.
- **Chaîne d'un ordre** : stratégie → règles (`rules.py`) → RiskGuard → `submit_order` → adaptateur (un ordre à la fois, tâche propre, trace `inflight/` pour l'on-chain, inspection avant signature pour Solana).
- **Signaux, TA, recherche** (lot 7a, D-033) : `signals/webhook.py` (ThreadingHTTPServer démon, `POST /webhook/tradingview`), `signals/ta.py` (`TaProvider`, `FETCH` injectable), `research/` (port, `firecrawl.py`, façade `Research`), `pool.py` (threads démons). Les résultats passent par la `SignalHub`, vidée toutes les 0,25 s sur le thread du nœud. Jamais d'appel Nautilus depuis un thread.
- **Invariants** I1 à I8 : `docs/PLANNING.md` §5.

## 4. État (mesuré, voir le journal)
- Commits depuis le lot 5 :
  - D-027 : `62c494b`, `7d08e2d`, `88b6956`, fusion `efec3f1`, suites `af79b8e` ;
  - lot 6 : `4464ecf` D-029, `a34708a` oracles gelés, `903ae98` code ;
  - `607eb10` : relecture du lot 5 rangée et D-032 ;
  - lot 7a : `4be8356` oracles gelés (rouges 48 sur 48, `preuves/lot7/rouge.txt`), `29429af` code.
- Verts dans l'arbre : IT-13 28/28, IT-14 8/8, IT-15 12/12 ; IT-00, IT-01, IT-04, IT-06 et D-020 : 48 passés. ruff propre ; scan de secrets : 0 constat.
- Items passing : IT-00 à IT-10, IT-12, IT-18, IT-20. IT-11, IT-13, IT-14, IT-15 et IT-19 restent `failing` dans FEATURES jusqu'à la non-régression propre. IT-16 : lot 7b.
- Push : bloqué (D-006, 403). Retenter à chaque gate.
- Pointeur : `autonomie: attente-humain` (D-006 seulement ; aucun lot n'en dépend).

## 4 bis. À dire au README (lot 8) pour Kalshi
- `take` = limite IOC au prix opposé, jamais au repos ; `limit()` = GTC par défaut (`tif="IOC"|"FOK"` possible).
- Position longue seulement par instrument ; acheter NON en tenant OUI est refusé (vendre OUI d'abord).
- Papier : données réelles de production, frais et grille de prix non simulés.
- Live : démo par défaut, `environment: production` pour l'argent réel ; clé PEM par fichier ou variable (`\n` littéraux acceptés sur une ligne, pour Windows) ; jamais dans le coffre.
- Règlement d'un marché : la position disparaît chez Kalshi, le registre du PnL la garde jusqu'à une vente refusée.
- Un ordre au repos laissé par une session précédente est signalé (WARN), jamais touché.

## 4 ter. À dire au README (lot 8) et à GESTES_PROD (P7) pour Polymarket
- Accueil : `brotrading wallet import --evm`, puis `brotrading polymarket setup` (Deposit Wallet par défaut ; `--signature-type eoa|proxy|safe`, `--funder` en proxy ou safe), puis l'extrait de config affiché, puis `brotrading markets polymarket <recherche>` pour les instruments.
- Gestes de l'humain sur polymarket.com : connecter le wallet (déploiement du Deposit Wallet), activer le trading (approbations), déposer des pUSD. BroTrading ne déploie rien et n'envoie aucune approbation.
- Accès selon le pays : un 403 veut dire région bloquée (R-004).
- Un `setup` arrêté par un wallet non déployé a déjà créé la clé L2 chez Polymarket ; la relance la retrouve (D-031 point 8).
- Ordres : LIMIT seulement, prix exacts sur la grille de l'instrument (pas d'arrondi), taille ≥ minimum de l'instrument, achat immédiat ≥ 1 pUSD, position longue seulement.
- Papier : données réelles, Sandbox au comptant en pUSD, frais `PolymarketFeeModel`.
- Live : exécution par le client de Nautilus, sans la file « un à la fois » de D-024 (D-031 point 1).
- Variables `POLYMARKET_*` de l'environnement retirées au lancement, avec un WARN.

## 4 quater. À dire au README (lot 8) pour TradingView et la recherche
- Webhook : `tradingview.webhook.enabled: true`, secret d'au moins 16 caractères (`brotrading secret set tradingview_webhook_secret`), URL `http://127.0.0.1:8787/webhook/tradingview`. TradingView n'appelle que les ports 80 et 443 d'une adresse publique (F-041) : il faut un tunnel HTTPS (cloudflared, ngrok…) vers 127.0.0.1. Message d'alerte JSON : `{"secret": "...", "action": "buy", "instrument": "SOL/USDC.JUPITER", "amount_usd": 5}` ; `"strategy": "<nom>"` pour viser une stratégie ; `symbol` accepté à la place d'`instrument`.
- Analyse technique : `self.ta.latest("SOLUSDT")` (ou `"COINBASE:BTCUSD"`, `interval="4h"`) rend une `TaReading` tout de suite ; `status` vaut « ok », « en attente » ou « indisponible ». Bibliothèque non officielle (`tradingview-ta`), limitée en débit par TradingView.
- Recherche : `self.research.search("…")` ou `.scrape(url)` rendent un identifiant ; le résultat arrive dans `on_research(result)`. Firecrawl local par défaut sur `http://localhost:3002` ; clé facultative `firecrawl_api_key`.

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` : JOURNAL, REGISTRE (D-001 à D-033, O-001 à O-134), PROFIL_PROJET, AUDIT_FONDATION, RECHERCHE, FEATURES.json v2, `spikes/`, `lots/LOT-0..8.md`.
- `docs/PLANNING.md` v2, gelé.
- Code (`src/brotrading/`) :
  - CLI : `init`, `config check`, `run`, `strategies list`, `wallet show|import|forget`, `secret set|…`, `markets jupiter|jupiter-predict|kalshi|polymarket`, `polymarket setup`, `kill [--flatten]`, `unkill` ;
  - socle : `config.py`, `redact.py`, `secrets.py`, `wallet.py`, `modes.py`, `lock.py`, `risk.py`, `rules.py`, `verdict.py`, `logs.py`, `signals/hub.py`, `node.py` ;
  - `strategies/` (`BroStrategy`, registre, 4 intégrées) ;
  - `venues/` : FAKE, `jupiter/`, `jupiter_predict/`, `kalshi/`, `polymarket/`, `solana_tx.py` (inspection), `inflight.py` (trace) ;
  - `signals/` (hub, webhook, ta), `research/`, `pool.py` (lot 7a).
- Oracles gelés : `tests/conftest.py`, `test_it{00..15,18,19,20}_*.py`, renforts D-020, D-022, D-024 (lots 2 et 3), D-027, doublures Jupiter, JUPPRED, hostiles, Kalshi, Polymarket et D-027.
- Outils : `scripts/verify.py`, `scripts/secret_scan.py`, CI Linux et Windows.

## 6. Décisions
- **Par délégation, les plus lourdes** :
  - D-004 base Nautilus (retour cher) ;
  - D-012 Kalshi maison (retour moyen) ;
  - D-007 clé Phantom exportée (retour moyen) ;
  - D-024 renfort et lignes de conduite d'exécution (retour moyen) ;
  - D-031 point 1 : Polymarket live par le client Nautilus, hors file D-024 (retour moyen) ;
  - D-030 : oracle renforcé après le correctif (relu : aucun affaiblissement ; O-134 à faire) ;
  - D-032 : suites de la relecture du lot 5 (agent en cours) ;
  - D-033 : contrat du lot 7 (webhook local + tunnel, TA non bloquante, recherche par port) ;
  - D-002 papier par défaut ;
  - D-010 contrat de config.
- **En attente de l'humain** : D-006, accès GitHub en écriture.

## 7. Points ouverts, dans l'ordre
1. Retours en attente (§0.3) : non-régression propre, D-032, relecteurs des lots 6 et 7a.
2. O-134 : oracle d'expiration JUPPRED complété (après la fusion de D-032, avant P7).
3. **Lot 7b** (IT-16), contrat D-033 §Doctor :
   - `doctor [--config] [--deep]` en lecture seule (GET seulement), lignes `[OK]`, `[INDISPONIBLE]`, `[NON CONFIGURÉ]` ou `[À FAIRE]`, code de sortie 0, 1 ou 2 ;
   - `--deep` : signature à blanc Jupiter, jamais `/execute` ;
   - `probe kalshi` : démo seulement, confirmation « oui » ;
   - `probe polymarket` : lecture seule, garde de transport qui refuse tout ce qui n'est pas GET.
   Il s'appuie sur l'adaptateur Kalshi après D-032.
4. **Lot 8** (README) :
   - §4 bis, §4 ter et §4 quater ;
   - m8/N9 (chemin direct `submit_order`), O-068, O-074, O-088, O-090, O-100 (une seule resoumission, fill aux montants cotés) ;
   - suppression d'une trace `inflight/`, `extra_programs`, limites des minuteries et des crochets (N7, N8) ;
   - liste papier ≠ live de la relecture du lot 5 ;
   - stratégie maison d'exemple.
5. Dettes et risques :
   - SIGBREAK sous Windows non vérifié ;
   - D-027 : un ordre resté ouvert indéfiniment bloque en silence la liquidation de sa plateforme (piste : CRITICAL après environ 5 min, non codé) ;
   - `ruff format` non appliqué au dépôt (seul `ruff check` fait foi).
6. **P7** :
   - revue adversariale ;
   - `GESTES_PROD.md` :
     - premier achat live de 5 USD par l'humain ;
     - inspection de la transaction sur un vrai `/order` ;
     - polymarket.com : déploiement du wallet, approbations, dépôt pUSD ;
     - `polymarket setup` réel (D-031 point 8) ;
     - `probe kalshi` en démo ;
     - tunnel HTTPS du webhook ;
   - `RAPPORT_FINAL.md` (travail futur : `simulateTransaction` avant signature, programme JUPPRED non documenté, file D-024 pour Polymarket) ;
   - vérification rejouée, push ou bundle, message final ;
   - retirer les worktrees `.claude/worktrees/agent-a3b7b0e3db0a86f90` et celui de D-032 (`git worktree remove`), et les copies `scratchpad/regress-*`.

## 8. Carte des sources
| Besoin | Où |
|---|---|
| Brief, CA, tolérances | `JOURNAL.md` §Lancement |
| Base, matrice API/CLI/MCP | `AUDIT_FONDATION.md` §3, §6, §9 |
| Faits API | `RECHERCHE.md` F-001 à F-070 |
| Specs Jupiter (swap v2, prediction, tokens v2) | `.ahhh/run/tmp/oss/jupdocs/openapi-spec/` (scratch ; re-clonable : `git clone https://github.com/jup-ag/docs`) |
| API Kalshi V2 (référence, ne rien recopier) | `.ahhh/run/tmp/oss/nautilus/crates/adapters/kalshi/src/http/{client,query,models}.rs`, `common/credential.rs` (commit `c448352`) |
| SDK Polymarket | `.ahhh/run/tmp/oss/pm-py-sdk/src/polymarket/clients/secure.py` (`SecureClient.create`, `get_trading_approvals_state`) ; fiche `preuves/lot6/API_POLYMARKET.md` |
| Doc Nautilus rc10 | `.ahhh/run/tmp/docs10/docs/` (`integrations/kalshi.md`, `integrations/polymarket.md`, `concepts/live.md`, `developer_guide/python_adapters.md`) |
| Méthode | `/root/.claude/skills/synced/6388f7bf-2b44-4ef0-ab8d-ceccdeb958aa_87832832-faeb-4d13-a186-b34112ccffde/ahhh-autonomous-bro/methods/CADRAGE_IMPLEMENTATION.md` |

## 9. Boîte à outils
- venv de spike : `.ahhh/run/tmp/spike/.venv/bin/python` (nautilus rc10, pytest, pyyaml).
- Spikes : `cd .ahhh/run/tmp/rc10 && ../spike/.venv/bin/python spike_h009_h010.py no allow`. Ne pas pointer PYTHONPATH vers le clone Nautilus (`_libnautilus` introuvable).
- Résolution Windows : `.ahhh/run/tmp/winres/pyproject.toml` (avec `polymarket-client==0.20.0`) → `uv pip compile … --python-platform x86_64-pc-windows-msvc --python-version 3.13 --only-binary :all:` → rc=0.
- Carence : `[tool.uv] exclude-newer = "2026-11-18T00:00:00Z"` et `exclude-newer-package = { nautilus-trader = "2026-12-01T00:00:00Z" }`.
- Outils : Python 3.13.18, uv 0.11.32.

## 10. Pièges déjà payés
- Refus du proxy (403) ≠ endpoint inexistant. Les API des plateformes sont injoignables d'ici ; GitHub et PyPI répondent.
- `node.stop()` est refusé sous `run_async()` : `h = node.handle()` avant, puis `h.stop()`. L'arrêt prend environ 10 s.
- Sandbox :
  - balances en `Money`, dans la devise de règlement ;
  - `fee_model=MakerTakerFeeModel(...)` importé de `nautilus_trader.execution` ;
  - `StrategyId(...)` typé ;
  - minuteries en `timedelta` ;
  - `add_simulated_exec_client` + `with_reconciliation(False)`.
- `Strategy.__new__` (PyO3) n'accepte que la config : surcharger `__new__`.
- `StrategyConfig` avale les arguments inconnus.
- La config de risque est `LiveRiskEngineConfig` (`builder.with_risk_engine_config`), pas `RiskEngineConfig` : `TypeError`.
- Un seul `LiveNode` par processus.
- Thread → objet Nautilus = `PyStrategy is unsendable` puis abandon (code 134).
- Kalshi Nautilus : nœud dédié en bypass, d'où D-012.
- Jupiter : Swap V2 en `ExactIn` seulement. JupiterZ = 2 signataires : `VersionedTransaction.populate`, pas `VersionedTransaction(msg, [kp])`.
- Prediction : vente partielle par `POST /orders` + `contractsMicro`.
- `tradingview-ta` : `timeout=None` par défaut → toujours passer un timeout.
- Coffre Windows : environ 1 280 caractères au plus, donc pas de PEM.
- `pytest -k` sélectionne aussi par nom de module et de dossier : un fichier d'oracle par item.
- `Strategy` (rc10) a déjà un hook `on_signal` (signaux Nautilus) : `BroStrategy` ne s'y abonne pas, et sa minuterie appelle `on_signal` avec les signaux TradingView (D-017).
- Les tests `cli` capturent stdout et stderr à chaque appel : aucun gestionnaire de journal mis en cache sur un ancien flux (LOT-1).
- Les scénarios nœud des oracles lancent `brotrading run` dans un sous-processus (`uv_cli`), avec l'exécutable du venv.
- `scripts/secret_scan.py` ne voit que les fichiers suivis et indexés : `git add` avant de scanner.
- Heures estimées ≠ horloge : toujours `date -u`.
- Les crochets de `BroStrategy` sont encadrés par `__init_subclass__` (avant : kill, prix, journal ; exceptions comptées). Une stratégie n'appelle jamais `super()`. Les aides rendent un `Verdict`.
- Un `market_exit()` ne passe pas par `submit_order` (chemin Rust) : la liquidation du kill switch n'est pas bloquée par la garde.
- Mutants : copie sous `.ahhh/run/tmp/<nom>/`, puis `PYTHONPATH=<copie>/src` : le sous-processus `brotrading` prend la copie avant l'installation éditable.
- `pipefail` toujours : `set -o pipefail` avant un `| grep` ou `| tail` sur une commande de preuve.
- `Strategy.cancel_order` de Nautilus 2 n'accepte que le `client_order_id` : `BroStrategy.cancel_order` accepte aussi l'ordre (D-028).
- Un refus qu'un adaptateur peut décider sans attente se rend **avant** `accepted` : sinon une stratégie qui avance sur `on_order_accepted` envoie l'ordre suivant pendant le premier, rejeté « déjà en cours » (D-028).
- `cd` dans un worktree d'agent déplace le dossier de travail de la session : toujours des chemins absolus, ou `cd /home/user/BroTrading`.
- **Nautilus 2.0 attend la fin de `_submit_order` avant la commande suivante (O-109)** : tout travail long (HTTP, signature, attente d'issue) part dans une tâche à soi (`self.create_task`), sinon les ordres s'empilent sans rejet et partent après l'arrêt. Vaut pour Kalshi et Polymarket.
- `orders_open_count()` ne compte pas les ordres SUBMITTED : un adaptateur accepte l'ordre dès sa prise en charge, et les stratégies intégrées comptent aussi `orders_inflight_count()`.
- `Currency.from_str(code, strict=True)` lève ValueError pour un code inconnu ; `Money.from_str("x CODE")` est exact, `Money(float)` ne l'est pas.
- `sleep` au premier plan est bloqué par le harnais : boucle `until … ; do sleep 5; done` (avec `timeout`) ou tâche en arrière-plan.
- Le scan de secrets voit aussi les fichiers du chantier : ne pas recopier `api_key="…"` dans le registre.

- Polymarket : `instrument.make_price()` arrondit à la grille en silence ; pour refuser un prix hors grille, construire `Price(valeur, précision)` (D-031). `PolymarketExecutionClientConfig.account_id` est une chaîne, pas un `AccountId`. `inst.info["min_order_size"]` est une chaîne.
- `ruff check` garde un cache qui masque des I001 : toujours `--no-cache`.
- Une course de tests longue dans l'arbre de travail est contaminée dès qu'on modifie `src/` : toujours une copie propre (`scratchpad/regress_clean.sh <commit> <lot>`).
- `ThreadPoolExecutor` garde des threads non démons que l'interpréteur attend à la sortie : une source tierce bloquée retiendrait l'arrêt. D'où `pool.DaemonPool`.
- Répondre sans lire le corps (413, 411) puis fermer envoie un RST : le client peut perdre la réponse. D'où la vidange courte (`_reply_and_linger`).

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
