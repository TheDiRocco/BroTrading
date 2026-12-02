# Recherche de fondation — BroTrading — 2026-12-02

> P1 en green field (`methods/RECHERCHE_FONDATION.md`). Preuves : clones locaux sous `.ahhh/run/tmp/oss/` (ignoré par git, SHA notés ici), métadonnées PyPI lues le 2026-12-02, spike local sous `.ahhh/run/tmp/spike` et `.ahhh/run/tmp/rc10`.

## 1. Candidats examinés

| # | Candidat | Licence | Dernière activité | Venues natives utiles (exécution) | Windows natif | Preuve |
|---|---|---|---|---|---|---|
| A | **NautilusTrader v2** (`nautilus_trader==2.0.0rc10`, Rust + PyO3) | LGPL-3.0-or-later | commit `c448352` du 2026-12-02 ; rc10 publiée le 2026-11-30 | Polymarket (Protocol V2), Kalshi | oui : roue `win_amd64` ; CI `windows-2022` | PyPI JSON ; `docs/getting_started/installation.md:3-26` ; `RELEASES.md:561` |
| A′ | NautilusTrader v1 (`1.231.0`, Cython) | LGPL-3.0 | branche `develop_v1`, correctifs de sécurité seulement ~3 mois | Polymarket ; **pas de Kalshi** | oui | `git ls-tree develop_v1:nautilus_trader/adapters` ; `MIGRATION_V2.md:6-8` |
| B | Hummingbot + Gateway | Apache-2.0 | 2026-11-18 | Jupiter (via Gateway TypeScript), `kalshi_perpetual` ; **pas de Polymarket** | non : pas de roue Windows, Docker ou source | `git ls-tree hb` ; PyPI (aucune roue win) ; README §Docker |
| C | OctoBot + OctoBot-prediction-market | GPL-3.0 | 2026-03-30 | Polymarket en chantier (« 🚧 ») ; Kalshi « upcoming » | oui (OctoBot) | `opm/README.md` |
| D | Cœur maison léger + SDK officiels + lib unifiée (pmxt / openpx) | MIT | pmxt 2026-07-18 ; openpx 2026-05-14 | pmxt : Polymarket, Kalshi (écriture Kalshi via un serveur Node local) ; openpx : Polymarket, Kalshi | oui | clones `pmxt@4a367d8`, `openpx@2004eb0` ; `pmxt/sdks/python/README.md:4,67-83` |
| E | Freqtrade | GPL-3.0 | 2026-11-30 | aucune (échanges centralisés via ccxt) | oui | PyPI |
| F | Frameworks d'agents IA (ElizaOS, Solana Agent Kit) | MIT / Apache-2.0 | actifs | Jupiter (swap) ; prédiction par plugins tiers | Node | recherche web (N5), non approfondi : pas de moteur de risque ni de papier |

Constat décisif : **le client Python officiel de Polymarket, `py-clob-client`, est archivé et « no longer functional »** (`py-clob-client/README.md:1-7`, `b076b04`). Polymarket a migré vers un protocole V2 et un SDK unifié (`Polymarket/py-sdk`, paquet `polymarket-client==0.21.0`, MIT). Une base qui n'a pas suivi cette migration est cassée sur Polymarket. NautilusTrader l'a suivie (`RELEASES.md:561-562`, « Added Polymarket Protocol V2 market data, execution… ») ; pmxt et openpx n'ont plus de commit depuis juillet et mai 2026 (non vérifié s'ils supportent V2 : leur dernier commit est antérieur à la bascule annoncée dans le README de py-clob-client).

## 2. Critères (écrits à 22:20Z, avant la notation)

Éliminatoires :
- **X1** : tourne nativement sous Windows (sans WSL ni Docker obligatoires) — brief.
- **X2** : licence OSI permettant l'usage privé et la modification.
- **X3** : maintenu (commit < 3 mois), car les plateformes cassent leurs API (Polymarket V2).
- **X4** : couvre au moins une des plateformes du brief en exécution.

Notés 1 / 3 / 9 :

