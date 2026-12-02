# BroTrading — planning v1

**Pour** : le propriétaire de BroTrading · **Statut** : gelé v1 (2026-12-02) · **Version** : v1
**Sources** : audit `.ahhh/chantiers/brotrading/AUDIT_FONDATION.md`, recherche `.ahhh/chantiers/brotrading/RECHERCHE.md`, registre `.ahhh/chantiers/brotrading/REGISTRE.md`
**Méthode** : chantier autonome ; les décisions « D-… délégation » sont à relire.

## 0. TL;DR

- BroTrading est un bot de trading Python construit sur **NautilusTrader v2** (D-004), épinglé à `2.0.0rc10`.
- Quatre plateformes :
  - **Jupiter Swap** et **Jupiter Prediction** : adaptateurs BroTrading (API REST officielles) ;
  - **Polymarket** et **Kalshi** : adaptateurs officiels de Nautilus.
- **Mode papier par défaut** (D-002, D-008) : données réelles, exécution simulée par le `SandboxExecutionClient` de Nautilus. Le mode live exige trois consentements.
- **Changer de stratégie** : `strategy: <nom>` dans `brotrading.yaml`, ou `brotrading run --strategy <nom>`. Une stratégie maison = un fichier `.py` déposé dans `strategies/`.
- **Wallet Phantom** : clé exportée d'un compte Phantom dédié (Solana base58 + EVM hex), rangée dans le Gestionnaire d'identification de Windows via `brotrading wallet import` (D-007).
- **TradingView** : récepteur de webhooks (alertes → signaux des stratégies) et lecture de l'analyse technique (`tradingview-ta`, anneau Caution).
- **Firecrawl** : port `ResearchProvider` et adaptateur minimal (`health`, `scrape`, `search`) ; le client complet est en phase 2.
- **Garde-fous** : taille maximale par ordre, perte journalière maximale, liste blanche d'instruments, kill switch ; tout est vérifié avant l'envoi au marché.
- `brotrading doctor` sonde la config, le wallet, Firecrawl et les plateformes, en lecture seule.
- Non livré : interface web, stratégie LLM, client Firecrawl complet, signature manuelle dans l'extension Phantom.
- Gestes de l'humain : comptes et clés API (Jupiter, Kalshi, Polymarket), export de la clé Phantom, financement, tunnel HTTPS pour TradingView, premier lancement sous Windows (`GESTES_PROD.md`).

## 1. Contexte et périmètre

Green field (`909eec5` : README + .gitignore). Périmètre gelé par D-005 : CA-1 à CA-12 (`JOURNAL.md` §Lancement).

## 2. Objectifs et non-objectifs

| Objectif | CA |
|---|---|
| Lancer le bot en papier sous Windows sans clé | CA-1 |
| Changer de stratégie sans toucher au code du bot | CA-2 |
| Agir sur Jupiter Swap, Polymarket, Kalshi, Jupiter Prediction | CA-3 à CA-6 |
| Recevoir TradingView et lire l'analyse technique | CA-7 |
| Relier un wallet Phantom sans fuite de clé | CA-8 |
| Brancher Firecrawl | CA-9 |
| Refuser tout ordre hors limites avant le marché | CA-10 |
| Documenter le mode d'interaction par plateforme | CA-11 |

Non-objectifs : rentabilité, haute fréquence, interface graphique, multi-utilisateur, hébergement serveur.

## 3. Modèle (entités jamais fusionnées)

