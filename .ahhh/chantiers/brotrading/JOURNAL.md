# Journal du chantier brotrading

> **Écrit pour** : le propriétaire de BroTrading, et pour toi après une compaction. **Ajouts seulement, en fin de fichier.** La reprise lit les 40 dernières lignes.
> **Fuseaux** : heures en UTC, plus l'heure de l'humain, Europe/Zurich, supposée (H-001).
> **Sorties brutes** : `.ahhh/chantiers/brotrading/raw/`, ignoré par git.

## Lancement

- **Mandat (verbatim)** :

> « Je veux un bot de trading
>
> Il doit avoir accèas à Trading view, pour la recherche Web j'ai un firecrawl local, on fera le client en phase 2 mais il doit etre pret a s'y connecter. Il doit pouvoir agir sur Jupiter : [Jupiter: The Home of Onchain Finance](https://jup.ag/?lang=fr) et sur Polymarket (jupiter a aussi un marché de prédction il doit aussi pouvoir agir dessus)
> idem pour Kalshi. Si existant : privilégie l'interaction Via API, puis CLI et dernier fallback : MCP
>
> JE dois pouvoir lui changer de stratégie simplement et le connecter à un wallet : Phantom
>
> check ce qui existe coté OpenSource cela doit etre la base du projet, fais tes audit et check et détermine lequel est le meilleur puis go autonomie
>
> Le projet s'appelle : BroTrading
>
> Tu fais tout dans ton environnement Cloud Anthropic et une fois prêt on le runnera sur mon host Windows »

- **Procédure suivie** : ahhh-autonomous-bro, tier L, branche `claude/loving-einstein-ag5cc1` (imposée par la machine, C-001).
- **Règles tenues** : aucun ordre réel, aucune écriture sur une plateforme de trading, aucun secret dans le dépôt ; le seul geste distant est le push de la branche de session, imposé par la machine.

### Interprétation

| Phrase | Lecture retenue | Pourquoi | Hypothèse |
|---|---|---|---|
| « bot de trading » | un moteur qui exécute des stratégies interchangeables. Une stratégie peut être à règles (signaux TradingView, indicateurs) ou, plus tard, pilotée par un LLM à partir de la recherche web. | La mention de MCP et de la recherche web suggère un agent IA ; la demande « changer de stratégie simplement » suggère des stratégies à règles. Un moteur à stratégies enfichables couvre les deux : c'est la lecture la plus réversible. | H-002 |
| « accès à Trading view » | (a) recevoir les alertes TradingView par webhook, la seule intégration officielle ; (b) lire les indicateurs et l'analyse technique par une bibliothèque open source non officielle | TradingView n'a pas d'API publique de données | H-003 |
| « firecrawl local … prêt à s'y connecter » | un port `ResearchProvider` + configuration (`FIRECRAWL_URL`) + un adaptateur minimal et sa sonde de santé. Le client complet (crawl, extraction, usage par les stratégies) est en phase 2. | « on fera le client en phase 2 » | H-004 |
| « agir sur Jupiter » | swaps spot via l'API officielle de Jupiter (aggrégateur Solana), signés par le wallet | jup.ag = agrégateur de swaps | — |
| « marché de prédiction Jupiter » | l'API Prediction de Jupiter : lister, acheter, vendre, positions | brief | — |
| « idem pour Kalshi » | lister, carnet, ordres, positions via l'API REST officielle de Kalshi | brief | — |
| « API, puis CLI, puis MCP » | ordre de préférence par plateforme, documenté dans une matrice ; chaque choix est justifié | brief | — |
| « connecter à un wallet Phantom » | Phantom est une extension de navigateur : un bot ne peut pas lui faire signer sans clic humain. Deux modes : (1) clé d'un compte Phantom dédié, exportée et lue depuis le coffre de Windows ou une variable d'environnement, signature automatique ; (2) mode « approbation » : la transaction est signée dans Phantom par l'humain. Décision en P2. | contrainte technique d'un wallet non custodial | H-005 |
| « runner sur mon host Windows » | Python natif sous Windows, sans WSL ni Docker obligatoires ; procédure PowerShell | brief | H-006 |

### Variables

| Variable | Valeur | Classe | Source |
|---|---|---|---|
| Périmètre inclus | moteur, stratégies enfichables, connecteurs Jupiter swap, Jupiter Prediction, Polymarket, Kalshi, TradingView (webhook + TA), port Firecrawl, wallet Phantom, mode papier, garde-fous de risque | explicite + déduite | brief |
| Périmètre exclu | client Firecrawl complet (phase 2), interface graphique, hébergement, stratégies rentables « garanties » | explicite (Firecrawl) / déduite | brief |
| Dépôt, branche de départ | `TheDiRocco/BroTrading`, `909eec5` (README + .gitignore .NET) | explicite | `git log` |
| Critères de succès | tourne sur Windows, stratégie changeable simplement, agit sur les 4 marchés, wallet Phantom | explicite | brief |
| Contraintes | base open source auditée ; API > CLI > MCP ; Windows | explicite | brief |
| Profondeur de tests | non dite : unitaires + contrats contre doublures HTTP + bout en bout en mode papier | inconnue → défaut | — |
| Échéance | non dite | inconnue → aucune | — |
| Orchestration | non dite : Ultracode OFF, un sous-agent à la fois | inconnue → défaut | SKILL.md §Orchestration |
| Pings supplémentaires | non dits : grille par défaut | inconnue → défaut | — |
| Langue du produit | français pour la doc ; code et identifiants en anglais | déduite | brief en français |

### Critères d'acceptation

| # | Quand… | Alors… | Vérifié par |
|---|---|---|---|
| CA-1 | on installe BroTrading sous Windows (Python ≥ 3.11) et lance `brotrading run` sans clé | le bot démarre en mode papier, exécute la stratégie configurée et journalise ses décisions, sans aucun ordre réel | test e2e papier (Linux) + vérification humaine Windows (GESTES_PROD) |
| CA-2 | l'humain change `strategy:` dans la config, passe `--strategy <nom>`, ou dépose un fichier dans `strategies/` | la nouvelle stratégie tourne sans autre changement de code ; `brotrading strategies list` la montre | tests |
| CA-3 | une stratégie demande un swap sur Jupiter | le connecteur obtient un devis, construit la transaction, la signe avec le wallet et l'envoie (live) ou la simule (papier) | tests de contrat contre doublure HTTP + vérification humaine |
| CA-4 | une stratégie agit sur Polymarket | marchés listés, carnet lu, ordre limite placé et annulé, positions lues (live via le client officiel, papier simulé) | tests de contrat + vérification humaine |
| CA-5 | une stratégie agit sur Kalshi | marchés, carnet, ordre, annulation, positions ; requêtes signées selon la doc officielle ; environnement démo sélectionnable | tests (dont vecteurs de signature) + vérification humaine en démo |
| CA-6 | une stratégie agit sur le marché de prédiction de Jupiter | événements et marchés listés, achat et vente de positions, positions lues | tests de contrat + vérification humaine |
| CA-7 | TradingView envoie une alerte webhook, ou une stratégie demande un indicateur | l'alerte authentifiée par secret devient un signal livré à la stratégie, une alerte non authentifiée est rejetée ; l'analyse technique est lue | tests |
| CA-8 | l'humain relie son wallet Phantom | le bot signe avec le compte Phantom choisi (Solana, et EVM/Polygon pour Polymarket) sans jamais journaliser ni committer la clé ; adresse affichée par `brotrading wallet show` | tests + vérification humaine |
| CA-9 | `FIRECRAWL_URL` est configurée | `brotrading doctor` sonde Firecrawl et le port `ResearchProvider` est disponible aux stratégies ; sans URL, le bot tourne sans lui | tests contre doublure |
| CA-10 | une stratégie dépasse une limite de risque, ou le kill switch est actif | l'ordre est refusé avant tout appel au marché, et le refus est journalisé ; le mode live exige un double consentement explicite | tests |
| CA-11 | on lit la doc | une matrice dit, par plateforme, le mode d'interaction retenu (API, CLI, MCP) et pourquoi | gate G3 + doc |
| CA-12 | on lit le dossier | les bases open source candidates sont auditées, comparées sur critères écrits, la meilleure choisie avec preuves | gate G1 |

### Périmètre provisoire (gelé à G1)

- **Dans** : CA-1 à CA-12.
- **Hors** : client Firecrawl complet ; interface web ; déploiement serveur ; garantie de rentabilité ; trading sur des marchés non nommés.
- **Remis à plus tard** : stratégie pilotée par LLM (déclencheur : client Firecrawl de phase 2) ; serveur MCP exposant le bot (déclencheur : demande de l'humain).
- **Autorisations distantes** : push de la branche `claude/loving-einstein-ag5cc1`, imposé par la machine. Aucune autre.

### Tolérances

| Dimension | Cible | Tolérance |
|---|---|---|
| Temps | 6 à 9 lots | ± 3 lots |
| Coût | 0 dépense externe | aucune |
| Périmètre | liste « Dans » | retrait possible du « souhaitable » ; aucun ajout |
| Qualité | vérification verte, aucune régression | aucune |
| Risque | aucun risque H sans réponse | aucune |

### Matrice de délégation

| Classe de décision | Décide | Non négociable |
|---|---|---|
| Réversible, dans les tolérances | agent (registre) | aucun ordre réel ; aucune clé dans le dépôt ; licences compatibles |
| Contrat qui devient irréversible au premier usage réel (format de config, stockage des clés) | agent, en tête du rapport | idem |
| Cas a à f | humain (ping) | — |
| Premier passage en live, dépôt de fonds, comptes Kalshi et Polymarket | humain (`GESTES_PROD.md`) | — |

## Synthèse (réécrite à chaque gate)

| Phase / lot | État | Preuve |
|---|---|---|
| P0 | G0 OK | §Lancement, `PROFIL_PROJET.md` |
| P1 | G1 OK : base NautilusTrader v2 rc10 (D-004) | `AUDIT_FONDATION.md` |
| P2 | G2 OK : 8 fiches, 70 faits | `RECHERCHE.md` |
| P3 | G3 OK : planning v1, 19 items, 8 lots | `docs/PLANNING.md`, `FEATURES.json` |
| P4 | G4 OK : plan gelé v2 (23 objections répondues, D-012 à D-015) | `docs/PLANNING.md` v2, `REGISTRE.md` O-001 à O-023 |
| P5 | G5 OK : harnais à 3 niveaux, oracles des lots 0 à 2 gelés (D-016), 9 contrats de lot | `scripts/verify.py`, `FEATURES.json` `oracles`, `lots/LOT-0..8.md` |
| P6 | en cours | — |

## Constats et améliorations relevés en route

1. Le `.gitignore` initial est celui de .NET (`.gitignore:1-5`) alors que le projet sera en Python : il sera complété, pas remplacé (les entrées .NET ne gênent pas).

## Entrées

| Quand (UTC · Zurich) | Phase | Type | Action | Résultat et preuve |
|---|---|---|---|---|
| 2026-12-02 22:06Z · 23:06 | P0 | LANCEMENT | brief reçu, dossier créé | `/home/user/BroTrading/.ahhh/chantiers/brotrading` |
| 2026-12-02 22:07Z · 23:07 | P0 | ACTION | sonde réseau : api.github.com 200, pypi 200, npm 200 ; api.jup.ag, clob.polymarket.com, gamma-api.polymarket.com, api.elections.kalshi.com, demo-api.kalshi.co, scanner.tradingview.com, api.mainnet-beta.solana.com, docs.* → refus du proxy | `curl -sS https://api.jup.ag/swap/v1/quote` → `CONNECT tunnel failed, response 403` ; `git ls-remote https://github.com/hummingbot/hummingbot HEAD` → `3351adad…` |
| 2026-12-02 22:07Z · 23:07 | P0 | ACTION | outils : Python 3.13.18, uv 0.11.32, node v22.23.5, docker 29.9.3, rustc 1.97.0, gh 2.89.0 | `<outil> --version` |
| 2026-12-02 22:12Z · 23:12 | P0 | GATE | `G0 : dépôt cible confirmé (pwd = /home/user/BroTrading) ; intention + périmètre provisoire écrits ; CA-1..12 avec mode de vérification ; variables rangées ; profil + sonde (PROFIL_PROJET.md) ; tier L (D-001) ; tolérances et matrice ; branche claude/loving-einstein-ag5cc1 (C-001), dossier et pointeur ; pings P0 : aucun bloquant (R-004 info pour le rapport) → OK` | ce dossier |
| 2026-12-02 22:12Z · 23:12 | P0 | HANDOFF | handoff v0 (P1) | `HANDOFF.md` |
| 2026-12-02 22:16Z · 23:16 | P1 | ÉCART | une commande composée (extraction + test amont) refusée par le classifieur du mode auto (« Undermining Oversight ») ; non contournée : refaite en étapes simples et lisibles, sans `rm -rf` ni redirection d'erreurs | sortie de l'outil |
| 2026-12-02 22:18Z · 23:18 | P1 | ACTION | spike Nautilus 2.0.0rc10 : nœud live + adaptateur Python gabarit hors réseau → quote, submitted, filled | `AUDIT_FONDATION.md` §4 |
| 2026-12-02 22:19Z · 23:19 | P1 | CONSTAT | `py-clob-client` (Polymarket) archivé et « no longer functional » ; remplacé par `polymarket-client` | `py-clob-client/README.md:1-7` |
| 2026-12-02 22:25Z · 23:25 | P1 | DÉCISION | D-004 base NautilusTrader v2 rc10 ; D-005 gel du périmètre | `REGISTRE.md` |
| 2026-12-02 22:26Z · 23:26 | P1 | GATE | `G1 : grille §7 répondue (AUDIT_FONDATION.md) ; incertitudes H-002..H-007 sous budget, aucune sous veto non traitée (intégrité des ordres → H-007 testée en P6 ; secrets → R-002) ; baseline voisins = spike rc10 OK ; périmètre gelé D-005 → OK` | `AUDIT_FONDATION.md` |
| 2026-12-02 22:29Z · 23:29 | P1 | BLOCAGE | push refusé (403, aucun accès GitHub de Claude au dépôt) ; ping D-006 ; bloqué : livraison par push seulement ; en attendant : P2 à P6 en local, bundle git en filet | `git push` → `remote: Claude doesn't have GitHub access to TheDiRocco/BroTrading` |
| 2026-12-02 22:45Z · 23:45 | P2 | CONSTAT | docs des plateformes injoignables (DNS) ; sources primaires lues dans leurs dépôts GitHub (jup-ag/docs, nautilus rc10, firecrawl) | `RECHERCHE.md` en-tête |
| 2026-12-02 22:50Z · 23:50 | P2 | ACTION | spike mode papier : SandboxExecutionClient + données Python maison → fill 1.12349, frais 1.12 USD ; minuteries en `timedelta` | `.ahhh/run/tmp/rc10/spike_sandbox.py` |
| 2026-12-02 22:52Z · 23:52 | P2 | DÉCISION | D-007 wallet par clé exportée ; D-008 papier = Sandbox ; D-009 Jupiter Swap V2 | `REGISTRE.md` |
| 2026-12-02 22:53Z · 23:53 | P2 | GATE | `G2 : 8 fiches (Jupiter Swap, Jupiter Prediction, Polymarket, Kalshi, TradingView, Phantom, Firecrawl, géo) ; décisions structurantes D-004, D-007..D-009 sur N0-N3 (spikes, specs OpenAPI officielles, docs rc10, code Firecrawl) ; TradingView et Phantom en D/C (pages injoignables) → faits non porteurs de code critique, reconfirmation V2 en P7 ; critères d'arrêt notés → OK` | `RECHERCHE.md` |
| 2026-12-02 22:22Z · 23:22 | P3 | ACTION | roues Windows vérifiées sur PyPI : `nautilus_trader-2.0.0rc10-cp313-cp313-win_amd64.whl`, `solders-0.29.0-cp310-abi3-win_amd64.whl` | `curl https://pypi.org/pypi/nautilus-trader/2.0.0rc10/json` |
| 2026-12-02 22:25Z · 23:25 | P3 | GATE | `G3 : CA-1..CA-11 reliés à 19 items (FEATURES.json _couverture), CA-12 à G1 ; chaque item a sa commande de vérification ; 8 lots ordonnés par dépendances puis risque (socle, cœur, exécution signée Jupiter avant le reste) ; section mise en production (PLANNING §14) → OK` | `docs/PLANNING.md`, `FEATURES.json` |
| 2026-12-02 22:25Z · 23:25 | P3 | ÉCART | les heures des entrées marquées 22:26Z à 22:53Z (G1 à G2) ont été estimées, pas lues à l'horloge : `date -u` donne 22:25Z à G3. L'ordre des entrées est juste, leurs heures non ; elles restent telles quelles (journal en ajout seul). Désormais chaque entrée prend l'heure de `date -u`. | `date -u +%Y-%m-%dT%H:%MZ` → `2026-12-02T22:25Z` |
| 2026-12-02 22:30Z · 23:30 | P4 | BLOCAGE | push refusé à nouveau (403) ; `add_repo` (accès push) refusé par le classifieur du mode auto, non contourné ; bundle git régénéré (`cfe211e`) et envoyé à l'humain ; D-006 reste en attente | `git push` → `remote: Claude doesn't have GitHub access to TheDiRocco/BroTrading` |
| 2026-12-02 22:33Z · 23:33 | P4 | ACTION | pré-mortem isolé reçu : 10 causes + V1 à V10 outillées ; recontrôlé V9, V10 (spec), V7 (SDK Polymarket), absence de réglage d'état de trading rc10 | `REGISTRE.md` O-001 à O-011 |
| 2026-12-02 22:38Z · 23:38 | P4 | ACTION | relecteur indépendant reçu : 1 bloquant, 10 majeurs, 12 mineurs ; B1 recontrôlé dans `kalshi.md:649-656` ; `LiveRiskEngineConfig` + `with_risk_engine_config` vérifiés | `REGISTRE.md` O-012 à O-023 |
| 2026-12-02 22:47Z · 23:47 | P4 | DÉCISION | D-012 Kalshi par adaptateur BroTrading (98 contre 62 et 54) ; D-004 rejugée et maintenue (91 contre 71) ; D-013 plan v2 ; D-014 preuve live CA-4 par sonde ; D-015 serveur webhook stdlib | `REGISTRE.md`, `AUDIT_FONDATION.md` §9 |
| 2026-12-02 22:51Z · 23:51 | P4 | ACTION | checklist des modes d'échec (MAST) : spec respectée (`FEATURES.json` _couverture : CA-1 à CA-12) ; pas de boucle (push retenté à chaque gate, bloqué par D-006, pas une boucle) ; état non perdu (handoff réécrit à cette gate, relu seul) ; questions humaines posées (D-006) ou rangées en GESTES_PROD (polymarket setup, sondes) ; vérifications réelles (spikes, recontrôles ci-dessus) ; décisions appliquées au plan (D-012 à D-015 dans PLANNING v2) ; aucune victoire déclarée (0 item passing) ; aucun test encore écrit | ce journal |
| 2026-12-02 22:51Z · 23:51 | P4 | GATE | `G4 : aucune question « avant le code » ouverte (PLANNING §18) ; D-006 en attente humain, aucun lot n'en dépend (seule la livraison par push) ; 23 objections toutes répondues (accommodées, en partie avec raison, ou non accommodées avec raison) ; pré-mortem traité ; risques H : R-001 → I1, I3, IT-03, IT-05 ; R-002 → I2, IT-02, scan de secrets ; plan gelé v2 → OK` | `docs/PLANNING.md` v2, `FEATURES.json` v2 |
| 2026-12-02 22:51Z · 23:51 | P4 | DÉCISION | plan gelé v2 | `docs/PLANNING.md` |
| 2026-12-02 22:51Z · 23:51 | P4 | HANDOFF | handoff réécrit (P5, G4 passée) | `HANDOFF.md` |
| 2026-12-02 22:53Z · 23:53 | P5 | ACTION | T0 sur `67de783` : green field, aucun code, aucune suite de tests (fichiers suivis hors dossier : `.gitignore`, `README.md`, `docs/PLANNING.md`) ; référence de non-régression = 0 test, 0 échec | `git ls-files` |
| 2026-12-02 23:05Z · 00:05 | P5 | ACTION | filet du lot 0 posé avant le code : `pyproject.toml` (10 dépendances épinglées, carence D-011), `uv.lock` (61 paquets), `scripts/verify.py` (`--fast`, `--full`, `--e2e`, `--item`, contrôle des oracles gelés), `scripts/secret_scan.py` | `uv lock --check` → rc 0 |
| 2026-12-02 23:05Z · 00:05 | P5 | ACTION | oracles des lots 0 à 2 écrits et rouges, chacun lancé seul : IT-00 2 échecs et 4 passés (les 4 passés sont les contrôles du socle déjà posé, et `--version` manque) ; IT-01 10 échecs ; IT-02 8 ; IT-03 1 erreur de collecte (`brotrading.modes` absent) ; IT-04 7 ; IT-05 22 échecs et 6 erreurs ; IT-06 3 ; IT-18 3 | `uv run pytest tests/acceptance/test_itNN_*.py -q` |
| 2026-12-02 23:05Z · 00:05 | P5 | DÉCISION | D-016 gel des oracles lot par lot ; D-017 contrat visible des lots 1 et 2 (variables, fichiers, BroStrategy, codes de refus, marqueurs du journal, FAKE) | `REGISTRE.md` |
| 2026-12-02 23:05Z · 00:05 | P5 | ACTION | empreintes gelées : `tests/conftest.py` et 8 oracles (sha256 dans `FEATURES.json` `oracles`) ; `verify.py --full` : 6 verts (lock, lint, compileall, scan de secrets, oracles gelés, unitaires), 21 rouges attendus, 0 échec, 0 suspect → VERT | `.ahhh/run/verify/20261202T230347Z-full.log` |
| 2026-12-02 23:05Z · 00:05 | P5 | GATE | `G5 : la vérification discrimine (21 items failing, tous rouges, aucun SUSPECT) ; T0 = 0 test sur 67de783 ; contrats LOT-0 à LOT-8 (items, critères, commandes de preuve, hors périmètre) ; oracles des lots 3 à 8 gelés au début de leur lot (D-016) → OK` | `lots/`, `FEATURES.json` |
| 2026-12-02 23:05Z · 00:05 | P5 | HANDOFF | handoff réécrit (P6, lot 0) | `HANDOFF.md` |
| 2026-12-02 23:06Z · 00:06 | P5 | ÉCART | le scan des fichiers indexés a trouvé un en-tête PEM littéral dans l'oracle IT-00, gelé mais pas encore committé ; corrigé par D-018 (chaîne construite à l'exécution, assertions inchangées), sha256 recalculé, diff remis au relecteur du lot 0 | `secret_scan` → 1 constat, puis 0 ; `verify --full` → VERT |
| 2026-12-02 23:13Z · 00:13 | P6 | ACTION | lot 0 : `cli.py` (`--version`), `__main__.py`, `.github/workflows/ci.yml` (checkout v7.0.1 `3d3c42e`, setup-uv v10.3.3 `68559e9` du 2026-10-28 : la v10.4.1 du 2026-12-01 viole la carence de 14 jours) ; IT-00 et IT-18 passing ; relecteur indépendant lancé | `verify.py --item IT-00` et `--item IT-18` → VERT ; commits `158b7af`, `7483c7d` |
| 2026-12-02 23:13Z · 00:13 | P6 | ÉCART | lot 1 : le registre des stratégies, le squelette `BroStrategy` et les `Params` des stratégies intégrées sont livrés au lot 1 (prévus au lot 2), car l'oracle IT-01 valide les paramètres de stratégie dans `config check` | `tests/acceptance/test_it01_config.py` (`test_strategy_params_are_validated_strictly`) |
| 2026-12-02 23:13Z · 00:13 | P6 | ÉCART | commit `f9c6da7` (IT-02) fait alors que le scan des fichiers indexés rendait 4 constats : le `| grep` masquait son code retour. Constats = faux positifs (noms de secrets `polymarket_api_key`…, pas des valeurs), marqués `secret-scan: allow` au commit suivant ; dépôt rescanné : 0 constat. Désormais `set -o pipefail` dans toute chaîne qui contient le scan | `secret_scan` → 57 fichiers, 0 constat ; `verify --full` → VERT (11 verts, 16 rouges attendus) |
| 2026-12-02 23:13Z · 00:13 | P6 | ACTION | lot 1 : IT-01 (10 tests), IT-02 (8), IT-03 (11) passing ; essai manuel de la CLI (init, config check, strategies list, wallet show, kill --flatten, unkill, config invalide → rc 2 et message en français) | commits `8253df8`, `f9c6da7`, `762e887` |
| 2026-12-02 23:19Z · 00:19 | P6 | ACTION | relecture indépendante du lot 0 reçue (« non conforme » à `7483c7d`) : B1 CRLF sous Windows, M1 e2e de la CI, M2 oracle IT-18 trop faible, M3 trous du scan de secrets, 7 mineurs ; tout est trié (O-024 à O-034, D-019) ; correctifs appliqués ; mutant du relecteur rejoué : 2 échecs sur l'oracle renforcé | `verify --full` → VERT (11 verts, 16 rouges attendus, 0 suspect) |
| 2026-12-02 23:31Z · 00:31 | P6 | ACTION | lot 2 : `verdict.py`, `rules.py`, `risk.py` (RiskGuard, DailyPnl), `logs.py`, `signals/hub.py`, `venues/` (FAKE hors ligne, exclusion motivée des plateformes réelles), `node.py`, `BroStrategy` complète (crochets encadrés par `__init_subclass__`, `submit_order` gardé, kill switch lu chaque seconde, 3 erreurs = kill), comportements des stratégies intégrées | essai `brotrading run --duration 6` : ordre simulé, rempli, arrêt propre |
| 2026-12-02 23:34Z · 00:34 | P6 | ACTION | lot 2 : IT-04 (7 tests), IT-05 (28), IT-06 (3) verts du premier coup ; 3 mutants de `base.py` tués (garde contournée : 3 échecs ; kill jamais lu : 1 ; erreurs non comptées : 1) ; scénarios lus à la main (annulation, liquidation, refus après kill, plafond du moteur) | `.ahhh/run/verify/20261202T2333*-item-IT-0[456].log`, commits `f6dfd51`, `fa9c5dc`, `25020ad` |
| 2026-12-02 23:34Z · 00:34 | P6 | ACTION | relecture indépendante du lot 1 reçue (« conforme avec réserves ») : 0 bloquant, 5 majeurs (secrets acceptés par la config, clé réaffichée par des erreurs, faux positif condition_id, oracles lâches, doublons de stratégie), 10 mineurs | `REGISTRE.md` O-035 à O-049 |
| 2026-12-02 23:40Z · 00:40 | P6 | DÉCISION | D-020 : nouveau fichier d'oracles `test_d020_renfort_lot1.py` (22 tests, gelé), aucun test existant touché ; rouge sur le code d'avant (14 échecs), vert après, 11 mutants tués | `.ahhh/run/tmp/d020/`, `.ahhh/run/tmp/d020m/` |
| 2026-12-02 23:42Z · 00:42 | P6 | ACTION | correctifs du lot 1 : `redact.py` aligné sur le scan, erreurs masquées et en français, verrou par wallet en live, `LockError`, registre (doublons, `sys.exit`, import relatif), `wallet` et variable d'environnement ; `verify --full` : 14 verts, 13 rouges attendus, 0 échec, 0 suspect → VERT ; `--e2e` VERT | `.ahhh/run/verify/20261202T234206Z-full.log`, `20261202T234218Z-e2e.log` |
| 2026-12-02 23:43Z · 00:43 | P6 | HANDOFF | handoff réécrit (fin du lot 2, relecteur du lot 2 en cours, prochaine action : pré-mortem puis oracles du lot 3) | `HANDOFF.md` |
| 2026-12-02 23:56Z · 00:56 | P6 | DÉCISION | D-021 : point d'injection `brotrading.net.TRANSPORT`, schéma `venues.jupiter` (paires, jetons, débit, RPC), papier sans clé, live avec le wallet seul | `REGISTRE.md` D-021 |
| 2026-12-02 23:56Z · 00:56 | P6 | ACTION | lot 3 : pré-mortem (O-050 à O-060), doublure Jupiter + RPC Solana (auto-contrôle : signature à l'index 1 acceptée, mauvais signataire refusé), oracles IT-07 (11 tests) et IT-08 (10 tests) rouges (21 échecs), puis gelés | `FEATURES.json` oracles ; `.ahhh/run/tmp/lot3/selfcheck_double.py` |
| 2026-12-03 00:11Z · 01:11 | P6 | ACTION | relecture indépendante du lot 2 reçue : « non conforme », 2 bloquants (B1 vente limite sous-évaluée ; B2 réduction qui ignore les ordres en vol), 5 majeurs (kill + flatten ignoré au 2e kill, crochet de mixin hors cadre, positions non gardées, `reduce_only` cru, 6 mutants survivants), 10 mineurs ; D-020 : 4 mutants tués, 5 survivants. Triage O-061 à O-076, correctifs avant la relecture du lot 3 | scratchpad `review-lot2/` (scripts du relecteur) |
| 2026-12-03 00:11Z · 01:11 | P6 | ACTION | lot 3 : `venues/jupiter/` (http, instruments, data, rpc, execution, factories), `net.py`, `markets.py`, `secret set/list/forget`, `balances()` ; IT-07 11/11 et IT-08 10/10 verts ; 2 pièges Nautilus trouvés en route : devises SOL/USDC à 8 décimales (réenregistrées à 9 et 6) et achat en monnaie de cotation resté « partiellement rempli » (mise à jour de la quantité avant le fill) | `uv run pytest tests/acceptance/test_it07_jupiter_data.py tests/acceptance/test_it08_jupiter_exec.py` |
| 2026-12-03 00:37Z · 01:37 | P6 | DÉCISION | D-022 : oracles de renfort du lot 2 (31 cas) écrits, 20 rouges sur l'ancien code, gelés ; lot 3 committé (8446da4, 7753461), push toujours refusé (403, D-006) | `REGISTRE.md` D-022 ; `.ahhh/run/tmp/d022/rouge_avant.txt` |
| 2026-12-03 00:55Z · 01:55 | P6 | PREUVE | correctifs O-061 à O-076 (règles finies et positives, valeur d'une vente au bid, réduction nette des ordres en vol, kill + liquidation par tranches, crochets encadrés par table, positions gardées en live, journaux masqués à la racine, SIGTERM/SIGBREAK, `--duration` fini, erreurs disque, verrou par wallet, comptes CASH) : D-022 31/31 vert ; suite complète 150 passés en 5 min 30 ; IT-04, IT-05, IT-06 VERT | `uv run pytest tests/ -q` → `150 passed in 330.13s` ; `.ahhh/run/verify/20261203T005037Z-item-IT-04.log`, `…005231Z-item-IT-05.log`, `…005418Z-item-IT-06.log` |
| 2026-12-03 01:00Z · 02:00 | P6 | DÉCISION | D-023 : contrat de l'adaptateur Jupiter Prediction (config `markets`, cotations `pricing` + carnet, papier au comptant en USDC, live : `/orders` → contrôles → signature → `/execute` → statut → `/history`, vente partielle ou `DELETE /positions`) ; pré-mortem O-077 à O-090 (O-088 et O-090 non accommodées localement) ; contrôle de prix par le plafond de l'ordre (`maxBuyPriceUsd` / `minSellPriceUsd`), la spec ne disant pas si `orderCostUsd` inclut les frais | `REGISTRE.md` D-023, pré-mortem du lot 4 |
| 2026-12-03 01:09Z · 02:09 | P6 | REPRISE | conteneur redémarré pendant la vérification des oracles ; arbre intact (`git status`) ; les deux relecteurs (lot 3, correctifs du lot 2) relancés depuis leur transcription | `git status --short` |
| 2026-12-03 01:09Z · 02:09 | P6 | ACTION | lot 4 : doublure Jupiter Prediction + RPC (auto-contrôle : achat 6 USD estimé 9 138 461, rempli 9 110 429 à 0,652 ; vente partielle ; `DELETE` du reste ; signature, message et contexte vérifiés), oracles IT-09 (13 cas) et IT-10 (19 cas) : 31 rouges sur 32, puis gelés (sha256 dans `FEATURES.json`). Le cas vert (`fill_timeout_secs: 0` refusé) passe aujourd'hui parce que la clé est inconnue ; il reste discriminant une fois la clé ajoutée | `.ahhh/run/tmp/lot4/rouge_avant.txt` (`31 failed, 1 passed`) ; `.ahhh/run/tmp/lot4/selfcheck_double.py` |
| 2026-12-03 01:47Z · 02:47 | P6 | PREUVE | lot 4 : adaptateur `venues/jupiter_predict/` (http, instruments, data, execution, factories), config `venues.jupiter_predict`, règles JUPPRED (achat en USD seulement), `markets jupiter-predict` ; IT-09 12/12 et IT-10 20/20 verts (correction de l'entrée de 01:09Z : 12 et 20 cas, pas 13 et 19) ; `verify --full` VERT : 18 verts, 9 rouges attendus, 0 échec, 0 suspect | `.ahhh/run/verify/20261203T014741Z-full.log` ; `scratchpad/lot4/it10_run2.txt` (20 passed in 395.52s) |
| 2026-12-03 01:47Z · 02:47 | P6 | DÉCISION | D-024 : relectures du lot 3 (non conforme, 3 bloquants) et des correctifs du lot 2 (conforme avec réserves, 5 majeurs) triées en O-091 à O-108 ; renfort en deux fichiers d'oracles gelés avant les correctifs ; volet stratégies/risque confié à un agent parallèle (fichiers disjoints, sans commit), volet Jupiter/JUPPRED mené ici ; les doublures hostiles sont des sous-classes dans deux nouveaux fichiers de fixtures (`jupiter_hostile.py`, `jupiter_predict_hostile.py`), les doublures gelées ne changent pas | `REGISTRE.md` D-024 |
| 2026-12-03 01:52Z · 02:52 | P6 | COMMIT | lot 4 committé localement ; push refusé (403, accès GitHub de l'organisation, D-006 toujours ouvert) | `2bfa908` |
| 2026-12-03 01:52Z · 02:52 | P6 | PREUVE | D-024 lot 3, preuve rouge sur le code d'avant correctifs : 28 rouges (défauts visés), 13 verts (gardes contre les mutants M01-M05, M08-M11, M17 de la relecture, et cas témoins : achat refusé sous kill, RPC en panne, transaction légitime signée) | `.ahhh/run/tmp/d024/rouge_avant_lot3.txt` (28 failed, 13 passed in 549.35s) |
| 2026-12-03 01:52Z · 02:52 | P6 | ACTION | oracles et doublures du lot 3 mis au style (ruff format, f-strings au lieu de `%` ; aucun changement de sens), empreintes candidates notées avant tout correctif ; correctifs appliqués (`apply_lot3.py`) : exécution Jupiter et JUPPRED réécrites (un ordre à la fois, trace `inflight/`, inspection de la transaction, issue inconnue après tout envoi ambigu), `wait_hint` (x-ratelimit-reset), config (`extra_programs`, jetons qui masquent une devise ou réutilisent un mint), `markets` (jeton vérifié d'abord) | `.ahhh/run/tmp/d024/sha_candidat_lot3.txt` |
| 2026-12-03 02:10Z · 03:10 | P6 | PREUVE | D-024 lot 3 contre les correctifs : 40/41 ; le cas « un seul swap en vol » révèle O-109 (Nautilus attend `_submit_order` : 13 achats pour 4 swaps, 11 swaps partis après l'arrêt). Correctif : swap et ordre JUPPRED dans leur propre tâche ; les deux cas en échec repassent (2 passed) | `.ahhh/run/tmp/d024/vert_lot3_run1.txt` ; REGISTRE O-109 |
| 2026-12-03 02:10Z · 03:10 | P6 | PREUVE | 18 mutants du code corrigé (M01-M05, M08-M11, M17 de la relecture ; N1-N8 nouveaux : inspection, garde « un à la fois », trace, ventes sous kill, x-ratelimit-reset, échec on-chain, inspection JUPPRED, attente dans `_submit_order`) : 18 tués, chacun par son assertion | `scratchpad/d024_lot3/mut_post.txt` |
| 2026-12-03 02:10Z · 03:10 | P6 | PREUVE | volet lot 2 (agent parallèle) : oracles gelés (`ffea6f9d…`), 16 rouges sur `30871c8`, 27/27 verts après correctifs, 13 mutants tués, non-régression D-022, IT-03 à IT-06, D-020 : 102 passed ; diff relu ici (logs, base, risk, node, stratégies intégrées), rien de bloquant | `scratchpad/d024_lot2/RAPPORT.md` |
| 2026-12-03 02:10Z · 03:10 | P6 | DÉCISION | D-025 : marque `secret-scan: allow` sur la clé factice de l'oracle lot 3 (commentaire seul) ; gel des deux fichiers D-024 et des doublures hostiles dans FEATURES, rattachés à IT-04 à IT-08 et IT-10 | REGISTRE D-024 (exécution), D-025 |
| 2026-12-03 02:12Z · 03:12 | P6 | ACTION | `verify --full` lancé sur `089ed04` ; relecteur indépendant neuf lancé sur `30871c8..089ed04` (lot 4, D-024, diff isolé de D-025) ; HANDOFF réécrit (fin du lot 4 et de D-024), pointeur mis à jour | HANDOFF.md |
| 2026-12-03 02:28Z · 03:28 | P6 | DÉCISION | D-026 : contrat de l'adaptateur Kalshi (deux instruments OUI/NON par ticker, position longue seulement, `take` en IOC, hôtes par mode, résolution d'un envoi ambigu par `client_order_id`) ; pré-mortem du lot 5 O-110 à O-121, parades rattachées aux oracles IT-12 et IT-20 | REGISTRE D-026, O-110 à O-121 ; `scratchpad/lot5/API_KALSHI.md` |
| 2026-12-03 02:41Z · 03:41 | P6 | PREUVE | `verify --full` sur `089ed04` : 17 verts, 9 rouges attendus, 1 échec (IT-09, `test_429_retry_after_is_honoured_without_burst` : écart de 4 ms entre deux requêtes notées par la doublure, sous la charge du relecteur lancé en parallèle). Rejoué seul : 3/3 verts, puis `verify --item IT-09` vert (2 verts). Le limiteur pose déjà `_next` sur l'heure réelle sous verrou : l'écart mesuré à la doublure inclut la latence de la boucle. O-122 | `.ahhh/run/verify/20261203T023957Z-full.log`, `.ahhh/run/verify/20261203T024128Z-item-IT-09.log` |
| 2026-12-03 02:41Z · 03:41 | P6 | ACTION | Lot 5 : doublure `tests/fixtures/kalshi/kalshi_double.py` (vérifie chaque signature par la clé publique, valide les corps V2, carnet, fills, annulation) et oracles `test_it12_kalshi_data.py` (17 cas) et `test_it20_kalshi_exec.py` (29 cas) écrits ; passage en rouge lancé | `scratchpad/lot5/rouge.txt` |
| 2026-12-03 02:44Z · 03:44 | P6 | PREUVE | Oracles du lot 5 vus rouges avant tout code : 43 échecs, 3 passés sur 46 (les 3 verts : refus de config `environment`, `poll_secs`, `max_requests_per_sec`, déjà assurés par la config stricte). Après deux corrections d'assertions (dates relatives à l'heure du test, fills par ordre après le premier envoi) : `verify --item IT-12` 3 passés / 19 échecs, `--item IT-20` 0 / 24 | `scratchpad/lot5/rouge.txt` ; `.ahhh/run/verify/20261203T024346Z-item-IT-12.log`, `20261203T024357Z-item-IT-20.log` |
| 2026-12-03 02:44Z · 03:44 | P6 | DÉCISION | Gel D-016 : `test_it12_kalshi_data.py` (9ede517d…), `test_it20_kalshi_exec.py` (889ae2e8…), doublure `kalshi_double.py` (5712d281…) dans FEATURES ; descriptions d'IT-12 et IT-20 alignées sur D-026 | FEATURES.json |
| 2026-12-03 02:44Z · 03:44 | P6 | ERREUR | Commit `33709dc` passé malgré un constat du scan de secrets (enchaînement `;` au lieu de `&&`) : PEM factice illisible dans l'oracle IT-12. Corrigé avant toute suite : PEM déplacé dans une constante marquée `secret-scan: allow` (même valeur, assertions inchangées), empreinte recalculée (a0a81b67…), commit amendé (local, jamais poussé). Scan complet : 99 fichiers, 0 constat. Règle : scan puis commit liés par `&&` | FEATURES.json |
| 2026-12-03 02:45Z · 03:45 | P6 | PREUVE | Relecteur indépendant du lot 4 et de D-024 : conforme avec réserves ; M1 (liquidation abandonnée sur ses rejets « occupé », rejoué sur le nœud : 0,1365 SOL laissés), M2 (JUPPRED rejette net après `/execute` `Failed`/4xx ; exigé par IT-10 gelé), M3 (frais de priorité et virements Token non bornés) ; 12 mineurs ; 11 mutants survivants sur 24 ; D-025 conforme | `scratchpad/review_lot4.md` |
| 2026-12-03 02:45Z · 03:45 | P6 | DÉCISION | D-027 : tout est corrigé avant le lot 6, oracles d'abord ; IT-10 `[failed]`/`[400]` rouverts (D-024 fait foi) ; exécution par un agent en worktree, en parallèle du lot 5 (fichiers disjoints) | REGISTRE D-027 |
| 2026-12-03 03:03Z · 04:03 | P6 | ACTION | Lot 5, code Kalshi : `venues/kalshi/` (auth : signature RSA-PSS ou Ed25519, clé chiffrée, EC ou illisible refusée ; http : limiteur partagé, lectures avec reculs, envois uniques ; data : carnet → cotations OUI/NON, côté vide = aucune cotation ; execution : POST unique, résolution par `client_order_id`, suivi des fills dédoublonnés, annulation confirmée par relecture ; spec : papier en production sans clé, live sur `environment`). Config `markets`, `poll_secs`, `max_requests_per_sec`, `private_key_path` ; `markets kalshi` ; masque m4 dans `markets` ; règle « position longue seulement » (`OrderShape.held`, `held_opposite`) ; `take` en IOC (vente `reduce_only`), `limit(tif=…)` | `src/brotrading/venues/kalshi/` |
| 2026-12-03 03:03Z · 04:03 | P6 | PREUVE | IT-12 vert : 22/22 (`pytest tests/acceptance/test_it12_kalshi_data.py`, 20 cas nœud en 93 s, 2 cas `markets kalshi`) ; IT-20 en cours | sortie pytest |
| 2026-12-03 03:24Z · 04:24 | P6 | PREUVE | IT-12 + IT-20 verts : 46 passés en 598 s (`pytest test_it12_kalshi_data.py test_it20_kalshi_exec.py`), oracles gelés inchangés (empreintes a0a81b67…, 889ae2e8…, 5712d281… relues). Corrections en route : `cancel_order(ordre)` (Nautilus 2 n'accepte que l'identifiant), contrôles marché/grille avant `accepted`, ordres au repos lus une fois au démarrage, prix NON tiré du OUI s'il manque, message « exécuté en entier » | `scratchpad/lot5/vert1.txt` |
| 2026-12-03 03:24Z · 04:24 | P6 | DÉCISION | D-028 : précisions d'implémentation de Kalshi (dont l'écart assumé à D-026 : réconciliation par journal, pas par rapports Nautilus) | REGISTRE D-028 |
| 2026-12-03 03:34Z · 04:34 | P6 | ACTION | Preuves recopiées du scratchpad de session (temporaire) vers `preuves/` du dossier : rapports de relecture des lots 2 à 4, fiche API Kalshi, sorties rouge/vert/non-régression du lot 5, vérification du lot 4. Les chemins `scratchpad/…` déjà cités au journal ont leur copie sous `preuves/` | `preuves/` |
| 2026-12-03 03:49Z · 04:49 | P6 | PREUVE | Non-régression Jupiter : IT-07, IT-08, IT-09, IT-10 et renfort D-024 lot 3 : 94 passés en 1173 s ; IT-12 et IT-20 passent `passing` (46/46 sur dc24f17, régressions vertes : 156 + 94) | `preuves/lot5/regress2.txt`, FEATURES |
| 2026-12-03 03:49Z · 04:49 | P6 | ACTION | Relecteur indépendant du lot 5 lancé (agent neuf, artefacts seuls : D-026, D-028, oracles, code `85373e6..2273dfb`, mutants demandés) ; agent de lecture de l'API Polymarket (SDK `polymarket-client` 0.20.0, adaptateur Nautilus rc10) lancé pour le contrat du lot 6 | `scratchpad/lot5/brief_relecteur.md` |
| 2026-12-03 04:05Z · 05:05 | P6 | PREUVE | Essai Polymarket : le client de données Rust de Nautilus tourne contre un faux serveur local (Gamma keyset + WebSocket) ; instruments, cotations, limite acceptée puis annulée sur la Sandbox en pUSD. Sonde du SDK : séquence de `SecureClient.create` relevée (`/deployed`, `POST /auth/api-key`, repli `derive` sur 400, déploiement sans gaz qui exige une clé de relais) | `preuves/lot6/spike_pm.py`, `sdk_spike.py`, `API_POLYMARKET.md` |
| 2026-12-03 04:05Z · 05:05 | P6 | DÉCISION | D-029 : contrat Polymarket (client Rust en papier et live, LIMIT seulement et `take` en IOC, grille et minimum tirés de l'instrument, `POLYMARKET_*` retirées, `setup` confirmé sans déploiement ni approbation) ; pré-mortem O-123 à O-133 | REGISTRE D-029 |
| 2026-12-03 04:17Z · 05:17 | P6 | ORACLE | Lot 6 : oracles IT-11 (config, prérequis, câblage live, nœud live construit en sous-processus, papier contre faux serveur, forme d'ordre, masque, `markets polymarket`) et IT-19 (`polymarket setup` : confirmation, coffre, funder, approbations, aucun `/submit`) écrits sur la doublure vérifiée ; 32 rouges sur 34. Les 2 verts (`funder` et `signature_type` mal formés refusés) passent aujourd'hui parce que ces champs sont inconnus ; ils discriminent avec le test de la config valide. Gelés : sha256 dans FEATURES | preuves/lot6/rouge.txt ; FEATURES `oracles` |
| 2026-12-03 04:28Z · 05:28 | P6 | RETOUR | Agent D-027 terminé (rapport : oracle rouge sur 49ace89 39 échecs pour la raison visée et 20 gardes, vert 59/59 deux fois, non-régression 200 verts suite par suite, 41 mutants dont 38 tués puis 3 tués par le renfort M1) | preuves/d027/ (rouge.txt, vert_oracle*.log, nonreg.log, mutants.jsonl, m1_check.log) |
| 2026-12-03 04:28Z · 05:28 | P6 | FUSION | Branche worktree-agent-a3b7b0e3db0a86f90 fusionnée sans conflit (efec3f1) ; empreintes des oracles D-027 et d'IT-10 relues, conformes au rapport, inscrites dans FEATURES | git log efec3f1 ; sha256sum |
| 2026-12-03 04:28Z · 05:28 | P6 | DÉCISION | D-030 : cas IT-10 retirés et renfort M1 postérieur au correctif gardés, sous relecture isolée du seul diff des tests | REGISTRE D-030 |
| 2026-12-03 04:28Z · 05:28 | P6 | CONSTAT | `ruff check --no-cache` : 2 I001 préexistants dans des oracles gelés (it03, it07), masqués par le cache ; exemptés nommément dans pyproject.toml | ruff --no-cache : All checks passed |
| 2026-12-03 04:32Z · 05:32 | P6 | ACTION | Lot 6, code Polymarket (indexé, pas encore commité) : `venues/polymarket/` (spec : prérequis par mode, client de données Rust de Nautilus en papier et live, Sandbox pUSD avec `PolymarketFeeModel` au comptant, exécution live Nautilus aux champs explicites, variables `POLYMARKET_*` retirées avec WARN ; `setup` : confirmation « oui », `SecureClient.create`, coffre, extrait de config, approbations lues) ; config `instruments`/`signature_type`/`funder` ; règles Polymarket (LIMIT, bornes, grille exacte, minimum, achat immédiat ≥ 1 pUSD, position longue) ; `markets polymarket` (v2 `positionIds`, v1 `clobTokenIds`) ; masque : identifiants d'instrument laissés lisibles ; WARN d'instrument déclaré introuvable | `git diff --cached --stat` : 10 fichiers, +734 −24 |
| 2026-12-03 04:32Z · 05:32 | P6 | PREUVE | IT-11 + IT-19 : 34/34 sur l'arbre fusionné (D-027 compris) ; `ruff check --no-cache` propre ; `secret_scan --staged` : 10 fichiers, 0 constat. Non-régression complète en attente de la fin des mutants du relecteur du lot 5 (O-122) | sortie pytest (preuve rangée avec la non-régression) |
| 2026-12-03 04:32Z · 05:32 | P6 | DÉCISION | D-031 : implémentation de Polymarket (exécution live par le client Nautilus sans le « un à la fois » de D-024, prix exacts sur la grille, pUSD compté en USD, WARN générique d'instrument introuvable, identifiants d'instrument non masqués, confirmation lue hors terminal, clé L2 créée avant le contrôle de déploiement par le SDK) | REGISTRE D-031 |
