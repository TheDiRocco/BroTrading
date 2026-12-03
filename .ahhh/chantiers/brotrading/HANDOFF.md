# HANDOFF — brotrading — 2026-12-03T13:20Z — phase P7 : G7 non atteinte (verify --full rouge sur 3dc5a38) → D-041 en cours ; puis vérification rejouée, bundle, rapport final

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier, puis `REGISTRE.md` (D-039 à D-041 en fin de fichier) et les 15 dernières lignes de `JOURNAL.md`.
2. Arbre : `git -C /home/user/BroTrading status --short`. Derniers commits :
   - `a69d7d7` oracle D-041 gelé seul (test_d041_renfort.py + fake_d041.py, rouge 3/3) ;
   - `3d24c36` brouillon de `RAPPORT_FINAL.md` (repères `__COMMIT__`, `__VERIFY__`, `__BUNDLE_SHA__` à remplir) ;
   - `0f3506b` GESTES_PROD finalisé (code vérifié `3dc5a38`, **à mettre à jour** vers le commit final) ;
   - `3dc5a38` D-040 inscrit.
   Non commités au moment de ce handoff : `src/brotrading/node.py` (papier : `PAPER_POST_STOP_SECS = 1` au lieu de 0) et `scripts/verify.py` (délai 1800 s ; `UV_LOCKED` retiré pour `--frozen`).
3. **Tâches de fond** (ne pas relancer en double) :
   - course `blijy8q1w` : oracle D-041 ×3 puis `test_d036_renfort -k test_b` ×20 avec le correctif (sorties `scratchpad/flake/vert_d041_*.log`, `fix_*.log`) ;
   - relecteur indépendant de D-041 (agent neuf) : rapport dans `scratchpad/review_d041.md`.
4. **Suite, dans l'ordre** :
   1. si verts et relecture sans bloquant : preuve `preuves/d041/vert_d041.txt`, commit du code (node.py + verify.py), journal ;
   2. vérification complète rejouée sur un worktree propre du nouveau commit, **sans `UV_LOCKED` dans l'environnement de lancement** : `env -u PYTHONUNBUFFERED PYTHONPATH=$W/src BROTRADING_KEYRING=memory .venv/bin/python scripts/verify.py --full`, puis `--e2e` (≈ 70 min ; sorties `raw/p7/verify_full.out`, `verify_e2e.out`) ; ensuite `uv sync --locked` dans `/home/user/BroTrading` (le `uv run` du worktree redirige l'installation éditable) ;
   3. verte : copier les résumés dans `preuves/p7/verify_full.txt`, `verify_e2e.txt` ; retirer le worktree ; GESTES_PROD (commit vérifié) ; `git bundle create brotrading.bundle claude/loving-einstein-ag5cc1` (ignoré par git), `git bundle verify`, sha256 ;
   4. RAPPORT_FINAL : remplir les repères ; nombre de tests (somme mesurée, ≈ 706 + 1 de D-041) ; D-041 dans les décisions ; risques résiduels ;
   5. pointeur `autonomie: terminee`, HANDOFF, GATE G7 au journal, commit, tentative de push (403 attendu, D-006) ;
   6. SendUserFile du bundle, message final (format du skill), PushNotification.
