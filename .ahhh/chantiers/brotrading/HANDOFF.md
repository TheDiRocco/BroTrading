# HANDOFF — brotrading — 2026-12-03T03:35Z — phase P6, lot 5 (Kalshi) codé et vert, relecture à faire

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier, puis `REGISTRE.md` : D-026 (contrat Kalshi), D-027 (suites de la relecture du lot 4), D-028 (précisions Kalshi), O-122 (débit sous charge), et les 15 dernières lignes de `JOURNAL.md`.
2. Vérifie : `git -C /home/user/BroTrading status --short` propre ; branche `claude/loving-einstein-ag5cc1` ; derniers commits `dc24f17` (code Kalshi), `2273dfb` (.gitignore des worktrees).
3. **Agent D-027 en cours** (lancé vers 02:50Z, worktree `.claude/worktrees/agent-a3b7b0e3db0a86f90`, branche `worktree-agent-a3b7b0e3db0a86f90`). Il écrit : `venues/jupiter/*`, `venues/jupiter_predict/*`, `solana_tx.py`, `inflight.py`, `logs.py`, `risk.py`, la liquidation et `_floor` de `strategies/base.py`, `tests/acceptance/test_d027_renfort.py`, `tests/acceptance/d027_rouge.txt`, doublures `*_d027.py`, et le retrait des cas IT-10 `[failed]`/`[400]` remplacés. À son retour :
   - fusionner sa branche (conflits possibles dans `strategies/base.py` : le lot 5 y a changé `limit`, `take`, `cancel_order`, `submit_order`, `_bro_holdings`, `_bro_quote`/`_bro_reference_price` et l'import `TimeInForce`, `ClientOrderId`) ;
   - journaliser, inscrire les empreintes dans FEATURES (nouvel oracle d027, nouvelle empreinte d'IT-10) ;
   - **relecture isolée du seul diff des tests d'IT-10** par un agent neuf (D-016) ;
   - `verify` des items touchés.
   Si l'agent ne répond plus : voir son fichier de sortie, sinon relancer le même brief (REGISTRE D-027).
4. Prochaine action : **relecteur indépendant du lot 5** (agent neuf, pas un fork) sur `85373e6..2273dfb` : contrat D-026 + D-028, oracles IT-12/IT-20, doublure, code `venues/kalshi/`, changements de `rules.py`, `strategies/base.py`, `markets.py`, `config.py`. Rapport : `scratchpad/review_lot5.md`. Pas de tests lourds en même temps qu'une vérification complète (O-122).
5. Ensuite : FEATURES IT-12/IT-20 → `passing` (preuve : `verify --item`), HANDOFF, puis lot 6 (Polymarket, IT-11 et IT-19).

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
  - Kalshi (D-012, D-026, D-028) : `venues/kalshi/` — fait (lot 5), relecture à faire ;
  - Polymarket : adaptateur Nautilus + `polymarket-client==0.20.0` (IT-19) — lot 6 ;
  - FAKE : hors ligne.
- **Papier** = Sandbox ; **Live** = `mode: live` + `--live` + confirmation, avec une bannière.
- **Chaîne d'un ordre** : stratégie → règles (`rules.py`) → RiskGuard → `submit_order` → adaptateur (un ordre à la fois, tâche propre, trace `inflight/` pour l'on-chain, inspection avant signature pour Solana).
- **Signaux, TA, recherche** : `queue.Queue` vidées par une minuterie du nœud. Jamais d'appel Nautilus depuis un thread.
- **Invariants** I1 à I8 : `docs/PLANNING.md` §5.

## 4. État au 2026-12-03T03:35Z (mesuré)
- Commits : `eeb9213` (oracles Kalshi gelés), `49ace89` (D-027), `dc24f17` (code Kalshi), `2273dfb`.
- IT-12 + IT-20 : 46 passés en 598 s (`scratchpad/lot5/vert1.txt`), empreintes des oracles relues inchangées. FEATURES encore `failing` (à passer `passing` avec `verify --item`).
- Non-régression : IT-00 à IT-06, IT-18, renforts D-020, D-022, D-024 lot 2 : 156 passés (`scratchpad/lot5/regress1.txt`). IT-07 à IT-10 et renfort D-024 lot 3 : course lancée vers 03:30Z (`scratchpad/lot5/regress2.txt`).
- Items passing : IT-00 à IT-10, IT-18 ; IT-12 et IT-20 verts, à inscrire.
- Push : bloqué (D-006, 403). Retenté à 03:25Z, refusé.
- Pointeur : `autonomie: attente-humain` (D-006 seulement ; aucun lot n'en dépend).

## 4 bis. À dire au README (lot 8) pour Kalshi
- `take` = limite IOC au prix opposé, jamais au repos ; `limit()` = GTC par défaut (`tif="IOC"|"FOK"` possible).
- Position longue seulement par instrument ; acheter NON en tenant OUI est refusé (vendre OUI d'abord).
- Papier : données réelles de production, frais et grille de prix non simulés.
- Live : démo par défaut, `environment: production` pour l'argent réel ; clé PEM par fichier ou variable (`\n` littéraux acceptés sur une ligne, pour Windows) ; jamais dans le coffre.
- Règlement d'un marché : la position disparaît chez Kalshi, le registre du PnL la garde jusqu'à une vente refusée.
- Un ordre au repos laissé par une session précédente est signalé (WARN), jamais touché.

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` : JOURNAL, REGISTRE (D-001 à D-028, O-001 à O-122), PROFIL_PROJET, AUDIT_FONDATION, RECHERCHE, FEATURES.json v2, `spikes/`, `lots/LOT-0..8.md`.
- `docs/PLANNING.md` v2, gelé.
- Code (`src/brotrading/`) :
  - CLI : `init`, `config check`, `run`, `strategies list`, `wallet show|import|forget`, `secret set|…`, `markets jupiter|jupiter-predict|kalshi`, `kill [--flatten]`, `unkill` ;
  - socle : `config.py`, `redact.py`, `secrets.py`, `wallet.py`, `modes.py`, `lock.py`, `risk.py`, `rules.py`, `verdict.py`, `logs.py`, `signals/hub.py`, `node.py` ;
  - `strategies/` (`BroStrategy`, registre, 4 intégrées) ;
  - `venues/` : FAKE, `jupiter/`, `jupiter_predict/`, `kalshi/`, `solana_tx.py` (inspection), `inflight.py` (trace).
- Oracles gelés : `tests/conftest.py`, `test_it{00..10,12,18,20}_*.py`, renforts D-020, D-022, D-024 (lots 2 et 3), doublures Jupiter, JUPPRED, hostiles et Kalshi.
- Outils : `scripts/verify.py`, `scripts/secret_scan.py`, CI Linux et Windows.

## 6. Décisions
- **Par délégation, les plus lourdes** : D-004 base Nautilus (retour cher) ; D-012 Kalshi maison (retour moyen) ; D-007 clé Phantom exportée (retour moyen) ; D-024 renfort et lignes de conduite d'exécution (retour moyen) ; D-002 papier par défaut ; D-010 contrat de config.
- **En attente de l'humain** : D-006, accès GitHub en écriture.

## 7. Points ouverts, dans l'ordre
1. Retour de l'agent D-027 (fusion, relecture isolée d'IT-10), relecteur du lot 5.
2. **P6** : lots 6 (Polymarket), 7 (webhook TradingView, Firecrawl, doctor, sondes dont `probe kalshi` en démo), 8 (documentation).
   - Pré-mortem des lots 5 et 6 : vente à découvert binaire (1 − p), N12 (ordre limite jamais reprix), liquidation, O-109.
   - README du lot 8 : m8/N9 (chemin direct `submit_order`), O-068, O-074, O-088, O-090, O-100 (une seule resoumission, fill aux montants cotés), suppression d'une trace `inflight/`, `extra_programs`, limites des minuteries et des crochets (N7, N8).
3. Dettes : format du signal `tv_signal` à figer (lot 7) ; `init` n'écrit pas de stratégie maison d'exemple (lot 8) ; SIGBREAK sous Windows non vérifié.
4. **P7** : revue adversariale ; `GESTES_PROD.md` (premier achat live de 5 USD par l'humain, inspection de la transaction sur un vrai `/order`) ; `RAPPORT_FINAL.md` (travail futur : `simulateTransaction` avant signature, programme JUPPRED non documenté) ; vérification rejouée ; push ou bundle ; message final.

## 8. Carte des sources
| Besoin | Où |
|---|---|
| Brief, CA, tolérances | `JOURNAL.md` §Lancement |
| Base, matrice API/CLI/MCP | `AUDIT_FONDATION.md` §3, §6, §9 |
| Faits API | `RECHERCHE.md` F-001 à F-070 |
| Specs Jupiter (swap v2, prediction, tokens v2) | `.ahhh/run/tmp/oss/jupdocs/openapi-spec/` (scratch ; re-clonable : `git clone https://github.com/jup-ag/docs`) |
| API Kalshi V2 (référence, ne rien recopier) | `.ahhh/run/tmp/oss/nautilus/crates/adapters/kalshi/src/http/{client,query,models}.rs`, `common/credential.rs` (commit `c448352`) |
| SDK Polymarket | `.ahhh/run/tmp/oss/pm-py-sdk/src/polymarket/clients/secure.py` (`SecureClient.create`, `get_trading_approvals_state`) |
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

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
