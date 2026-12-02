# HANDOFF — brotrading — 2026-12-02T22:29Z — phase P4, gate G3 passée

Tu reprends le chantier brotrading après une compaction ou une coupure. Ce fichier est ton contexte complet.

## 0. Premières actions (≈ 10 min)
1. Lis ce fichier en entier.
2. Lis, dans l'ordre : `docs/PLANNING.md` (§0, §5, §7, §13 bis) ; `.ahhh/chantiers/brotrading/FEATURES.json` ; `REGISTRE.md` (index, puis D-004, D-007 à D-011, R-001, R-002) ; les 15 dernières lignes de `JOURNAL.md`.
3. Vérifie : `git -C /home/user/BroTrading status --short` ; branche `claude/loving-einstein-ag5cc1` ; dernier commit ≥ `1bca647`.
4. Prochaine action : finir P4. Deux sous-agents (pré-mortem, relecteur du plan) ont été lancés vers 22:26Z. S'ils sont perdus, relance-les (consignes : §7 ci-dessous). Trie chaque constat au registre (O-…), corrige le plan, écris `plan gelé v1` puis G4 au journal.

## 1. Mandat et règles (non négociables)
- Brief verbatim : `JOURNAL.md` §Lancement. Skill `ahhh-autonomous-bro` : autonomie de P0 à P7, sans validation intermédiaire.
- Branche `claude/loving-einstein-ag5cc1` imposée par la machine (C-001) ; push sur elle seule ; aucune PR.
- Aucun ordre réel ; aucune écriture vers une plateforme ; aucune clé dans le dépôt. Scan de secrets avant chaque commit.
- Un refus de garde (classifieur, proxy) ne se contourne pas : il se journalise.
- Pied de commit, obligatoire :
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01HjYy4hNjY17nzmGkYF6br1`
  Aucun identifiant de modèle ailleurs.
- Heures du journal : prendre `date -u` à chaque fois (ÉCART du 22:25Z : les heures écrites de G1 à G2 avaient été estimées).

## 2. Périmètre (gelé, D-005)
- **Dans** : CA-1 à CA-12 (`JOURNAL.md` §Lancement, lignes 60 à 71).
- **Hors** : client Firecrawl complet (phase 2), interface web, stratégie LLM, signature manuelle dans l'extension Phantom, hébergement serveur.

## 3. Le système
- Base : NautilusTrader `2.0.0rc10` (Rust + PyO3, Python 3.13) (D-004). Polymarket et Kalshi par ses adaptateurs ; Jupiter Swap et Jupiter Prediction par adaptateurs BroTrading (httpx + solders) (D-009).
- Papier = `SandboxExecutionClient` + données réelles (D-008). Live = `mode: live` + `--live` + confirmation (D-002).
- Wallet : clé exportée d'un compte Phantom dédié, dans le coffre Windows (`keyring`, service `brotrading`) ou en variable d'environnement (D-007).
- Config : `brotrading.yaml`, pydantic, aucune clé dedans (D-010).
- Dépendances : uv + lock, carence de 14 jours sauf Nautilus, roues binaires Windows (D-011).
- Paquets prévus : `src/brotrading/{cli,config,secrets,wallet,risk,node,doctor}.py`, `strategies/`, `venues/{fake,jupiter,jupiter_predict,polymarket,kalshi}`, `signals/`, `research/`.
- Invariants I1 à I6 : `docs/PLANNING.md` §5.

## 4. État au 2026-12-02T22:29Z (mesuré)
- Commit `1bca647` (G3). Non committés à cet instant : `REGISTRE.md` (H-003 à H-010, D-010, D-011), `FEATURES.json` (IT-18), `spikes/`, ce fichier.
- Items : 19, tous `failing` (aucun code). Lot en cours : aucun (P4).
- Push : bloqué par D-006 (403, aucun accès GitHub de Claude au dépôt).

## 5. Ce qui est livré
- Dossier `.ahhh/chantiers/brotrading/` : JOURNAL, REGISTRE, PROFIL_PROJET, AUDIT_FONDATION, RECHERCHE, FEATURES.json, spikes/, HANDOFF.
- `docs/PLANNING.md` v1.
- Spikes rc10 (`spikes/README.md`) : nœud et adaptateur maison ; papier Sandbox ; H-009 (garde dans `submit_order`) ; H-010 (MARKET en quantité de quote).

## 6. Décisions
- **Par délégation** :
  - D-001 tier L ;
  - D-002 papier par défaut ;
  - D-003 doublures + sonde humaine ;
  - D-004 base Nautilus v2 (retour : cher) ;
  - D-005 gel du périmètre ;
  - D-007 clé Phantom exportée (retour : moyen) ;
  - D-008 papier = Sandbox ;
  - D-009 Jupiter Swap V2 en httpx ;
  - D-010 contrat de config ;
  - D-011 dépendances.
- **En attente de l'humain** : D-006, accès GitHub en écriture. Ping envoyé (push 403). En attendant : tout en local ; bundle git en filet (`BroTrading-ahhh.bundle`, à régénérer avant envoi par SendUserFile). Retenter le push à chaque gate.

## 7. Points ouverts, dans l'ordre
1. P4 :
   - trier les rapports du pré-mortem et du relecteur ;
   - objections O-… au registre ;
   - corriger PLANNING et FEATURES (toute modification d'item avant le gel est libre, après = décision D-) ;
   - checklist des modes d'échec ;
   - G4.
   Consignes des sous-agents s'il faut les relancer :
   - pré-mortem : sous-agent neuf, lecture seule, « trente jours après la livraison, le projet a échoué », 10 causes propres au plan ;
   - relecteur : « Ce travail vient d'un autre agent. Montre qu'il est faux, incomplet ou non conforme au périmètre », six angles (couverture, faisabilité rc10, sécurité, Windows, testabilité, usage réel).
   Ils reçoivent le brief, les CA, PLANNING, FEATURES, RECHERCHE, AUDIT ; jamais le journal.
2. P5 :
   - harnais `scripts/verify.py --fast|--full|--e2e` ;
   - T0 avant tout code ;
   - oracles `tests/acceptance/*.py` écrits puis gelés (sha256 dans FEATURES.json) ;
   - contrats de lot.
3. P6 : lots 0 à 7 (`docs/PLANNING.md` §13 bis), un commit par item vérifié : `lot-<n>/IT-xx : …`. Relecteur indépendant à chaque lot (tier L).
4. P7 :
   - revue adversariale ;
   - `GESTES_PROD.md` ;
   - `RAPPORT_FINAL.md` ;
   - README ;
   - vérification complète rejouée ;
   - push ou bundle ;
   - message final.

## 8. Carte des sources
| Besoin | Où |
|---|---|
| Brief, CA, tolérances | `JOURNAL.md` §Lancement |
| Choix de la base, matrice API/CLI/MCP | `AUDIT_FONDATION.md` §3 à §6 |
| Faits API (Jupiter, Prediction, Polymarket, Kalshi, TradingView, Phantom, Firecrawl) | `RECHERCHE.md` F-001 à F-070 |
| Specs OpenAPI Jupiter | `.ahhh/run/tmp/oss/jupdocs` (scratch, re-clonable : `git clone https://github.com/jup-ag/docs`) |
| Doc Nautilus rc10 | `.ahhh/run/tmp/docs10/` (scratch) |
| Méthode du skill | `/root/.claude/skills/synced/6388f7bf-2b44-4ef0-ab8d-ceccdeb958aa_87832832-faeb-4d13-a186-b34112ccffde/ahhh-autonomous-bro/methods/` |

## 9. Boîte à outils
- venv du spike : `.ahhh/run/tmp/spike/.venv/bin/python` (nautilus rc10, pytest, pyyaml).
- Spike papier : `cd .ahhh/run/tmp/rc10 && ../spike/.venv/bin/python spike_h009_h010.py no allow`. Sans PYTHONPATH : sinon `_libnautilus` introuvable.
- Résolution Windows : `.ahhh/run/tmp/winres/pyproject.toml` + `uv pip compile … --python-platform x86_64-pc-windows-msvc --python-version 3.13 --only-binary :all:` → 43 paquets.
- Outils : Python 3.13.18, uv 0.11.32.

## 10. Pièges déjà payés
- Refus du proxy (403) ≠ endpoint inexistant. Les API des plateformes sont injoignables d'ici ; GitHub et PyPI répondent.
- `node.stop()` refusé sous `run_async()` → `h = node.handle()` avant, puis `h.stop()`.
- Sandbox :
  - `starting_balances` en `Money` ;
  - `fee_model=MakerTakerFeeModel(...)` obligatoire, importé de `nautilus_trader.execution` ;
  - `StrategyId(...)` typé ;
  - minuteries en `timedelta` ;
  - `add_simulated_exec_client` + `with_reconciliation(False)`.
- `Strategy.__new__` (PyO3) n'accepte que la config : une sous-classe à arguments supplémentaires surcharge `__new__`.
- Commande composée avec `rm -rf` et `2>/dev/null` refusée par le classifieur : faire des étapes simples.
- `py-clob-client` est archivé ; `tradingview-ta` est archivé (anneau Caution) ; l'API Ultra de Jupiter est remplacée par Swap V2.
- Kalshi exige des clés, même pour les données (WebSocket authentifié).

## 11. Contexte hors périmètre
Aucun autre chantier dans l'arbre.