5. **Courses de tests** (O-122) : toujours `scratchpad/run_serial.sh <commande>` ; ne jamais modifier `src/` pendant une course dans l'arbre.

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
- **Doctor et sondes** (lot 7b, D-033, D-035) : `doctor.py` (lectures publiques GET en un essai ; `--deep` = `check_and_sign` de `venues/jupiter/execution.py` sur un vrai `/order` avec taker, jamais `/execute`), `probe.py` (`probe kalshi` démo seulement, « oui » exact ; `probe polymarket` avec une garde posée sur `polymarket.clients.secure.SyncTransport` à l'appel, retirée en `finally`).
- **Signaux, TA, recherche** (lot 7a, D-033) : `signals/webhook.py` (ThreadingHTTPServer démon, `POST /webhook/tradingview`), `signals/ta.py` (`TaProvider`, `FETCH` injectable), `research/` (port, `firecrawl.py`, façade `Research`), `pool.py` (threads démons). Les résultats passent par la `SignalHub`, vidée toutes les 0,25 s sur le thread du nœud. Jamais d'appel Nautilus depuis un thread.
- **Invariants** I1 à I8 : `docs/PLANNING.md` §5.

## 4. État (mesuré, voir le journal)
- **21 items sur 21 `passing`** ; vérification complète du 2026-12-03 12:04Z → 13:09Z sur `3dc5a38` : **ROUGE**, 24 verts, 3 échecs (D-041) ; `--e2e` VERT.
  - IT-18 : `UV_LOCKED=1` hérité du lancement, refusé avec `--frozen` (défaut du lancement ; `verify.py` s'en protège désormais) ;
  - IT-20 : `test_d032_renfort.py` (≈ 946 s) coupé par le délai de 900 s de `verify.py` (porté à 1800 s) ;
  - IT-11 : `test_d036_renfort::test_b` instable (2 rouges sur 12 sur le code actuel) : délai d'après-arrêt papier à 0 (cause lue dans Nautilus, REGISTRE D-041).
- Audit final (D-040) traité ; restent en risques résiduels : M-5, M-6, m-4, m-8 à m-13, m-15, O-135.
- ruff propre ; scan de secrets : 0 constat.
- Push : bloqué (D-006, 403). L'humain ajoutera BroTrading à l'application GitHub « Claude » plus tard (il est sur mobile). Retenter à la livraison ; sinon bundle.
- **Auto-compaction** : rétablie (`autoCompactEnabled: true`, `autoCompactWindow` 1 000 000). Ne plus y toucher.
- Pointeur : `autonomie: attente-humain` (D-006 seulement).

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` : JOURNAL, REGISTRE (D-001 à D-041, O-001 à O-135), PROFIL_PROJET, AUDIT_FONDATION, RECHERCHE (avec revalidation P7), FEATURES.json, `lots/`, `GESTES_PROD.md` (final, à ré-aligner sur le commit vérifié), `RAPPORT_FINAL.md` (brouillon), `preuves/`.
- Code complet (`src/brotrading/`), README, `scripts/install.ps1`, `examples/strategies/essai_ordre.py`, CI (`timeout-minutes: 150`).
- Oracles gelés : 21 items + renforts D-020 à D-041 (empreintes dans FEATURES `oracles`).

## 6. Décisions
- **Par délégation, les plus lourdes** : D-004 base Nautilus ; D-012 Kalshi maison ; D-007 clé Phantom exportée ; D-024 lignes de conduite d'exécution ; D-031 Polymarket live par le client Nautilus ; D-036 annulation des ordres au repos à l'arrêt ; D-040 suites de l'audit final ; D-041 délai d'après-arrêt papier.
- **En attente de l'humain** : D-006, accès GitHub en écriture.

## 7. Points ouverts, dans l'ordre
1. D-041 : verts, relecture, commit (§0.4).
2. G7 : vérification complète rejouée, bundle, rapport, message final (§0.4).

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
- **Boucle d'attente qui se voit elle-même** : `until ! ps aux | grep -q "[p]ytest"` dans la même commande qu'un `python -m pytest` ne finit jamais (la ligne du shell parent contient « pytest »). Toujours `scratchpad/run_serial.sh <commande>` : verrou `flock` entre mes courses, puis `scratchpad/wait_pytest.sh` (ne compte que `python … -m pytest`).
- **`PYTHONUNBUFFERED=1`** est posé dans cet environnement : un `print(a, b)` part en morceaux, coupés par le journal Rust de Nautilus. Les fixtures `run_py` et `uv_cli` le retirent (D-034) ; un `Popen` maison doit faire de même s'il cherche une ligne imprimée en plusieurs morceaux.
- **Ne jamais modifier un script bash pendant qu'il tourne** : bash le lit au fil de l'exécution (fin de `regress_clean.sh` cassée le 2026-12-03).
- **Copie propre = worktree détaché** (`git worktree add --detach`), pas `git archive` : IT-00 lance `git ls-files` et `git check-ignore`.

- **`uv run` dans un worktree dont `.venv` est un lien** réinstalle le projet éditable vers le worktree : `uv sync --locked` dans `/home/user/BroTrading` ensuite (vérifier `python -c "import brotrading;print(brotrading.__file__)"`).
- **`UV_LOCKED` et `--frozen`** : uv refuse les deux ensemble ; ne jamais exporter `UV_LOCKED` au lancement de `verify.py` (il le pose lui-même).
- **Délai d'après-arrêt à 0** : Nautilus cesse de traiter les événements à l'échéance (branche prioritaire du `select!`) ; tout accusé après le premier tour est perdu (D-041).
- `test_d032_renfort.py` dure ≈ 16 min sur 4 cœurs ; `verify --full` ≈ 65 à 75 min.

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