| Critère | Poids | 1 | 3 | 9 |
|---|---|---|---|---|
| K1 couverture native (exécution) des 4 plateformes | 3 | 0-1 | 2 | 3-4 |
| K2 sécurité : moteur de risque, mode papier, backtest | 3 | aucun | un ou deux | les trois |
| K3 extensibilité : interface d'adaptateur documentée, testable hors réseau | 2 | à inventer | documentée | documentée + gabarit hors réseau prouvé |
| K4 maturité : tests, CI, discipline de release | 2 | faible | correcte | élevée (fuzzing, benches, CI multi-OS) |
| K5 exploitation Windows : un seul process, `pip install` | 2 | plusieurs services | un service + compilation | un process, roue binaire |
| K6 changement de stratégie simple | 2 | code à modifier | classe + config | nom dans la config |
| K7 lisibilité pour l'humain (API, doc) | 1 | API mouvante, complexe | correcte | simple |

## 3. Notation

| Critère (poids) | A Nautilus v2 | B Hummingbot | C OctoBot | D Cœur maison + SDK |
|---|---|---|---|---|
| X1 Windows | ✅ | ❌ éliminé | ✅ | ✅ |
| X2 licence | ✅ LGPL | ✅ | ✅ GPL | ✅ MIT |
| X3 maintenu | ✅ | ✅ | ✅ (mars 2026, limite) | ⚠️ pmxt / openpx > 3 mois ; SDK officiels OK |
| X4 couverture | ✅ | ✅ | ✅ | ✅ |
| K1 (3) | 3 (Polymarket, Kalshi) | — | 1 | 3 (polymarket-client ; Kalshi en HTTP direct) |
| K2 (3) | 9 (RiskEngine, `SandboxExecutionClient`, backtest) | — | 3 | 1 (tout à écrire) |
| K3 (2) | 9 (`docs/developer_guide/python_adapters.md`, gabarit `examples/live/_template`, spike OK) | — | 3 | 9 (code à soi) |
| K4 (2) | 9 (fuzzing `crates/adapters/kalshi/fuzz`, benches, CI 3 OS) | — | 3 | 1 (code neuf) |
| K5 (2) | 9 (roue `win_amd64`) | — | 3 | 9 |
| K6 (2) | 3 (classe + config ; enveloppe BroTrading à ajouter) | — | 3 | 9 |
| K7 (1) | 1 (v2 en release candidate, API PyO3 particulière) | — | 3 | 9 |
| **Total** | **3·3+3·9+2·9+2·9+2·9+2·3+1·1 = 97** | éliminé | **3·1+3·3+2·3+2·3+2·3+2·3+1·3 = 39** | **3·3+3·1+2·9+2·1+2·9+2·9+1·9 = 77** |

E (Freqtrade) et F (agents IA) sortent sur X4 et K2 sans notation détaillée : Freqtrade ne couvre aucune des plateformes ; les frameworks d'agents n'ont ni moteur de risque ni mode papier, et un agent LLM reste possible plus tard comme stratégie (H-002).

## 4. Spike (observation N0)

`nautilus_trader==2.0.0rc10` installé en Python 3.13.18 (`uv pip install`), puis :
1. `import nautilus_trader.adapters.kalshi, …polymarket, …sandbox` : OK ; `KalshiDataClientConfig`, `KalshiExecutionClientConfig`, `PolymarketExecutionClientConfig(private_key, funder, signature_type, …)`, `SandboxExecutionClientConfig(venue, starting_balances, …)` présents.
2. Un `LiveNode` avec le gabarit d'adaptateur Python du tag `v2.0.0rc10` et une stratégie maison, **sans réseau** : `quote 1.12345/1.12349 → submitted → filled 1.12349 ×1000` (script `.ahhh/run/tmp/rc10/spike_node.py`, sortie `EVENTS [('quote', …), ('submitted', …), ('filled', '1.12349', '1000')]`).
3. `Strategy` expose `publish_signal`, `subscribe_signal`, `on_signal`, `publish_data`, `subscribe_data` : les alertes TradingView peuvent circuler sur le bus du moteur.

Piège relevé : `node.stop()` est refusé quand le nœud tourne par `run_async()` ; il faut `node.handle()` avant le lancement, puis `handle.stop()`. L'arrêt a ensuite dépassé 10 s (`TimeoutError`) : l'arrêt propre est à traiter en P6.

