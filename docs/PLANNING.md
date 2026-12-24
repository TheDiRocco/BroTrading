# BroTrading — planning v2

**Pour** : le propriétaire de BroTrading · **Statut** : gelé v2 (2026-12-02, après autochallenge) · **Version** : v2
**Sources** :
- audit : `.ahhh/chantiers/brotrading/AUDIT_FONDATION.md` ;
- recherche : `.ahhh/chantiers/brotrading/RECHERCHE.md` ;
- registre (décisions D-, objections O-) : `.ahhh/chantiers/brotrading/REGISTRE.md`.

**Méthode** : chantier autonome ; les décisions « par délégation » sont à relire.

> **Depuis le 2026-12-24 (U-D17)**, TradingView sert à valider BroTrading, jamais à le faire tourner. Ce que ce planning en dit est remplacé par [la règle](VALIDATION_TRADINGVIEW.md) : alertes en papier seulement, indicateurs calculés par le bot.

## 0. TL;DR

- BroTrading est un bot de trading Python sur **NautilusTrader v2** (`2.0.0rc10`, D-004, rejugée après relecture : 91 contre 71 pour un cœur maison), dans **un seul processus et un seul nœud**, avec le moteur de risque actif.
- Quatre plateformes :
  - Polymarket : adaptateur officiel de Nautilus ;
  - Jupiter Swap, Jupiter Prediction et Kalshi : adaptateurs BroTrading en Python, sur les API REST officielles (D-009, D-012).
- **Papier par défaut** (D-002, D-008) : données réelles, exécution simulée par le `SandboxExecutionClient`. Les mêmes règles de forme d'ordre s'appliquent en papier et en live (O-013). Le live exige trois consentements et une confirmation à chaque lancement.
- **Changer de stratégie** :
  - `strategy: <nom>` dans `brotrading.yaml`, ou `brotrading run --strategy <nom>` ;
  - une stratégie maison est un fichier `.py` dans `strategies/`, qui hérite de `BroStrategy`.
- **Wallet Phantom** : clé exportée d'un compte dédié (Solana base58 + EVM hex), rangée dans le Gestionnaire d'identification de Windows par `brotrading wallet import` (D-007).
- **Trouver ses marchés** : `brotrading markets <plateforme> <recherche>` affiche des identifiants prêts à coller dans la config.
- **TradingView** : webhooks reçus dans une file, jamais d'ordre direct (D-015), et lecture de l'analyse technique sans bloquer le bot.
- **Firecrawl** : port `ResearchProvider` + adaptateur minimal, non bloquant ; le client complet vient en phase 2.
- **Garde-fous**, appliqués avant le marché :
  - taille maximale par ordre ;
  - perte du jour en valeur de marché ;
  - liste blanche d'instruments ;
  - kill switch (annule les ordres) ;
  - arrêt après N erreurs de stratégie ;
  - verrou d'instance ;
  - plafond de notionnel du moteur Nautilus en second filet.
- **Diagnostic** : `brotrading doctor` (lecture seule) et `doctor --deep` (signature à blanc Jupiter, sans exécution).
- **Non livré** : interface web, stratégie LLM, client Firecrawl complet, signature dans l'extension Phantom, exécution Windows prouvée depuis le cloud (CI Windows fournie, test manuel de 10 minutes).
- **Gestes de l'humain** (`GESTES_PROD.md`) :
  - comptes et clés (Jupiter, Kalshi, Polymarket via `brotrading polymarket setup`) ;
  - export de la clé Phantom ;
  - financement ;
  - tunnel HTTPS pour TradingView ;
  - sondes démo et lecture ;
  - premier lancement Windows.

## 1. Contexte et périmètre

Green field (`909eec5`). Périmètre gelé par D-005 : CA-1 à CA-12 (`JOURNAL.md` §Lancement). Lecture de CA-4 : D-013 ; preuve live de CA-4 : D-014.

## 2. Objectifs et non-objectifs

| Objectif | CA |
|---|---|
| Lancer le bot en papier sous Windows sans clé | CA-1 |
| Changer de stratégie sans toucher au code du bot | CA-2 |
| Agir sur Jupiter Swap, Polymarket, Kalshi, Jupiter Prediction | CA-3 à CA-6 |
| Recevoir TradingView et lire l'analyse technique | CA-7 |
| Relier un wallet Phantom sans fuite de secret | CA-8 |
| Brancher Firecrawl | CA-9 |
| Refuser tout ordre hors limites avant le marché | CA-10 |
| Documenter le mode d'interaction par plateforme | CA-11 |