1. **Config** (ce que l'humain veut) ≠ **Secrets** (clés, jamais dans la config ni le dépôt).
2. **Stratégie** (décide) ≠ **Adaptateur** (parle à une plateforme) ≠ **RiskGuard** (autorise).
3. **Signal** (alerte TradingView, recherche) ≠ **Ordre** : un signal ne devient un ordre que par une stratégie, puis par le RiskGuard.
4. **Mode** papier ≠ live : c'est le même code de stratégie ; seul le client d'exécution change.

Anti-pattern de fusion : un webhook TradingView qui passe un ordre directement, sans stratégie ni garde.

## 4. Séparation des capacités

| Capacité | Source de vérité | Couplage interdit avec |
|---|---|---|
| Config (`brotrading.yaml`) | fichier de l'humain | secrets |
| Secrets | coffre Windows (`keyring`) ou environnement | journaux, config, dépôt |
| État des ordres et positions | moteur Nautilus (cache) | stratégies (lecture seule via cache) |
| Kill switch | fichier `<data_dir>/KILL` | — |
| Perte du jour | `RiskState` (`<data_dir>/risk-state.json`) | — |

## 5. Contrat interne (invariants)

| # | Invariant | Vérifié par |
|---|---|---|
| I1 | Sans `mode: live` + `--live` + confirmation, aucun client d'exécution réel n'est construit | `tests/acceptance/test_risk_and_modes.py` |
| I2 | Une clé privée n'apparaît jamais dans un log, un `repr`, une exception, la config | `tests/acceptance/test_wallet.py`, scan de secrets |
| I3 | Tout ordre de stratégie passe par `RiskGuard.check` avant `submit_order` | `tests/acceptance/test_risk_and_modes.py` |
| I4 | Un `/execute` Jupiter ambigu n'entraîne jamais un nouvel `/order` pour le même ordre | `tests/acceptance/test_jupiter_swap.py` |
| I5 | Un webhook sans le bon secret ne produit aucun signal | `tests/acceptance/test_tradingview.py` |
| I6 | Changer de stratégie = changer un nom | `tests/acceptance/test_strategies.py` |

Question test : « si demain on remplace Nautilus par un autre moteur, qu'est-ce qui change ? » Les adaptateurs et la classe de base des stratégies ; pas la config, le wallet, le RiskGuard, TradingView, Firecrawl.

## 6. Frontière

- **CLI** `brotrading` : `run`, `doctor`, `strategies list`, `config check`, `wallet show | import | forget`, `kill`, `unkill`, `--version`.
- **Config** `brotrading.yaml` (schéma pydantic, `src/brotrading/config.py`) : contrat avec l'humain, à relire (D-010).
- **Webhook** `POST /webhook/tradingview` : corps JSON `{"secret", "action", "symbol", …}`.
- **Stratégie** : classe `BroStrategy` (`src/brotrading/strategies/base.py`) : contrat avec les stratégies de l'humain.

## 7. Conception

```text
                 ┌────────────── poste Windows de l'humain ──────────────┐
 TradingView ──HTTPS(tunnel)──▶ WebhookServer ─▶ SignalHub ─┐            │
                 │                                          ▼            │
 brotrading.yaml ─▶ Config ─▶ NodeBuilder ─▶ LiveNode (Nautilus v2)      │
 coffre Windows ─▶ Wallet ──────┘             │  Stratégies (BroStrategy)│
 Firecrawl local ◀── ResearchProvider ◀───────┤  RiskGuard ─▶ RiskEngine │
                 │                            ├─ Jupiter Swap (data/exec)── api.jup.ag/swap/v2
                 │                            ├─ Jupiter Prediction ─────── api.jup.ag/prediction/v1
                 │                            ├─ Polymarket (Nautilus) ──── clob/gamma polymarket
                 │                            └─ Kalshi (Nautilus) ──────── external-api.kalshi.com
                 └─────────────────────────────────────────────────────────┘
```

Flux d'un ordre : événement (cotation, signal, minuterie) → stratégie → `bro_submit` → RiskGuard → `submit_order` → RiskEngine Nautilus → client d'exécution (Sandbox en papier, réel en live) → événements `OrderFilled`/`OrderRejected` → stratégie, et `RiskState` (PnL du jour).

Jupiter Swap (live) : ordre MARKET → `GET /swap/v2/order` (taker = wallet) → signature `solders` → `POST /swap/v2/execute` → `Success` : fill (quantités réelles `inputAmountResult`, `outputAmountResult`) ; `Failed` : rejet ; erreur réseau ou 5xx : relecture par resoumission du même couple dans les 2 min, puis statut « inconnu » journalisé, sans nouvel ordre (I4).

Jupiter Prediction (live) : BUY → `POST /orders` (dépôt en USD) → signature → `POST /execute` (context) → suivi `GET /orders/status/{orderPubkey}` ; SELL → `DELETE /positions/{positionPubkey}` → signature → `/execute`.

## 8. Alternatives considérées

Voir `AUDIT_FONDATION.md` §3 (Hummingbot, OctoBot, cœur maison, Freqtrade) et D-007 (Server SDK de Phantom, approbation dans l'extension).

## 9. Préoccupations transverses

### Modèle de menaces (STRIDE)

| Élément | Menace | Réponse | Exigence testable |
|---|---|---|---|
| Webhook TradingView | S : faux émetteur | secret partagé dans le corps (comparaison à temps constant), liste d'IP TradingView optionnelle | I5 ; ASVS V2.10 |
| Webhook | D : déni de service | corps ≤ 64 Kio, réponse immédiate, file bornée | test de taille |
| Webhook | T : injection d'ordre direct | un signal n'est qu'une donnée ; la stratégie décide ; RiskGuard | I3 |
| Clés (Solana, EVM, Kalshi) | I : divulgation | coffre Windows, masquage `repr`, jamais journalisées, scan de secrets | I2 |
| Clés | E : vol → vidage du wallet | compte Phantom dédié, peu provisionné ; limites de risque | doc + CA-10 |
| Config | T : passage en live involontaire | triple consentement | I1 |
| Adaptateurs HTTP | S : MITM | HTTPS vérifié (httpx par défaut), hôtes en dur et surchargeables seulement par config | test des URL |
| Réponses des API | T : données malformées | validation pydantic, refus explicite | tests de contrat |
| Dépendances | chaîne d'approvisionnement | `uv.lock` avec hachages, versions épinglées | `uv lock --check` |

### Observabilité

Journaux Nautilus + logger `brotrading` (décisions, refus du RiskGuard, signaux reçus). « Dégradé » journalisé : une source indisponible (Firecrawl, TA) produit un `WARN` explicite.

### Compatibilité Windows

Python 3.13 (exigé par Nautilus v2) ; chemins `pathlib` ; aucun signal POSIX ; `keyring` → Gestionnaire d'identification de Windows ; serveur webhook en `http.server` de la bibliothèque standard.

## 10. Dépendances nouvelles

Tableau final dans `RECHERCHE.md` §Dépendances, figé au lock (lot 0).

## 11. Scénarios de qualité

| # | Source → stimulus → réponse → mesure | Test |
|---|---|---|
| Q1 | Jupiter `/execute` timeout → relecture → aucun second `/order` | `test_jupiter_swap.py::test_ambiguous_execute_never_reorders` |
| Q2 | Webhook avec mauvais secret → 401 → 0 signal | `test_tradingview.py` |
| Q3 | Stratégie qui dépasse `max_order_usd` → refus avant l'adaptateur → 0 appel HTTP | `test_risk_and_modes.py` |
| Q4 | Firecrawl éteint → `doctor` dit « indisponible », le bot tourne | `test_research.py` |
| Q5 | Config live sans `--live` → démarrage en papier, avertissement | `test_risk_and_modes.py` |
| Q6 | API Jupiter 429 → attente puis reprise, pas de rafale | `test_jupiter_swap.py::test_rate_limit_backoff` |

## 12. Stratégie de test

- Oracles d'acceptation dans `tests/acceptance/` (écrits avant le code, gelés en P5 avec leur sha256 dans `FEATURES.json`).
- Doublures HTTP : `httpx.MockTransport` alimenté par des fixtures tirées des specs OpenAPI officielles (`tests/fixtures/`).
- Bout en bout : `brotrading run` en papier avec la plateforme hors ligne `FAKE` et la stratégie choisie, sur une durée bornée.
- Vérification : `uv run python scripts/verify.py --fast | --full | --e2e`.

## 13. Lots

Voir `.ahhh/chantiers/brotrading/FEATURES.json` (items, lots, vérifications) et §13 bis.

### 13 bis. Plan d'exécution

| Lot | But | Items | Fichiers principaux | Dépend de |
|---|---|---|---|---|
| 0 | Socle : projet, lock, harnais, scan de secrets, résolution Windows | IT-00, IT-18 | `pyproject.toml`, `uv.lock`, `scripts/verify.py`, `scripts/secret_scan.py` | — |
| 1 | Config, secrets, wallet, CLI de base | IT-01, IT-02, IT-03 | `src/brotrading/{config,secrets,wallet,cli}.py` | 0 |
| 2 | Stratégies, RiskGuard, constructeur du nœud, papier hors ligne | IT-04, IT-05, IT-06 | `src/brotrading/{strategies/,risk.py,node.py,venues/fake.py}` | 1 |
| 3 | Jupiter Swap | IT-07, IT-08 | `src/brotrading/venues/jupiter/` | 2 |
| 4 | Jupiter Prediction | IT-09, IT-10 | `src/brotrading/venues/jupiter_predict/` | 3 |
| 5 | Polymarket et Kalshi | IT-11, IT-12 | `src/brotrading/venues/{polymarket,kalshi}.py` | 2 |
| 6 | TradingView, Firecrawl, doctor | IT-13 à IT-16 | `src/brotrading/{signals/,research/,doctor.py}` | 2 |
| 7 | Docs, exemples, matrice | IT-17 | `README.md`, `docs/` | tous |

Ordre par risque : le socle et le cœur (lots 0 à 2) d'abord ; l'exécution signée (lot 3) ensuite, car c'est le risque H ; le reste après.

## 14. Mise en production

Pas de prod serveur : la « prod » est le poste Windows de l'humain. Ordre : installation → `doctor` → papier → démo Kalshi → petit live. Détail dans `GESTES_PROD.md` (P7). Le local ne peut pas prouver la forme réelle des réponses des API (D-003) : la sonde `doctor --venues` en lecture seule la prouvera.

## 15. Anti-patterns interdits

1. ❌ Ordre envoyé depuis le récepteur de webhook. ✅ Signal → stratégie → RiskGuard.
2. ❌ `print(wallet)` qui montre la clé. ✅ `repr` masqué, adresse publique seulement.
3. ❌ Réessayer `/order` après un `/execute` en timeout. ✅ Relire par resoumission, puis « inconnu ».
4. ❌ `mode: live` par défaut dans un exemple. ✅ `mode: paper` partout.
5. ❌ Clé dans `brotrading.yaml`. ✅ `brotrading wallet import` ou variable d'environnement.

## 16. Inconvénients

- Nautilus v2 est en release candidate (R-005) ; son API PyO3 est inhabituelle (configs, `timedelta`, identifiants typés).
- Python 3.13 est obligatoire.
- Kalshi exige des clés même en papier (WebSocket authentifié, F-032).

## 17. Hypothèses charnières

| H- | Énoncé | Test | Lot |
|---|---|---|---|
| H-007 | resoumission = relecture | `test_ambiguous_execute_never_reorders` (doublure) + sonde humaine | 3 |
| H-008 | vente Prediction = position entière | sonde humaine | 4 |
| H-009 | une sous-classe de `Strategy` peut porter ses propres paramètres et services | spike P5 | 2 |
| H-010 | le Sandbox accepte des ordres MARKET en quantité de quote (achats Jupiter) | spike P5 | 3 |

## 18. Questions non résolues

| À trancher | Question | Décision ou lot |
|---|---|---|
| AVANT le code | aucune | — |
| PENDANT le code | quantité des achats Jupiter (base ou quote) | lot 3, selon H-010 |
| HORS périmètre | approbation dans l'extension Phantom | non-objectif (D-007) |

## 19. Further considerations

- Stratégie LLM (déclencheur : client Firecrawl de phase 2).
- Signature dans l'extension Phantom (déclencheur : l'humain veut valider chaque trade).
- Passage à Nautilus v2 final (déclencheur : publication de `2.0.0` sur PyPI).

## 20. Faits corrigés — ne pas réintroduire

1. `py-clob-client` ne fonctionne plus (F-020).
2. L'API Ultra de Jupiter est remplacée par Swap V2 (F-001).
3. Kalshi n'est pas utilisable sans clé, même en lecture temps réel (F-032).
4. `node.stop()` est refusé sous `run_async()` : utiliser `node.handle()` (AUDIT §4).
5. Le Sandbox exige un `fee_model` explicite et des `Money` (spike P2).

## 21. Versions du plan

| Version | Date | Changement |
|---|---|---|
| v1 | 2026-12-02 | création |

## 22. Carte des sources

Décisions → `REGISTRE.md` ; faits → `RECHERCHE.md` ; choix de base → `AUDIT_FONDATION.md` ; items → `FEATURES.json`.