## 5. Décision

**D-004 : NautilusTrader v2, épinglé à `2.0.0rc10`, est la base de BroTrading.** BroTrading ajoute ce qui manque :
- les adaptateurs Python Jupiter Swap et Jupiter Prediction, sur l'interface officielle `nautilus_trader.live.clients` ;
- les signaux TradingView (webhook → `publish_signal`) ;
- le port de recherche Firecrawl ;
- le wallet Phantom ;
- une enveloppe de configuration et de CLI qui rend le changement de stratégie trivial (K6).

Raisons : seul candidat qui couvre Polymarket (protocole V2, à jour) et Kalshi en exécution, avec un moteur de risque, un mode papier et un backtest, une roue Windows, et une interface d'adaptateur Python prouvée hors réseau.

Sensibilité : la v2 est en release candidate. Si l'API Python change de façon incompatible entre rc, ou si la roue Windows échoue sur Windows 10/11 grand public (seul Windows Server 2022 est dans la CI), le choix se rouvre. Jalons :
- P6 : la résolution des dépendances pour Windows est prouvée ici (`uv pip compile --python-platform x86_64-pc-windows-msvc`) ;
- `GESTES_PROD.md` : premier lancement sur le poste Windows de l'humain ;
- si la rc suivante casse l'API utilisée, on reste sur rc10 (épinglée, lockfile) jusqu'à la v2 finale.

Repli documenté (option D) : un moteur maison léger, `polymarket-client` officiel et Kalshi en HTTP direct. Il coûterait le moteur de risque, le mode papier et le backtest à réécrire.

## 6. Matrice d'interaction (API > CLI > MCP), première version

| Plateforme | Mode retenu | Pourquoi | Alternative écartée |
|---|---|---|---|
| Jupiter Swap | API REST officielle (`api.jup.ag`) + signature locale (solders) | API officielle documentée | MCP Jupiter tiers (non officiels) |
| Jupiter Prediction | API REST officielle (`api.jup.ag/prediction/v1`, bêta) + signature locale | API officielle | — |
| Polymarket | API (CLOB V2) via l'adaptateur Rust de Nautilus | API officielle, adaptateur maintenu | SDK `polymarket-client` (gardé en réserve), pmxt |
| Kalshi | API REST + WebSocket v2 via l'adaptateur Rust de Nautilus | API officielle | SDK `kalshi_python_sync` (licence propriétaire, `LicenseRef-Proprietary`) |
| TradingView | Webhooks d'alertes (mécanisme officiel sortant) + lecture TA par HTTP non officiel | aucune API publique de données | serveurs MCP TradingView (non officiels, scraping) |
| Firecrawl (local) | API REST auto-hébergée | API officielle | MCP Firecrawl |
| Phantom | clé exportée, signée localement ; ou approbation dans l'extension (API du provider injecté) | aucune API serveur pour un wallet d'extension ; le Server SDK de Phantom est expérimental, sur invitation, et crée des wallets neufs | — |

Aucune plateforme n'exige le repli MCP.

## 7. Grille de sortie (G1, green field)