Non-objectifs : rentabilité, haute fréquence, interface graphique, multi-utilisateur, hébergement serveur, Windows ARM (pas de roue Nautilus).

## 3. Modèle (entités jamais fusionnées)

1. **Config** (ce que l'humain veut) ≠ **Secrets** (jamais dans la config ni le dépôt).
2. **Stratégie** (décide) ≠ **Règles de plateforme** (forme d'ordre valide) ≠ **RiskGuard** (autorise) ≠ **Adaptateur** (parle à la plateforme).
3. **Signal** (alerte, résultat de recherche ou de TA) ≠ **Ordre** : un signal n'atteint une stratégie que par la file vidée sur le thread du nœud.
4. **Mode** papier ≠ live : même stratégie, mêmes règles de plateforme ; seul le client d'exécution change.
5. **Position Kalshi** = nette (YES ou NO, jamais les deux) ; **position Polymarket** = un instrument par jeton.

Anti-patterns de fusion :
- un webhook qui passe un ordre ;
- un appel réseau bloquant dans un callback de stratégie ;
- un thread qui touche un objet Nautilus (abandon du processus, vérifié).

## 4. Séparation des capacités

| Capacité | Source de vérité | Couplage interdit avec |
|---|---|---|
| Config (`brotrading.yaml`, D-010) | fichier de l'humain | secrets |
| Secrets | coffre Windows (`keyring`), environnement, ou fichier PEM hors dépôt pour Kalshi | journaux, config, dépôt |
| Ordres, positions, PnL | moteur Nautilus (cache, portefeuille) | — |
| Kill switch | fichier `<data_dir>/KILL` | — |
| Perte du jour | `RiskState` (`<data_dir>/risk-state.json`, écriture atomique) | — |
| Instance unique | verrou `<data_dir>/brotrading.lock` | — |

## 5. Contrat interne (invariants)

Chaque invariant est vérifié par l'oracle de l'item indiqué (`tests/acceptance/test_<item>.py`, voir §13 bis).

| # | Invariant | Oracle |
|---|---|---|
| I1 | Sans `mode: live` + `--live` + confirmation, aucun client d'exécution réel n'est construit | IT-03 |
| I2 | Aucun secret (clés privées, secret du webhook, clé Jupiter, identifiants Polymarket, PEM Kalshi) n'apparaît dans un journal, un `repr`, une exception, la config | IT-02, IT-06, IT-13 |
| I3 | Tout ordre qui ouvre ou augmente une exposition passe par les règles de plateforme puis le RiskGuard avant `submit_order`. Une stratégie qui contourne `BroStrategy` est bornée par le plafond de notionnel du moteur | IT-05 |
| I4 | Un `/execute` ambigu (Jupiter Swap ou Prediction) n'entraîne jamais de nouvel ordre tant que le statut n'est pas relu. Statut illisible = kill switch | IT-08, IT-10 |
| I5 | Un webhook sans le bon secret ne produit aucun signal ; aucun thread autre que celui du nœud ne touche un objet Nautilus | IT-13 |
| I6 | Changer de stratégie = changer un nom | IT-04 |
| I7 | Les règles de forme d'ordre donnent le même verdict en papier et en live | IT-05 |
| I8 | Une source lente (TA, Firecrawl, plateforme) ne bloque pas la boucle du nœud | IT-14, IT-15 |

Question test : « si demain on remplace Nautilus, qu'est-ce qui change ? »
- Ça change : les adaptateurs, la classe de base des stratégies, le constructeur du nœud.
- Ça ne change pas : la config, le wallet, les règles, le RiskGuard, les signaux, la recherche.

## 6. Frontière

- **CLI** `brotrading` :
  - `init`, `run [--strategy] [--live] [--duration]`, `doctor [--deep]` ;
  - `markets <plateforme> <recherche>` ;
  - `strategies list`, `config check` ;
  - `wallet show | import | forget` ;
  - `polymarket setup`, `probe <plateforme>` ;
  - `kill [--flatten]`, `unkill`, `--version`.
- **Config** `brotrading.yaml` (pydantic, `extra = forbid`, y compris les `Params` de chaque stratégie) : contrat avec l'humain (D-010).
- **Webhook** `POST /webhook/tradingview` : corps JSON `{"secret", "strategy"?, "action", "symbol", …}` ; corps ≤ 64 Kio.
- **Stratégie** : classe `BroStrategy` (`src/brotrading/strategies/base.py`) :
  - hooks `on_start`, `on_quote`, `on_bar`, `on_fill`, `on_signal`, `on_research`, `on_timer` ;
  - services `self.wallet_addresses`, `self.ta`, `self.research`, `self.rules` ;
  - helpers `buy`, `sell`, `buy_quote`, `limit`.

## 7. Conception

```text
                 ┌─────────────────────── poste Windows ─────────────────────────┐
 TradingView ─HTTPS(tunnel)─▶ WebhookServer (thread) ─▶ queue.Queue ─┐            │
 Firecrawl local ◀─ ResearchProvider (pool, délai) ─▶ queue.Queue ───┤ vidées par │
 bourses (U-D11) ◀─ TAProvider (pool, cache) ─────────────────────────┘ minuterie  │
 brotrading.yaml ─▶ Config ─▶ Pré-vol ─▶ NodeBuilder ─▶ LiveNode (1 seul, risque ON)│
 coffre Windows ─▶ Wallet ─────────────────┘  │ BroStrategy ─ règles ─ RiskGuard   │
                 │                            ├ Jupiter Swap ─────── api.jup.ag/swap/v2
                 │                            ├ Jupiter Prediction ─ api.jup.ag/prediction/v1
                 │                            ├ Kalshi (BroTrading) ─ external-api(.demo).kalshi.com
                 │                            ├ Polymarket (Nautilus) ─ CLOB V2
                 │                            └ FAKE (hors ligne, tests et démo)
                 └──────────────────────────────────────────────────────────────────┘
```

**Pré-vol**. Une plateforme activée sans ses prérequis est exclue avec un WARN, et le nœud tourne avec les autres (O-004). Exemples de prérequis manquants :
- clé Jupiter Prediction ;
- identifiants Polymarket en live ;
- clé Kalshi en live.

En papier, Kalshi, Polymarket et Jupiter Swap ont des données publiques sans clé.

**Flux d'un ordre**. Événement → stratégie → `bro_submit` → règles de plateforme → RiskGuard → `submit_order` → moteur de risque Nautilus (plafond de notionnel) → client d'exécution (Sandbox en papier, réel en live) → `OrderFilled` ou `OrderRejected` → stratégie, et `RiskState`.

**Jupiter Swap (live)** :
1. Ordre MARKET (achat en quote, vente en base, `ExactIn`).
2. `GET /swap/v2/order` (taker = wallet).
3. Signature partielle `solders` (`VersionedTransaction.populate`, signature du taker à son index).
4. `POST /swap/v2/execute`.

Issue de `/execute` :
- `Success` : fill aux montants réels ;
- `Failed` : rejet ;
- ambigu : resoumission unique des mêmes octets (même signature, Solana dédoublonne), puis statut inconnu, kill switch, CRITICAL.

L'état de compte vient des soldes, lus par RPC Solana public en lecture.

**Jupiter Prediction (live)** :
- Achat : `POST /orders` (dépôt en USD, ≥ 5) → signature → `POST /execute` → `GET /orders/status/{orderPubkey}`.
- Vente partielle : `POST /orders` (`isBuy:false`, `positionPubkey`, `contractsMicro`).
- Tout fermer : `DELETE /positions/{pubkey}`.
- Garde d'écart de prix avant `/execute`.

**Kalshi (D-012)** :
- Données : REST public interrogé à intervalle.
- Instruments YES et NO ; acheter NO à p = `ask` du carnet YES à 1 − p.
- LIMIT seulement : `POST /portfolio/events/orders` signé RSA-PSS ; annulation `DELETE /portfolio/events/orders/{id}`.
- Suivi par lecture des ordres et des fills.
- Environnement démo par défaut ; production seulement en `mode: live` avec `environment: production`.

**Polymarket** : configs data et exec de Nautilus (signature_type, funder, clé EVM du wallet, identifiants L2 du coffre). Accueil par `brotrading polymarket setup` (SDK officiel `polymarket-client`).

**Signaux, TA, recherche** :
- Le thread du webhook et les pools de TA et de recherche ne font que déposer dans des `queue.Queue` bornées.
- Une minuterie de `BroStrategy` (thread du nœud) vide les files et appelle `on_signal` et `on_research`.
- `self.ta.latest(symbol)` lit un cache rafraîchi en arrière-plan.

**Erreurs de stratégie** : `BroStrategy.__init_subclass__` enveloppe chaque `on_*`. Au-delà de `risk.max_strategy_errors` (3) : kill switch, `cancel_all_orders`, CRITICAL.

**Arrêt** : `on_stop` annule les ordres ouverts de la stratégie ; Ctrl+C documenté ; arrêt d'environ 10 s (Nautilus).

**Réconciliation** (live) : chaque client d'exécution maison fournit les rapports d'ordres, de fills, de positions et l'état de compte.

## 8. Alternatives considérées

- Base : `AUDIT_FONDATION.md` §3 et l'addendum (D-004 rejugée).
- Kalshi : D-012 (nœud dédié en bypass, deux processus, adaptateur maison).
- Phantom : D-007 (Server SDK, approbation dans l'extension).
- Serveur webhook : D-015 (aiohttp, starlette).

## 9. Préoccupations transverses

### Modèle de menaces (STRIDE)

| Élément | Menace | Réponse | Exigence testable |
|---|---|---|---|
| Webhook | S : faux émetteur | secret dans le corps, comparaison à temps constant (`hmac.compare_digest`) | I5 ; ASVS V2.10 |
| Webhook | D : déni de service | corps ≤ 64 Kio (413), file bornée (503 si pleine), réponse immédiate | IT-13 |
| Webhook | T : ordre direct | le signal est une donnée ; stratégie, règles, RiskGuard | I3, I5 |
| Webhook | E : abandon du processus | aucun objet Nautilus touché hors du thread du nœud | IT-13 (POST réel sur nœud papier) |
| Secrets | I : divulgation | coffre, PEM hors dépôt, `SecretStr`, champ `secret` retiré avant journal, aucune config Nautilus journalisée, scan de secrets | I2 |
| Clés | E : vol → vidage du wallet | compte Phantom dédié et peu provisionné, limites de risque basses par défaut | doc + CA-10 |
| Config | T : live involontaire | triple consentement + bannière + confirmation saisie | I1 |
| Lancement | T : deux instances sur un wallet | verrou exclusif | IT-03 |
| Stratégie | E : contournement de la garde | plafond de notionnel du moteur | I3 (stratégie hostile) |
| Adaptateurs HTTP | S : MITM | HTTPS vérifié (httpx), hôtes en dur, surchargeables par la config seulement | tests d'URL |
| Réponses des API | T : données malformées | validation pydantic, statut inconnu = rejet explicite | tests de contrat |
| Exécution ambiguë | double ordre | I4 | IT-08, IT-10 |
| Dépendances | chaîne d'approvisionnement | `uv.lock` avec hachages, carence de 14 jours (D-011), actions CI épinglées par SHA | IT-00, IT-18 |

### Observabilité

- **Console** : journal `brotrading` en français (décisions, refus avec raison, signaux reçus sans secret, plateformes exclues) ; Nautilus à partir de WARN ; sans couleurs ; UTF-8 forcé.
- **Fichier** : journal complet, avec rotation.
- **« Dégradé »** : toujours un WARN nommé.

### Compatibilité Windows

- Python 3.13 (3.14 et 3.15 résolus aussi) ; `pathlib` ; aucun signal POSIX.
- `keyring`, qui utilise le Gestionnaire d'identification : la limite d'environ 1 280 caractères exclut le PEM Kalshi (O-009).
- Verrou `msvcrt` ; `scripts/install.ps1` ; CI `windows-latest`.

## 10. Dépendances

- `nautilus_trader==2.0.0rc10` ;
- `solders` ;
- `httpx` ;
- `keyring` ;
- `pydantic` ;
- `PyYAML` ;
- `eth-account` ;
- `polymarket-client==0.20.0` ;
- `cryptography` ;
- en dev : `pytest`.

Toutes en roues Windows (D-011). Tableau final dans `RECHERCHE.md` §Dépendances, figé au lock.

## 11. Scénarios de qualité

| # | Source → stimulus → réponse → mesure | Oracle |
|---|---|---|
| Q1 | Jupiter `/execute` en timeout → une resoumission des mêmes octets → aucun second `/order` | IT-08 |
| Q2 | Webhook avec mauvais secret → 401 → 0 signal | IT-13 |
| Q3 | Stratégie au-delà de `max_order_usd` → refus avant l'adaptateur → 0 appel HTTP | IT-05 |
| Q4 | Firecrawl éteint → `doctor` dit « indisponible », le bot tourne | IT-15, IT-16 |
| Q5 | Config live sans `--live` → papier + WARN | IT-03 |
| Q6 | API Jupiter 429 → attente, reprise, pas de rafale | IT-07 |
| Q7 | Fournisseur TA bloqué 5 s → minuteries de la stratégie à l'heure | IT-14 |
| Q8 | Kalshi activé sans clé en live → plateforme exclue, les autres tournent | IT-06 |
| Q9 | Stratégie qui lève 3 fois → kill switch, ordres annulés | IT-05 |

## 12. Stratégie de test

- **Un oracle par item** : `tests/acceptance/test_it<NN>_<sujet>.py`, écrit avant le code et gelé en P5 (sha256 dans `FEATURES.json`). La commande lance le fichier seul. Le harnais exige « N passés, 0 échec, N > 0 » ; le code 5 de pytest est un échec.
- **Doublures HTTP** : `httpx.MockTransport` alimenté par des fixtures tirées des specs OpenAPI Jupiter (`jup-ag/docs`) et des modèles de l'adaptateur Rust Kalshi. On y ajoute des cas fabriqués :
  - transaction Solana à 2 signataires ;
  - 429 ;
  - timeout ;
  - statut inconnu.
- **Nœud réel** en papier pour les invariants de thread et de risque (Sandbox + plateforme FAKE ou données de fixture).
- **Bout en bout** : `brotrading run` en papier, FAKE, durée bornée.
- **Harnais** : `uv run python scripts/verify.py --fast | --full | --e2e`.

## 13. Lots

Items, vérifications et lots : `.ahhh/chantiers/brotrading/FEATURES.json`.

### 13 bis. Plan d'exécution

| Lot | But | Items | Fichiers principaux | Dépend de |
|---|---|---|---|---|
| 0 | Socle : projet, lock, harnais, scan de secrets, résolution Windows, CI | IT-00, IT-18 | `pyproject.toml`, `uv.lock`, `scripts/verify.py`, `scripts/secret_scan.py`, `.github/workflows/ci.yml` | — |
| 1 | Config, secrets, wallet, CLI de base, modes, verrou | IT-01, IT-02, IT-03 | `src/brotrading/{config,secrets,wallet,cli,modes,lock}.py` | 0 |
| 2 | Stratégies, règles, RiskGuard, nœud, papier FAKE | IT-04, IT-05, IT-06 | `src/brotrading/{strategies/,risk.py,rules.py,node.py,venues/fake.py,signals/hub.py}` | 1 |
| 3 | Jupiter Swap | IT-07, IT-08 | `src/brotrading/venues/jupiter/` | 2 |
| 4 | Jupiter Prediction | IT-09, IT-10 | `src/brotrading/venues/jupiter_predict/` | 3 |
| 5 | Kalshi | IT-12, IT-20 | `src/brotrading/venues/kalshi/` | 2 |
| 6 | Polymarket | IT-11, IT-19 | `src/brotrading/venues/polymarket/` | 2 |
| 7 | TradingView, Firecrawl, doctor, sondes | IT-13, IT-14, IT-15, IT-16 | `src/brotrading/{signals/,research/,doctor.py,probe.py}` | 2 à 6 |
| 8 | Docs, installation, matrice | IT-17 | `README.md`, `docs/`, `scripts/install.ps1` | tous |

**Ordre par risque** :
1. Le socle et le cœur d'abord (lots 0 à 2).
2. L'exécution signée Jupiter ensuite (lot 3), parce que c'est le risque H.
3. Kalshi, qui porte le plus de code maison, avant Polymarket.

Un pré-mortem est refait avant le lot 3, qui est le plus risqué (tier L).

## 14. Mise en production

Pas de prod serveur : la « prod » est le poste Windows de l'humain. Le détail sera dans `GESTES_PROD.md` (P7). Ordre :
1. Installation (`scripts/install.ps1`).
2. `doctor`.
3. Papier.
4. `polymarket setup` et sondes de lecture.
5. Sonde Kalshi en démo (ordre, annulation).
6. `doctor --deep` (signature Jupiter à blanc).
7. Petit live.

Le local ne prouve pas la forme réelle des réponses des API (D-003) : les sondes de l'humain le prouvent.

## 15. Anti-patterns interdits

1. ❌ Ordre envoyé depuis le récepteur de webhook. ✅ Signal → file → stratégie → règles → RiskGuard.
2. ❌ `print(wallet)` qui montre une clé. ✅ `repr` masqué, adresses publiques seulement.
3. ❌ Nouvel ordre après un `/execute` en timeout. ✅ Resoumettre les mêmes octets ou relire le statut, puis « inconnu » et kill switch.
4. ❌ `mode: live` dans un exemple. ✅ `mode: paper` partout.
5. ❌ Clé dans `brotrading.yaml`. ✅ `wallet import`, variable d'environnement, ou chemin de fichier PEM.
6. ❌ Appel réseau bloquant dans `on_quote`. ✅ Pool + file, ou cache.
7. ❌ Appeler une méthode de stratégie depuis un thread. ✅ `queue.Queue` vidée par une minuterie du nœud.
8. ❌ Deux nœuds dans un processus, ou bypass du risque. ✅ Un nœud, risque actif.

## 16. Inconvénients

- Nautilus v2 est en release candidate (R-005) ; son API PyO3 est particulière.
- Python 3.13 au minimum.
- Trois adaptateurs maison à maintenir (Jupiter Swap, Jupiter Prediction, Kalshi), dont un sur une API connue ici par un code tiers (R-007).
- Le cycle ordre / annulation Polymarket en live n'est prouvé que par la sonde de l'humain (D-014).

## 17. Hypothèses charnières

| H- | Énoncé | Statut | Test |
|---|---|---|---|
| H-007bis | `/execute` ambigu résolu sans nouvel ordre | à prouver | IT-08 + sonde |
| H-009 | sous-classe à paramètres + surcharge de `submit_order` | vérifiée, portée réduite | spike + IT-05 |
| H-010 | MARKET en quantité de quote dans le Sandbox | vérifiée | spike |
| H-008 | vente Prediction = position entière | invalidée (O-007) | — |

## 18. Questions non résolues

| À trancher | Question | Décision ou lot |
|---|---|---|
| AVANT le code | aucune | — |
| PENDANT le code | forme exacte des réponses Kalshi V2 (`_fp`, prix en dollars) | lot 5, depuis les modèles Rust |
| HORS périmètre | approbation dans l'extension Phantom, fermeture brutale de la console (R-006) | non-objectifs |

## 19. Further considerations

- Stratégie LLM (déclencheur : client Firecrawl de phase 2).
- Signature dans l'extension Phantom (déclencheur : l'humain veut valider chaque trade).
- Nautilus `2.0.0` final (déclencheur : publication sur PyPI).
- WebSocket Kalshi authentifié (déclencheur : la latence du polling gêne une stratégie).

## 20. Faits corrigés — ne pas réintroduire

1. `py-clob-client` ne fonctionne plus (F-020).
2. L'API Ultra de Jupiter est remplacée par Swap V2 (F-001) ; Swap V2 = `ExactIn` seulement.
3. Le WebSocket Kalshi exige une clé, mais pas le REST public (F-032).
4. `node.stop()` est refusé sous `run_async()` : utiliser `node.handle()`.
5. Le Sandbox exige `fee_model` et des `Money`, dans la devise de règlement.
6. L'adaptateur Kalshi de Nautilus exige un nœud dédié en bypass (D-012).
7. Un thread qui appelle Nautilus fait avorter le processus (`PyStrategy is unsendable`).
8. La config de risque du nœud live est `LiveRiskEngineConfig`, pas `RiskEngineConfig`.
9. Les ventes partielles Jupiter Prediction existent (`contractsMicro`).
10. `StrategyConfig` avale les arguments inconnus : valider les paramètres avec pydantic.

## 21. Versions du plan

| Version | Date | Changement |
|---|---|---|
| v1 | 2026-12-02 | création (G3) |
| v2 | 2026-12-02 | autochallenge : pré-mortem (O-001 à O-011), relecteur (O-012 à O-023), D-012 à D-015 |

## 22. Carte des sources

| Quoi | Où |
|---|---|
| Décisions et objections | `REGISTRE.md` |
| Faits | `RECHERCHE.md` |
| Choix de la base | `AUDIT_FONDATION.md` |
| Items | `FEATURES.json` |
| Spikes | `.ahhh/chantiers/brotrading/spikes/` |
