# HANDOFF — brotrading — 2026-12-03T02:12Z — phase P6, fin du lot 4 et de D-024

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier.
2. Lis, dans l'ordre :
   - le contrat du lot suivant, `lots/LOT-5.md` (Kalshi) ;
   - `REGISTRE.md` : D-016 (gel des oracles), D-021 à D-025, O-091 à O-109 (tableau sous D-024, et « Exécution de D-024 ») ;
   - les oracles gelés (`tests/acceptance/test_*.py`, `tests/fixtures/*`, sha256 dans `FEATURES.json` → `oracles`) : **ne jamais les modifier** sans décision D- et relecture isolée du diff ;
   - `docs/PLANNING.md` v2 §5 à §7 et §13 bis ;
   - les 10 dernières lignes de `JOURNAL.md`.
3. Vérifie :
   - `git -C /home/user/BroTrading status --short` : propre attendu (dernier commit `089ed04`, puis le commit du handoff) ;
   - branche `claude/loving-einstein-ag5cc1` ;
   - `uv run python scripts/verify.py --full` → VERT attendu. Une course a été lancée vers 02:11Z sur `089ed04` ; son résultat est dans `scratchpad/d024_lot3/verify_full.txt` et `.ahhh/run/verify/` (dernier `*-full.log`). Si elle n'est pas au journal, relance-la (≈ 40 min).
4. Un relecteur indépendant a été lancé vers 02:12Z sur `30871c8..089ed04` (lot 4 et D-024, plus le diff isolé de D-025). Rapport attendu : `scratchpad/review_lot4.md`. S'il n'est pas au journal, relance un relecteur neuf avec le même brief (contrat LOT-4, D-023 à D-025, diff, limite de charge : tests ciblés seulement).
   - Ses constats vont au registre à partir de O-110 ; les correctifs se font avant le lot 5 s'ils touchent l'argent réel (même schéma que D-024 : oracles d'abord, rouges, gelés).
5. Prochaine action : **lot 5 (Kalshi)**, contrat `lots/LOT-5.md`.
   1. Pré-mortem (PLANNING §13 bis) en tenant compte de D-024 et O-109 : un ordre à la fois visible, jamais de rejet net après l'envoi, tâche propre par ordre, trace `inflight/kalshi.json`, ordres LIMIT jamais reprix (N12).
   2. Écrire `tests/acceptance/test_it12_kalshi_data.py` et `test_it20_kalshi_exec.py` avec une doublure `tests/fixtures/kalshi/` tirée des modèles Rust Nautilus (lus, jamais recopiés). Les vérifier rouges, puis les geler.
   3. Coder `src/brotrading/venues/kalshi/`, vérifier, committer, faire relire.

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
  - Kalshi (D-012) : `venues/kalshi/` — lot 5 ;
  - Polymarket : adaptateur Nautilus + `polymarket-client==0.20.0` (IT-19) — lot 6 ;
  - FAKE : hors ligne.
- **Papier** = Sandbox ; **Live** = `mode: live` + `--live` + confirmation, avec une bannière.
- **Chaîne d'un ordre** : stratégie → règles (`rules.py`) → RiskGuard → `submit_order` → adaptateur (un ordre à la fois, tâche propre, trace `inflight/` pour l'on-chain, inspection avant signature pour Solana).
- **Signaux, TA, recherche** : `queue.Queue` vidées par une minuterie du nœud. Jamais d'appel Nautilus depuis un thread.
- **Invariants** I1 à I8 : `docs/PLANNING.md` §5.

## 4. État au 2026-12-03T02:12Z (mesuré)
- Commits récents : `2bfa908` (lot 4), `089ed04` (D-024 et D-025).
- Items passing : IT-00 à IT-10, IT-18. Les autres (`IT-11`, `IT-12`, `IT-13` à `IT-17`, `IT-19`, `IT-20`) sont `failing`, rouges attendus.
- Dernière vérification complète prouvée VERTE : `.ahhh/run/verify/20261203T014741Z-full.log` (avant D-024). Celle d'après D-024 tourne (voir §0.3).
- D-024 : 41 oracles du lot 3 verts, 27 du lot 2 verts ; 18 + 13 mutants tués (`scratchpad/d024_lot3/mut_post.txt`, `scratchpad/d024_lot2/mut_post.txt`).
- Push : bloqué (D-006, 403 « Claude doesn't have GitHub access »). À retenter à chaque gate.
- Pointeur : `autonomie: attente-humain` (D-006 seulement ; aucun lot n'en dépend).

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` : JOURNAL, REGISTRE (D-001 à D-025, O-001 à O-109), PROFIL_PROJET, AUDIT_FONDATION, RECHERCHE, FEATURES.json v2, `spikes/`, `lots/LOT-0..8.md`.
- `docs/PLANNING.md` v2, gelé.
- Code (`src/brotrading/`) :
  - CLI : `init`, `config check`, `run`, `strategies list`, `wallet show|import|forget`, `secret set|…`, `markets jupiter|jupiter-predict`, `kill [--flatten]`, `unkill` ;
  - socle : `config.py`, `redact.py`, `secrets.py`, `wallet.py`, `modes.py`, `lock.py`, `risk.py`, `rules.py`, `verdict.py`, `logs.py`, `signals/hub.py`, `node.py` ;
  - `strategies/` (`BroStrategy`, registre, 4 intégrées) ;
  - `venues/` : FAKE, `jupiter/`, `jupiter_predict/`, `solana_tx.py` (inspection), `inflight.py` (trace).
- Oracles gelés : `tests/conftest.py`, `test_it{00..10,18}_*.py`, renforts D-020, D-022, D-024 (lots 2 et 3), doublures Jupiter, JUPPRED et hostiles.
- Outils : `scripts/verify.py`, `scripts/secret_scan.py`, CI Linux et Windows.

## 6. Décisions
- **Par délégation, les plus lourdes** : D-004 base Nautilus (retour cher) ; D-012 Kalshi maison (retour moyen) ; D-007 clé Phantom exportée (retour moyen) ; D-024 renfort et lignes de conduite d'exécution (retour moyen) ; D-002 papier par défaut ; D-010 contrat de config.
- **En attente de l'humain** : D-006, accès GitHub en écriture.

## 7. Points ouverts, dans l'ordre
1. Résultat de `verify --full` sur `089ed04`, puis rapport du relecteur (O-110 et suivants).
2. **P6** : lots 5 (Kalshi), 6 (Polymarket), 7 (webhook TradingView, Firecrawl, doctor, sondes), 8 (documentation).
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
- **Nautilus 2.0 attend la fin de `_submit_order` avant la commande suivante (O-109)** : tout travail long (HTTP, signature, attente d'issue) part dans une tâche à soi (`self.create_task`), sinon les ordres s'empilent sans rejet et partent après l'arrêt. Vaut pour Kalshi et Polymarket.
- `orders_open_count()` ne compte pas les ordres SUBMITTED : un adaptateur accepte l'ordre dès sa prise en charge, et les stratégies intégrées comptent aussi `orders_inflight_count()`.
- `Currency.from_str(code, strict=True)` lève ValueError pour un code inconnu ; `Money.from_str("x CODE")` est exact, `Money(float)` ne l'est pas.
- `sleep` au premier plan est bloqué par le harnais : boucle `until … ; do sleep 5; done` (avec `timeout`) ou tâche en arrière-plan.
- Le scan de secrets voit aussi les fichiers du chantier : ne pas recopier `api_key="…"` dans le registre.

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
