# HANDOFF — brotrading — 2026-12-02T22:52Z — phase P5, gate G4 passée

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier.
2. Lis, dans l'ordre :
   - `docs/PLANNING.md` v2 (§0, §5 invariants, §7 conception, §13 bis lots) ;
   - `.ahhh/chantiers/brotrading/FEATURES.json` v2 (21 items, un oracle par item) ;
   - `REGISTRE.md` : D-012 (Kalshi maison), D-013, D-015, O-013, O-014, O-020 ;
   - les 10 dernières lignes de `JOURNAL.md`.
3. Vérifie : `git -C /home/user/BroTrading status --short` (propre attendu) ; branche `claude/loving-einstein-ag5cc1`.
4. Prochaine action : P5, cadrage d'implémentation.
   - Lot 0 : `pyproject.toml` (repars de `.ahhh/run/tmp/winres/pyproject.toml`), `uv lock`, `scripts/verify.py`, `scripts/secret_scan.py`, `.gitignore` Python.
   - Puis T0 (green field : 0 test) avant tout code produit.
   - Puis les oracles `tests/acceptance/test_itNN_<sujet>.py` : écris-les, vérifie qu'ils sont rouges, gèle-les (sha256 dans `FEATURES.json`).
   - Enfin les contrats de lot (`lots/LOT-<n>.md`) et G5.

## 1. Mandat et règles (non négociables)
- Brief verbatim : `JOURNAL.md` §Lancement. Skill `ahhh-autonomous-bro` : autonomie de P0 à P7, sans validation intermédiaire.
- Branche `claude/loving-einstein-ag5cc1` imposée par la machine (C-001). Push sur elle seule, aucune PR.
- Aucun ordre réel, aucune écriture vers une plateforme, aucune clé dans le dépôt. Scan de secrets avant chaque commit.
- Un refus de garde (classifieur, proxy) ne se contourne pas. Exemples déjà rencontrés : `add_repo` refusé, commande composée avec `rm -rf` refusée.
- Pied de commit, obligatoire :
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01HjYy4hNjY17nzmGkYF6br1`
  Aucun identifiant de modèle ailleurs.
- Heures du journal : `date -u` à chaque entrée (ÉCART du 22:25Z).
- Commits P6 : `lot-<n>/IT-xx : <ce qui marche maintenant>`, un par item vérifié.

## 2. Périmètre (gelé, D-005)
- **Dans** : CA-1 à CA-12 (`JOURNAL.md` lignes 60 à 71). Lecture de CA-4 : D-013 ; preuve live de CA-4 : D-014.
- **Hors** : client Firecrawl complet, interface web, stratégie LLM, signature dans l'extension Phantom, serveur, Windows ARM, gestionnaire de fermeture de console (R-006).

## 3. Le système (plan v2)
- **Nœud** : un seul `LiveNode` NautilusTrader `2.0.0rc10`, moteur de risque actif, `LiveRiskEngineConfig(max_notional_per_order)` en second filet (D-004 rejugée : 91 contre 71).
- **Plateformes** :
  - Polymarket : adaptateur Nautilus, avec accueil par `polymarket-client==0.20.0` (IT-19) ;
  - Jupiter Swap (D-009), Jupiter Prediction et Kalshi (D-012) : adaptateurs BroTrading (httpx, solders, cryptography) ;
  - FAKE : hors ligne.
- **Papier** = Sandbox, soldes dans la devise de règlement : USD pour Kalshi, pUSD pour Polymarket, USDC pour Jupiter.
- **Live** = `mode: live` + `--live` + confirmation, avec une bannière.
- **Chaîne d'un ordre** : stratégie → règles de plateforme (`rules.py`, même verdict papier/live) → RiskGuard → `submit_order`.
- **Signaux, TA, recherche** : `queue.Queue` vidées par une minuterie du nœud. Jamais d'appel Nautilus depuis un thread : le processus avorte.
- **Invariants** I1 à I8 : `docs/PLANNING.md` §5.
- **Arborescence** : `src/brotrading/{cli,config,secrets,wallet,modes,lock,risk,rules,node,doctor,probe}.py`, `strategies/`, `venues/{fake,jupiter,jupiter_predict,kalshi,polymarket}/`, `signals/`, `research/`.

## 4. État au 2026-12-02T22:52Z (mesuré)
- Dernier commit avant celui de G4 : `b45d07a`. Commit G4 à suivre.
- Items : 21, tous `failing` ; aucun code.
- Push : bloqué (D-006, 403). Bundle de secours envoyé à 22:30Z (jusqu'à `cfe211e`) : à régénérer et renvoyer.

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` :
  - JOURNAL, REGISTRE (D-001 à D-015, H, R-001 à R-007, O-001 à O-023) ;
  - PROFIL_PROJET ;
  - AUDIT_FONDATION (§9 addendum) ;
  - RECHERCHE ;
  - FEATURES.json v2 ;
  - `spikes/`.
- `docs/PLANNING.md` v2, gelé.

## 6. Décisions
- **Par délégation, les plus lourdes** :
  - D-004 base Nautilus (retour cher) ;
  - D-012 Kalshi maison (retour moyen) ;
  - D-007 clé Phantom exportée (retour moyen) ;
  - D-002 papier par défaut ;
  - D-010 contrat de config.
- **Autres** : D-003, D-005, D-008, D-009, D-011, D-013, D-014, D-015.
- **En attente de l'humain** : D-006, accès GitHub en écriture. En attendant : tout en local, bundle, push retenté à chaque gate.

## 7. Points ouverts, dans l'ordre
1. **P5** : lot 0 (socle), T0, oracles rouges puis gelés, contrats de lot, G5.
2. **P6** : lots 0 à 8.
   - Relecteur indépendant à chaque lot (sous-agent neuf, reçoit le contrat du lot + `git diff`, jamais le journal).
   - Pré-mortem refait avant le lot 3.
3. **P7** :
   - revue adversariale ;
   - `GESTES_PROD.md` (install, doctor, papier, polymarket setup, sonde Kalshi démo, doctor --deep, petit live) ;
   - `RAPPORT_FINAL.md` ;
   - vérification complète rejouée ;
   - push ou bundle ;
   - message final.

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
- Heures estimées ≠ horloge : toujours `date -u`.

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