| # | Question | Réponse | Preuve ou hypothèse |
|---|---|---|---|
| 1 | Déclencheur, fréquence | l'humain lance `brotrading run` ; boucle continue ; événements de marché, minuteries, alertes TradingView | brief ; spike |
| 2 | Sorties, effets | ordres et swaps sur 4 plateformes ; journaux locaux ; fichiers d'état | brief |
| 3 | Unité de travail | un événement (cotation, signal) → décision de stratégie → 0..n ordres | moteur Nautilus |
| 4 | Entrée invalide | config validée au démarrage (refus explicite) ; webhook non authentifié → 401 ; ordre hors limites → refus du moteur de risque | à tester (CA-7, CA-10) |
| 5 | Cible muette | timeouts et reprises de l'adaptateur ; pour Jupiter : erreur → ordre rejeté, aucune double soumission | H-007 |
| 6 | Rejeu | un swap rejoué n'est pas idempotent : chaque transaction a son blockhash ; on ne resoumet jamais une transaction après un échec ambigu sans relire son statut | à concevoir (P3) |
| 7 | Échec à mi-course | transaction envoyée sans confirmation : statut « inconnu » journalisé, relu par signature | à concevoir (P3) |
| 8 | Contrat hôte | interface `nautilus_trader.live.clients` (propriétaire : Nautech) ; format de config BroTrading (propriétaire : ce dépôt) | `python_adapters.md` |
| 9 | Authentification, secrets | clés Phantom (Solana base58, EVM hex), clé RSA Kalshi, clé API Jupiter : coffre Windows ou variables d'environnement | H-005, R-002 |
| 10 | Limites | quotas API Jupiter (clé gratuite ou payante), taux Kalshi, réseau local | P2 |
| 11 | Santé | `brotrading doctor` (sondes), journaux structurés, statut par adaptateur | à créer |
| 12 | Promesses invérifiables ici | forme exacte des réponses Jupiter, Kalshi, Polymarket en réel (D-003) | sonde humaine |
| 13 | Hypothèses ouvertes | H-002 à H-007 | registre |
| 14 | Gestes humains | comptes Kalshi et Polymarket, clé API Jupiter, export de clé Phantom, financement, premier live | `GESTES_PROD.md` |
| 15 | (domaine) Restrictions géographiques | Jupiter Prediction bloque les IP US et coréennes ; Polymarket et Kalshi ont leurs règles par pays | R-004, P2 |
| 16 | (domaine) Précision des prix | Nautilus en haute précision (128 bits) dans les roues officielles ; prix de prédiction en [0, 1] | `installation.md:430-440` |
| 17 | (domaine) Frais | frais de prise Polymarket et Kalshi, frais de réseau Solana : modélisés en papier | P2 |

## 8. Baseline

Green field : sans objet pour BroTrading. Baseline des voisins : `nautilus_trader==2.0.0rc10` installé et fonctionnel (§4).

## 9. Addendum P4 (2026-12-02T22:50Z) : faits nouveaux et choix rejugé

Source : relecteur indépendant (O-012, O-022), faits vérifiés dans la doc rc10.

**Faits nouveaux** :
- L'adaptateur Kalshi de Nautilus n'accepte les ordres que sur un nœud dédié Kalshi en `LiveRiskEngineConfig.bypass=true` (`docs10/docs/integrations/kalshi.md:649-656`).
- Un seul `LiveNode` est permis par processus.
- Le Sandbox ne sait pas ouvrir d'exposition NO Kalshi (`kalshi.md:944`).
- MARKET n'est pas implémenté pour Kalshi (`kalshi.md:596`).

**Choix rejugé** :
- Kalshi passe par un adaptateur BroTrading en Python (D-012).
- Avec le même barème (§2), K1 de A et K1 de D valent 1. Résultat : A = **91**, D = **71**, et D-004 est maintenue.
- Point de bascule : K2 de A à 3 (A = 73). Jalon : le papier sur BinaryOption, prouvé par IT-06, IT-10 et IT-12.

**Matrice d'interaction, v2** (remplace §6 pour Jupiter et Kalshi) :

| Plateforme | Mode retenu | Pourquoi | Alternatives officielles écartées |
|---|---|---|---|
| Jupiter Swap | API REST Swap V2 + signature locale partielle (solders) | API d'abord, selon le brief | CLI officielle `jup` (pré-v1 : Spot, Perps, Lend) ; MCP officiel `https://mcp.jup.ag` (lecture-écriture, 72 outils, dont Swap et Prediction : `ai/trading-mcp.mdx:5`) |
| Jupiter Prediction | API REST `prediction/v1` (bêta) + signature locale | API d'abord | MCP officiel `mcp.jup.ag` |
| Polymarket | API CLOB V2 via l'adaptateur Nautilus ; accueil par le SDK officiel `polymarket-client` | API, adaptateur maintenu | `py-clob-client` (archivé) |
| Kalshi | API REST V2 via l'adaptateur BroTrading (D-012) | API d'abord ; un seul nœud avec le risque actif | adaptateur Nautilus (nœud dédié en bypass) ; SDK `kalshi_python_sync` (propriétaire) |
