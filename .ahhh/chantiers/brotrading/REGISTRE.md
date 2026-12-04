# Registre du chantier brotrading

> Source unique des décisions (D), hypothèses (H), risques (R), contradictions (C) et objections (O). Identifiants monotones, jamais réutilisés.

## Index

| Id | Type | Titre | Statut | Date |
|---|---|---|---|---|
| C-001 | C | Branche `ahhh/<slug>` du skill contre branche de session imposée par la machine | résolue | 2026-12-02 |
| D-001 | D | Tier L | acceptée par délégation | 2026-12-02 |
| D-002 | D | Mode papier par défaut, live sur double consentement | acceptée par délégation | 2026-12-02 |
| D-003 | D | Pas de validation contre les vraies API depuis le conteneur ; doublures fidèles à la doc | acceptée par délégation | 2026-12-02 |
| H-001 | H | Fuseau de l'humain : Europe/Zurich | non vérifiée | 2026-12-02 |
| H-002 | H | Bot = moteur à stratégies enfichables (règles, puis LLM) | non vérifiée | 2026-12-02 |
| H-003 | H | TradingView = webhooks d'alertes + lecture TA non officielle | vérifiée (P2, sources C/D) | 2026-12-02 |
| H-004 | H | Firecrawl : port + adaptateur minimal maintenant, client complet en phase 2 | vérifiée (P2, code Firecrawl) | 2026-12-02 |
| H-005 | H | Phantom : clé d'un compte dédié exportée, ou signature manuelle | vérifiée → D-007 | 2026-12-02 |
| H-006 | H | Windows natif, Python ≥ 3.11, sans WSL | partiellement vérifiée (roues win_amd64) | 2026-12-02 |
| R-001 | R | Perte d'argent réel par un ordre non voulu | ouvert | 2026-12-02 |
| R-002 | R | Fuite d'une clé privée | ouvert | 2026-12-02 |
| R-003 | R | Écart entre doublures et API réelles | ouvert | 2026-12-02 |
| R-004 | R | Accès juridique aux plateformes selon le pays de l'humain | ouvert | 2026-12-02 |
| D-004 | D | Base : NautilusTrader v2 épinglé à 2.0.0rc10 | acceptée par délégation | 2026-12-02 |
| D-005 | D | Gel du périmètre (G1) | acceptée par délégation | 2026-12-02 |
| H-007 | H | Une soumission Jupiter échouée de façon ambiguë se relit par signature, sans resoumission | remplacée par H-007bis | 2026-12-02 |
| R-005 | R | API Python de Nautilus v2 mouvante (release candidate) | ouvert | 2026-12-02 |
| D-006 | D | Accès GitHub en écriture pour pousser la branche | close (push fait le 2026-12-03) | 2026-12-02 |
| D-007 | D | Wallet Phantom : clé exportée d'un compte dédié ; mode approbation remis à plus tard | acceptée par délégation | 2026-12-02 |
| D-008 | D | Mode papier = SandboxExecutionClient de Nautilus pour toutes les plateformes | acceptée par délégation | 2026-12-02 |
| D-009 | D | Jupiter : Swap V2 (/swap/v2/order + /execute) en httpx + solders, sans jup-python-sdk | acceptée par délégation | 2026-12-02 |
| H-008 | H | Une vente Jupiter Prediction ferme la position entière | invalidée (O-007) | 2026-12-02 |
| H-009 | H | Une sous-classe de `Strategy` porte ses paramètres et intercepte `submit_order` | vérifiée, portée réduite (voir reformulation) | 2026-12-02 |
| H-010 | H | Le Sandbox accepte un MARKET en quantité de quote | vérifiée (spike) | 2026-12-02 |
| D-010 | D | Contrat de configuration `brotrading.yaml` | acceptée par délégation | 2026-12-02 |
| D-011 | D | Politique de dépendances (lock, carence 14 j, roues binaires Windows) | acceptée par délégation | 2026-12-02 |
| O-001 | O | pré-mortem n°1 signature JupiterZ | accommodée | 2026-12-02 |
| O-002 | O | pré-mortem n°2 Polymarket/Kalshi onboarding et preuve | accommodée en partie | 2026-12-02 |
| O-003 | O | pré-mortem n°3 webhook et thread | accommodée | 2026-12-02 |
| O-004 | O | pré-mortem n°4 papier sans clé, plateforme défaillante | accommodée | 2026-12-02 |
| O-005 | O | pré-mortem n°5 exception de stratégie | accommodée | 2026-12-02 |
| O-006 | O | pré-mortem n°6 trous du RiskGuard | accommodée | 2026-12-02 |
| O-007 | O | pré-mortem n°7 contrat Jupiter Prediction | accommodée | 2026-12-02 |
| O-008 | O | pré-mortem n°8 divergence d état | accommodée en partie | 2026-12-02 |
| O-009 | O | pré-mortem n°9 UX Phantom, coffre Windows | accommodée en partie | 2026-12-02 |
| O-010 | O | pré-mortem n°10 Windows non exécuté | accommodée en partie | 2026-12-02 |
| O-011 | O | pré-mortem n°hors top 10 ExactIn, matrice | accommodée | 2026-12-02 |
| H-007bis | H | `/execute` ambigu résolu sans nouvel ordre | à prouver par test | 2026-12-02 |
| R-006 | R | Ordres au repos après fermeture brutale de la console | ouvert | 2026-12-02 |
| D-012 | D | Kalshi par adaptateur BroTrading en Python, nœud unique | acceptée par délégation | 2026-12-02 |
| D-013 | D | Révision du plan en v2 avant le gel | acceptée par délégation | 2026-12-02 |
| D-014 | D | Preuve live de CA-4 par sonde humaine | acceptée par délégation | 2026-12-02 |
| D-015 | D | Serveur webhook en bibliothèque standard + file | acceptée par délégation | 2026-12-02 |
| D-016 | D | Gel des oracles lot par lot (lots 0 à 2 en P5, lots 3 à 8 au début de leur lot) | acceptée par délégation | 2026-12-02 |
| D-017 | D | Contrat visible des lots 1 et 2 fixé par les oracles (CLI, journal, BroStrategy, FAKE) | acceptée par délégation | 2026-12-02 |
| D-018 | D | Correction de l'oracle IT-00 avant son premier commit (en-tête PEM littéral) | acceptée par délégation | 2026-12-02 |
| D-019 | D | Renforcement de l'oracle IT-18 (constat M2 du relecteur du lot 0) | acceptée par délégation | 2026-12-02 |
| O-024 à O-034 | O | Relecture indépendante du lot 0 : 1 bloquant, 3 majeurs, 7 mineurs | triées | 2026-12-02 |
| D-020 | D | Renfort des oracles du lot 1 et de IT-18 (nouveau fichier `test_d020_renfort_lot1.py`) | acceptée par délégation | 2026-12-02 |
| O-035 à O-049 | O | Relecture indépendante du lot 1 : 0 bloquant, 5 majeurs, 10 mineurs | triées | 2026-12-02 |
| D-021 | D | Lot 3 : point d'injection `brotrading.net.TRANSPORT`, schéma `venues.jupiter`, papier sans clé, live avec le wallet seul | acceptée par délégation | 2026-12-02 |
| O-050 à O-060 | O | Pré-mortem du lot 3 (Jupiter Swap) : 11 causes d'échec, toutes outillées sauf O-058 | accommodées (O-058 en part) | 2026-12-02 |
| O-061 à O-076 | O | Relecture indépendante du lot 2 : 2 bloquants, 5 majeurs, 10 mineurs, 5 survivants de D-020 | accommodées (O-061 en part pour les marchés binaires, lots 5-6 ; O-072 Windows non vérifié) | 2026-12-03 |
| D-022 | D | Renfort des oracles du lot 2 et des survivants de D-020 (`test_d022_renfort_lot2.py`), gelé avant le code | acceptée par délégation | 2026-12-03 |
| D-023 | D | Lot 4 : schéma `venues.jupiter_predict`, instruments BinaryOption `<marketId>-YES/NO.JUPPRED`, achat en USD, vente en contrats, suivi par statut et historique, aucune resoumission | acceptée par délégation | 2026-12-03 |
| O-077 à O-090 | O | Pré-mortem du lot 4 (Jupiter Prediction) : 14 causes d'échec | accommodées (O-088 et O-090 non accommodées localement) | 2026-12-03 |
| D-024 | D | Renfort des lots 2 et 3 : deux fichiers d'oracles gelés avant les correctifs, un ordre à la fois visible, statut inconnu après tout envoi, trace `inflight/`, ventes permises sous kill au comptant, inspection de la transaction | acceptée par délégation | 2026-12-03 |
| O-091 à O-108 | O | Relectures du lot 3 (3 bloquants, 4 majeurs, 11 mineurs, 10 survivants) et des correctifs du lot 2 (5 majeurs, 7 mineurs, 10 survivants) | à corriger (D-024) | 2026-12-03 |
| D-025 | D | Oracle gelé D-024 lot 3 : marque `secret-scan: allow` sur la clé factice de la doublure (commentaire seul, empreinte renouvelée) | acceptée par délégation | 2026-12-03 |
| O-109 | O | Nautilus 2.0 attend `_submit_order` avant la commande suivante : un swap attendu là laisse les ordres s'empiler puis partir après l'arrêt | corrigé (D-024, tâche propre par ordre) ; règle pour les lots 5 et 6 | 2026-12-03 |
| D-026 | D | Contrat de l'adaptateur Kalshi : deux instruments, position longue seulement, `take` en IOC, hôtes par mode, résolution par `client_order_id` | acceptée par délégation | 2026-12-03 |
| O-110 à O-121 | O | Pré-mortem du lot 5 (Kalshi) | parades dans D-026, oracles IT-12 et IT-20 | 2026-12-03 |
| O-122 | O | Écart de débit mesuré à la doublure sous charge (IT-09), non reproduit au repos | surveillé | 2026-12-03 |
| D-027 | D | Suites de la relecture du lot 4 : M1 liquidation, M2 `Failed` relu (IT-10 rouvert), M3 inspection, mineurs, oracles des mutants survivants | acceptée par délégation | 2026-12-03 |
| D-028 | D | Précisions d'implémentation de Kalshi (contrôles avant acceptation, réconciliation par journal, prix NON tiré du OUI, `cancel_order(ordre)`) | acceptée par délégation | 2026-12-03 |
| D-029 | D | Contrat de l'adaptateur Polymarket : client Rust de Nautilus en papier et en live, LIMIT seulement, grille et minimum de l'instrument, `setup` sans déploiement ni approbation | acceptée par délégation | 2026-12-03 |
| D-030 | D | Tests changés par D-027 : cas IT-10 `[failed]`/`[400]` retirés (remplacés par des cas plus exigeants), oracle M1 renforcé après le correctif ; relecture isolée du seul diff des tests | acceptée par délégation ; relecture isolée : aucun affaiblissement (suite O-134) | 2026-12-03 |
| D-031 | D | Implémentation de Polymarket : exécution par le client de Nautilus (sans le « un à la fois » de D-024), prix exacts sur la grille, pUSD compté en USD, WARN générique d'instrument introuvable, identifiants d'instrument non masqués | acceptée par délégation | 2026-12-03 |
| D-032 | D | Suites de la relecture du lot 5 (Kalshi) : issue ambiguë résolue sur 30 s puis statut inconnu, 409/404 résolus, liquidation tournante, positions Kalshi tenues par l'adaptateur, ordres GTC annulés à l'arrêt, oracles des mutants survivants | acceptée par délégation | 2026-12-03 |
| D-033 | D | Contrat du lot 7 (webhook TradingView, analyse technique, recherche Firecrawl, doctor, sondes), coupé en 7a (IT-13 à IT-15) et 7b (IT-16, après D-032) | acceptée par délégation | 2026-12-03 |
| D-034 | D | `tests/conftest.py` (gelé) : les sous-processus des fixtures `run_py` et `uv_cli` tournent sans `PYTHONUNBUFFERED`, pour qu'une ligne imprimée parte d'un bloc, sans être coupée par le journal Rust de Nautilus | acceptée par délégation ; relecture isolée : accepté, aucun affaiblissement | 2026-12-03 |
| D-035 | D | Précisions du contrat du lot 7b tranchées par l'oracle IT-16 : lectures publiques par plateforme, ordre des lignes, mode de la config, code 1 sur `deep`, petit montant, formes de sortie des sondes, garde Polymarket posée sur `secure.SyncTransport` à l'appel | acceptée par délégation | 2026-12-03 |
| D-036 | D | Suites de la relecture du lot 6 et O-134 : modify et listes d'ordres refusés, ordres ouverts annulés à l'arrêt, kill sur toute stratégie, prix plus fin que la grille refusé, achat Polymarket marchand ≥ 1 pUSD, setup arrêté sur clé de session et avertissant des variables, gardes frais et ventes en vol, expiration JUPPRED sur deux lectures au-delà de lastValidBlockHeight + 5 | acceptée par délégation ; oracles gelés, code après la fusion de D-032 | 2026-12-03 |
| D-037 | D | Suites de la relecture du lot 7a : webhook borné (16 connexions, délai total, 16 Kio d'en-têtes), port réutilisable sous POSIX et exclusif sous Windows, réponses JSON sans écho, alertes visant une stratégie sans name livrées, TA avec recul commun et un seul nouvel essai, recherche bornée et Firecrawl local sans proxy, secrets validés et masqués, coffre en panne sans plantage | acceptée par délégation ; oracles gelés | 2026-12-03 |
| D-038 | D | Suites de la relecture du lot 7b : question de probe kalshi hors de la boucle asyncio et Ctrl+C traité, --deep plafonné à 10 USD et en un essai, pairs vide sans trace, ordre post_only, création ambiguë retrouvée, marché absent de la démo, virgule décimale, has_secret par l'environnement, sorties masquées, garde httpx en plus | acceptée par délégation ; oracle gelé | 2026-12-03 |
| D-039 | D | Tests de D-032 : retrait des cas IT-20 `timeout_lost`/`500_lost` accepté (relecture isolée) ; oracle gelé faux `test_m1_signing_failure_is_rejected_at_once` corrigé par la version stricte du relecteur ; docstring d'IT-20 alignée sur D-032 | acceptée par délégation ; relecture isolée : acceptée avec réserves | 2026-12-03 |
| D-040 | D | Suites de l'audit final : prix miroir Kalshi en Decimal (régression de D-036 D), délai d'arrêt 90 s, clés YAML en double refusées, Ctrl+C aux invites, messages du kill alignés, une seule liste de dollars, stratégie suspendue muette, ordres en vol annulés à l'arrêt, code mort retiré ; renforts dans les vérifications, CI 150 min, geste Polymarket, limites documentées | acceptée par délégation ; oracle gelé avant le code | 2026-12-03 |
| D-041 | D | Arrêt papier : 1 s d'après-arrêt pour les accusés d'annulation ; banc de vérification (délai 1800 s, `UV_LOCKED`/`UV_FROZEN` hérités) | acceptée par délégation ; oracle gelé avant le code | 2026-12-03 |
| D-042 | D | CI Windows : `test_m8` (D-027) exigeait la synchronisation d'un dossier, que Windows ne fait pas ; test corrigé (relecture isolée), journal détaillé de CI en cas d'échec ; fusion dans `main` par la PR 1 et tag `v0.1.0` (demande de l'humain) | acceptée par délégation | 2026-12-04 |
| O-123 à O-133 | O | Pré-mortem du lot 6 (Polymarket) | accommodées (oracles IT-11, IT-19) | 2026-12-03 |
| O-012 | O | relecteur B1 Kalshi bypass | accommodée | 2026-12-02 |
| O-013 | O | relecteur M1 papier ≠ live | accommodée | 2026-12-02 |
| O-014 | O | relecteur M2 garde contournable | accommodée en partie | 2026-12-02 |
| O-015 | O | relecteur M3 vérifications non discriminantes | accommodée | 2026-12-02 |
| O-016 | O | relecteur M4 couverture CA-4 à CA-6 | accommodée | 2026-12-02 |
| O-017 | O | relecteur M5 papier sans signature | accommodée | 2026-12-02 |
| O-018 | O | relecteur M6 plan non mis à jour | accommodée | 2026-12-02 |
| O-019 | O | relecteur M7 double achat Prediction | accommodée | 2026-12-02 |
| O-020 | O | relecteur M8 TA bloquante | accommodée | 2026-12-02 |
| O-021 | O | relecteur M9 verrou d instance | accommodée | 2026-12-02 |
| O-022 | O | relecteur M10 audit à rejuger | accommodée | 2026-12-02 |
| O-023 | O | relecteur mineurs m1 à m12 | triés | 2026-12-02 |
| R-007 | R | API Kalshi V2 connue par le code Nautilus seulement | ouvert | 2026-12-02 |

---

## C — Contradictions

### C-001 · résolue
- **Énoncé A** : le skill impose la branche `ahhh/<slug>` et aucun push sans autorisation nommée (SKILL.md, règle 10).
- **Énoncé B** : la machine (prompt système de la session cloud) impose « Develop on branch `claude/loving-einstein-ag5cc1` … commit on them, and push there when done ».
- **Résolution** : priorité machine > skill (SKILL.md, règle 2). Travail sur `claude/loving-einstein-ag5cc1`, push de cette seule branche. La session cloud est éphémère : sans push, tout est perdu. Aucune PR.

## D — Décisions

### D-001 · Tier L · acceptée par délégation · 2026-12-02T22:08Z
- **Classe** : T2.
- **Contexte** : frontière de confiance critique (clés privées de wallet, argent réel, API authentifiées), plus green field et API externes jamais intégrées.
- **Décision** : tier L (`methods/AUTOCHALLENGE.md` §1 : un critère critique suffit).
- **Coût de retour** : nul (un tier ne se baisse pas).

### D-002 · Mode papier par défaut · acceptée par délégation · 2026-12-02T22:08Z
- **Classe** : T1 interne, rendue T2 (réglage de config).
- **Options** : (1) live par défaut ; (2) papier par défaut, live sur `mode: live` + `--live` + confirmation interactive ou variable `BROTRADING_I_UNDERSTAND_LIVE=yes` ; (3) papier seul.
- **Décision** : option 2.
- **Pourquoi** : R-001 ; le brief veut agir sur les marchés (exclut 3) ; aucun ordre réel ne peut partir d'une configuration par défaut.
- **Coût de retour** : un réglage.

### D-003 · Pas d'observation N0 des API réelles depuis le conteneur · acceptée par délégation · 2026-12-02T22:10Z
- **Classe** : T2.
- **Contexte** : le proxy refuse api.jup.ag, Polymarket, Kalshi, TradingView et Solana (journal 22:07Z). Ouvrir ces hôtes demande une approbation de l'humain, absent ; l'appel bloquerait le run.
- **Options** : (1) demander l'ouverture réseau (ping c) et attendre ; (2) construire contre des doublures tirées de la doc officielle (N1) et du code des SDK officiels (N3), et livrer une commande de sonde en lecture seule que l'humain lance sous Windows.
- **Décision** : option 2 ; la sonde devient un geste de `GESTES_PROD.md`.
- **Coût de retour** : faible ; les doublures se corrigent sur la base des sorties de la sonde.

### D-004 · Base NautilusTrader v2 (2.0.0rc10) · acceptée par délégation · 2026-12-02T22:25Z
- **Classe** : T1 interne (rendue réversible : adaptateurs et stratégies isolés derrière la config BroTrading ; repli D documenté).
- **Options, critères, notes** : `AUDIT_FONDATION.md` §1-3 (A 97, D 77, C 39, B éliminé sur Windows).
- **Décision** : NautilusTrader v2, épinglé `2.0.0rc10`, lockfile `uv.lock`.
- **Pourquoi** : seul candidat qui couvre Polymarket (protocole V2) et Kalshi en exécution, avec moteur de risque, mode papier (`SandboxExecutionClient`) et backtest, roue Windows ; interface d'adaptateur Python prouvée hors réseau (spike, `AUDIT_FONDATION.md` §4).
- **Probabilité de succès** : probable (55-80 %) ; confiance modérée, parce que la v2 est une release candidate et que Windows grand public n'est pas dans la CI amont.
- **Conséquences** : + venues maintenues par l'amont, risque et papier offerts ; − Python ≥ 3.13 exigé, API PyO3 particulière, taille de la dépendance.
- **Coût de retour arrière** : moyen. Les adaptateurs Jupiter, les stratégies et la config seraient à porter vers le repli D (≈ 2 lots).
- **Sensibilité** : rouvrir si une rc casse l'API utilisée sans contournement, ou si la roue Windows échoue chez l'humain.
- **Confirmation** : `uv.lock` épingle `nautilus-trader==2.0.0rc10` ; résolution Windows prouvée en P6 ; tests verts.

### D-005 · Gel du périmètre · acceptée par délégation · 2026-12-02T22:26Z
- **Classe** : T2.
- **Décision** : périmètre = CA-1 à CA-12 (`JOURNAL.md` §Lancement), avec ces précisions issues de l'audit : Polymarket et Kalshi par les adaptateurs Nautilus ; Jupiter Swap et Jupiter Prediction par des adaptateurs Python BroTrading ; mode papier via `SandboxExecutionClient` ; TradingView par webhook → signal du bus ; Firecrawl = port + adaptateur minimal + sonde.
- **Hors** : client Firecrawl complet, interface web, stratégie LLM, serveur MCP.
- **Coût de retour** : nul.

### D-006 · Accès GitHub pour le push · close · 2026-12-02T22:29Z
- **Classe** : T1 frontière externe (cas c : accès que seul l'humain détient).
- **Contexte** : `git push -u origin claude/loving-einstein-ag5cc1` → 403, « Claude doesn't have GitHub access to TheDiRocco/BroTrading ». La machine est éphémère : sans push, le travail est perdu quand le conteneur est récupéré.
- **Options** : (1) l'humain connecte GitHub et installe l'app Claude sur le dépôt, puis je pousse ; (2) repli : un `git bundle` de la branche, envoyé comme fichier à l'humain.
- **Recommandation** : (1), et (2) en filet à chaque gate tant que (1) n'est pas fait.
- **Bloqué** : seulement la livraison par push (G7). Tout le reste avance.
- **Ping** : message groupé + notification du 2026-12-02T22:30Z.
- **Clôture** (2026-12-03T14:39Z) : l'humain a donné l'accès au dépôt ; `git push -u origin claude/loving-einstein-ag5cc1` accepté (`c86b854`, nouvelle branche distante). Le bundle reste un repli.

### D-007 · Wallet Phantom par clé exportée · acceptée par délégation · 2026-12-02T22:50Z
- **Classe** : T1 interne → contrat à relire (format de stockage des clés).
- **Options** : (1) clé exportée d'un compte Phantom dédié, signée localement ; (2) signature dans l'extension par une page locale (approbation humaine par trade) ; (3) Server SDK de Phantom.
- **Décision** : (1). La clé Solana (base58) et la clé EVM (hex) sont lues depuis le coffre de Windows (`keyring`, service `brotrading`) ou depuis l'environnement, jamais depuis un fichier suivi. (2) est remis à plus tard (déclencheur : l'humain veut valider chaque trade). (3) est écarté (F-052).
- **Pourquoi** : un bot sans surveillance doit signer seul ; c'est la méthode de la doc Jupiter (`BS58_PRIVATE_KEY`, F-051) ; (2) est intestable ici ; (3) ne pilote pas un wallet d'extension existant.
- **Coût de retour** : faible (module `wallet` isolé).

### D-008 · Mode papier par le SandboxExecutionClient · acceptée par délégation · 2026-12-02T22:51Z
- **Classe** : T2.
- **Décision** : en mode papier, chaque plateforme garde son client de données réel et reçoit un `SandboxExecutionClient` (frais explicites) au lieu du client d'exécution réel.
- **Pourquoi** : spike `.ahhh/run/tmp/rc10/spike_sandbox.py` → `('submitted',), ('filled', '1.12349', '1.12 USD')` avec un client de données Python maison.
- **Coût de retour** : faible.

### D-009 · Jupiter Swap V2 en httpx + solders · acceptée par délégation · 2026-12-02T22:52Z
- **Classe** : T2.
- **Décision** : `GET /swap/v2/order` + signature locale + `POST /swap/v2/execute` ; statut relu par resoumission du même couple dans les 2 minutes (F-004) ; jamais de nouvel `/order` après un `/execute` ambigu sans relecture.
- **Pourquoi** : F-001 à F-006 ; le SDK officiel vise l'API Ultra, remplacée.
- **Coût de retour** : faible.

### D-010 · Contrat de configuration `brotrading.yaml` · acceptée par délégation · 2026-12-02T22:28Z
- **Classe** : T2 en local ; devient un contrat avec l'humain dès qu'il écrit sa config (à relire en tête du rapport).
- **Décision** : un seul fichier YAML validé par pydantic (`extra = forbid`) : `mode`, `strategy`, `strategies.<nom>`, `venues.<plateforme>`, `risk`, `tradingview`, `research`, `paper`. Aucune clé privée ni secret dans ce fichier : seulement des noms de variables d'environnement ou des chemins de fichiers. `mode: paper` par défaut.
- **Pourquoi** : CA-2 (changer de stratégie = changer un nom), CA-8 et R-002 (secrets hors config).
- **Coût de retour** : faible avant le premier usage ; ensuite, migration de la config de l'humain.

### D-011 · Politique de dépendances · acceptée par délégation · 2026-12-02T22:28Z
- **Classe** : T2.
- **Décision** : uv + `uv.lock` (hachages) ; Python `>=3.13,<3.14` ; délai de carence de 14 jours (`[tool.uv] exclude-newer`), sauf `nautilus-trader` épinglé à `2.0.0rc10` (D-004, publiée le 2026-11-30, spikée) ; résolution Windows en roues binaires seulement (IT-18).
- **Preuve** : `uv pip compile … --python-platform x86_64-pc-windows-msvc --python-version 3.13 --only-binary :all:` → rc=0, 43 paquets (2026-12-02T22:27Z).
- **Pourquoi** : chaîne d'approvisionnement (versions trop récentes non éprouvées), installation sans compilateur sur le poste de l'humain.
- **Coût de retour** : faible.

## H — Hypothèses

### H-001 · Fuseau Europe/Zurich · non vérifiée
- **Pourquoi** : brief en français, service connecté en `.ch`. **Si fausse** : heures du rapport décalées. **Test** : réponse de l'humain.

### H-002 · Moteur à stratégies enfichables · non vérifiée
- **Pourquoi** : « changer de stratégie simplement » + mention MCP et recherche web. **Si fausse** (l'humain voulait un agent LLM d'abord) : le moteur reste la base ; une stratégie LLM s'ajoute comme plugin. **Test** : relecture humaine du rapport.

### H-003 · TradingView par webhooks + TA non officielle · vérifiée (P2)
- **Test** : fiche P2 TradingView. **Preuve** : `RECHERCHE.md` fiche 5 (aucune API de trading publique ; webhooks d'alertes ; `tradingview-ta` archivé, anneau Caution). Sources C/D : reconfirmation en P7.

### H-004 · Firecrawl : port + adaptateur minimal · vérifiée (P2)
- **Test** : fiche P2 Firecrawl. **Preuve** : `RECHERCHE.md` fiche 7 (routes `/v2/scrape`, `/v2/search`, `/health/*`, port 3002, sans auth par défaut, lues dans le code source).

### H-005 · Phantom : clé exportée d'un compte dédié, ou signature manuelle · vérifiée → D-007
- **Test** : fiche P2 Phantom. **Preuve** : `RECHERCHE.md` fiche 6 ; tranchée par D-007.

### H-006 · Windows natif · partiellement vérifiée
- **Test** : P1 (support Windows de la base retenue), vérification humaine. **Preuve partielle** (2026-12-02T22:22Z) : PyPI publie `nautilus_trader-2.0.0rc10-cp313-cp313-win_amd64.whl` et `solders-0.29.0-cp310-abi3-win_amd64.whl`. Python 3.13 exigé par Nautilus v2 (≥ 3.11 du CA-1 satisfait). Reste : résolution complète (IT-18) et premier lancement par l'humain (GESTES_PROD).

### H-007 · Pas de resoumission après un échec ambigu · non vérifiée
- **Pourquoi** : une transaction Solana porte un blockhash récent ; la relire par signature dit si elle a abouti. **Si fausse** : double exécution. **Test** : test de l'adaptateur Jupiter (lot Jupiter).

### H-008 · Vente = fermeture de la position entière · non vérifiée
- **Pourquoi** : `DELETE /positions/{positionPubkey}` ne prend que `ownerPubkey` (F-013). **Si fausse** : ventes partielles possibles, à exposer plus tard. **Test** : sonde humaine.

### H-009 · Sous-classe de `Strategy` avec paramètres et garde · vérifiée (spike)
- **Pourquoi** : la classe de base `BroStrategy` doit recevoir ses paramètres et services, et faire passer tout ordre par le RiskGuard, même un appel direct à `submit_order`. **Preuve** : `spikes/spike_h009_h010.py` (`no allow` → `('guard','ok')` puis fill ; `no deny` → aucun fill). `Strategy.__new__` (PyO3) n'accepte que la config : surcharger `__new__`. **Si fausse** : garde contournable.

### H-010 · MARKET en quantité de quote dans le Sandbox · vérifiée (spike)
- **Pourquoi** : un achat Jupiter s'exprime en montant de quote (« acheter pour 20 USDC de SOL »). **Preuve** : `spikes/spike_h009_h010.py qq allow` → fill, frais 1.00 USD = 0,1 % de 1000 USD. **Si fausse** : achats exprimés en base, conversion par le dernier prix.

## R — Risques

### R-001 · ouvert · priorité H
- **Énoncé** : parce que le bot signe et envoie des ordres réels, un défaut de stratégie, de config ou de connecteur peut envoyer un ordre non voulu, ce qui entraînerait une perte d'argent (CA-3 à CA-6, CA-10).
- **Réponse** : réduire. D-002 (papier par défaut), garde-fous de risque avant tout appel (taille max, perte journalière max, kill switch, liste blanche de marchés), tests de ces gardes.

### R-002 · ouvert · priorité H
- **Énoncé** : parce que le bot doit lire une clé privée Phantom, une journalisation, un commit ou un message d'erreur peut la divulguer, ce qui entraînerait le vol des fonds (CA-8).
- **Réponse** : réduire. Clé lue depuis le coffre Windows (keyring) ou l'environnement, jamais depuis un fichier suivi ; masquage dans les logs ; scan de secrets ; compte Phantom dédié et peu provisionné recommandé.

### R-003 · ouvert · priorité M
- **Énoncé** : parce que les API réelles sont injoignables d'ici (D-003), une doublure peut diverger de l'API réelle, ce qui ferait échouer un connecteur au premier usage (CA-3 à CA-6).
- **Réponse** : réduire. Doublures tirées de la doc officielle et des SDK officiels ; sonde en lecture seule pour l'humain ; erreurs claires.

### R-004 · ouvert · priorité M
- **Énoncé** : parce que Polymarket et Kalshi restreignent certains pays, l'humain peut ne pas avoir le droit de les utiliser là où il vit, ce qui rendrait CA-4 ou CA-5 inutilisables ou illégaux pour lui.
- **Réponse** : transférer (info à l'humain, cas d) ; le bot ne contourne aucune restriction géographique.

### R-005 · ouvert · priorité M
- **Énoncé** : parce que Nautilus v2 est en release candidate, une mise à jour peut casser l'API Python utilisée, ce qui casserait BroTrading à la mise à jour (CA-1).
- **Réponse** : réduire. Version épinglée + lockfile ; tests qui couvrent l'usage de l'API ; consigne de mise à jour dans le README.

## O — Objections (P4, 2026-12-02T22:35Z)

Source : pré-mortem isolé (sous-agent neuf, lecture seule), rapport reçu à 22:33Z. Vérifications du sous-agent V1 à V10, recontrôlées ici quand elles changent le plan : V9, V10 (spec lue), V7 (SDK Polymarket lu), rc10 sans réglage d'état de trading en Python.

### O-001 · pré-mortem n°1 · signature Jupiter multi-signataires (JupiterZ) · accommodée
- **Objection** : une route JupiterZ produit une transaction à 2 signataires ; `VersionedTransaction(message, [keypair])` lève `SignerError` (V2). Les doublures ne contiennent pas ce cas. La relecture par resoumission (H-007) s'appuie sur la doc Ultra, pas Swap V2.
- **Réponse** :
  - IT-08 signe partiellement (`VersionedTransaction.populate`, signature du taker à son index) et est testé avec une fixture à 2 signataires.
  - `doctor --deep` ajoute une sonde « signature à blanc » : `GET /order` avec taker = wallet, signature locale vérifiée, aucun `/execute`.
  - H-007 est reformulée (voir H-007bis) : la doc Swap V2 ne décrit pas la resoumission (`swap/order-and-execute.mdx`, `api-reference/swap/execute.mdx` lus à 22:31Z). La sûreté repose sur Solana : les mêmes octets signés gardent la même signature et ne s'exécutent qu'une fois. Un `/execute` ambigu → on resoumet les mêmes octets une fois → sinon statut inconnu, kill switch posé, alerte CRITICAL, jamais de nouvel `/order`.

### O-002 · pré-mortem n°2 · Polymarket et Kalshi inutilisables par l'humain ; CA-4 et CA-5 non prouvés · accommodée en partie
- **Objection** : les identifiants CLOB L2 ne se créent que par un binaire Rust (V7) ; IT-11 et IT-12 ne testent que la config.
- **Réponse** :
  - **Accommodée** : nouvel item IT-19, `brotrading polymarket setup` (SDK officiel `polymarket-client` 0.20.0, MIT). Il dérive les identifiants L2, affiche le funder et l'état des approbations, et range les identifiants dans le coffre. Il est lancé par l'humain seulement, car il peut créer une clé API et déployer le Deposit Wallet (écriture distante) : c'est un geste de `GESTES_PROD`.
  - **Accommodée** : `doctor` dit quelle étape manque.
  - **Accommodée** : sonde humaine `brotrading probe kalshi` (environnement démo : ordre limite loin du marché, puis annulation, puis lecture des positions) et sonde Polymarket en lecture seule, plus un premier ordre minuscule documenté.
  - **Non accommodée** : prouver localement le cycle ordre / annulation de Polymarket et Kalshi. Raison : il passe par les clients Rust de Nautilus, que seul un faux serveur CLOB et WebSocket permettrait de doubler. Le coût est hors tolérance. Ces clients sont testés en amont, et la démo Kalshi donne une preuve réelle sans argent. La preuve de CA-4 et CA-5 = tests de câblage + sondes humaines (`GESTES_PROD`), dit franchement au rapport.

### O-003 · pré-mortem n°3 · le webhook dans un thread tue le processus · accommodée
- **Objection** : appeler l'API Nautilus depuis un thread → `PyStrategy is unsendable` → abort, code 134 (V3).
- **Réponse** :
  - Le thread HTTP ne touche jamais un objet Nautilus : il dépose dans une `queue.Queue` bornée.
  - Une minuterie de `BroStrategy` (thread du nœud) vide la file et appelle `on_signal`.
  - IT-13 ajoute un test d'intégration : vrai POST HTTP sur un nœud papier, `on_signal` exécuté sur le thread du nœud.
  - PLANNING §7 le dit explicitement.

### O-004 · pré-mortem n°4 · papier sans clé = FAKE seulement ; une plateforme défaillante bloque tout · accommodée
- **Réponse** :
  - **Pré-vol** avant la construction du nœud : une plateforme activée sans ses prérequis (clés Kalshi, clé Jupiter Prediction) est exclue avec un WARN explicite, et le nœud tourne avec les autres. Test dans IT-06.
  - **Config d'exemple « premier lancement »** : Jupiter Swap sans clé (cotation lente) + FAKE. Des données réelles sont donc possibles sans clé.
  - **Kalshi** : `environment` vaut démo, sauf `mode: live` et `environment: production` explicites. Test dans IT-12.

### O-005 · pré-mortem n°5 · une exception de stratégie n'arrête rien · accommodée
- **Réponse** :
  - `BroStrategy.__init_subclass__` enveloppe chaque callback `on_*` défini par la stratégie (compteur d'erreurs, journalisation).
  - Au-delà de `risk.max_strategy_errors` (défaut 3), le kill switch est posé, les ordres sont annulés et un CRITICAL est écrit.
  - Le registre de stratégies refuse une classe qui n'hérite pas de `BroStrategy`.
  - Test dans IT-05.

### O-006 · pré-mortem n°6 · trous du RiskGuard · accommodée
- **Réponse** :
  - **Surcharges** : la garde surcharge `submit_order`, `submit_order_list`, `modify_order(s)`. `close_position`, `close_all_positions` et `market_exit` réduisent le risque : ils sont permis même sous kill switch, et journalisés. I3 est reformulé : « tout ordre qui ouvre ou augmente une exposition ».
  - **Second filet** : `RiskEngineConfig.max_notional_per_order` côté Nautilus.
  - **Kill switch** : `cancel_all_orders` plus refus des nouveaux ordres ; `brotrading kill --flatten` pour sortir des positions.
  - **Perte du jour** : valeur de marché (réalisé + latent). Conversion en USD par une liste de devises équivalentes (USD, USDC, pUSD, JupUSD) ou par le dernier prix `X/USDC`. Un instrument sans conversion est refusé.
  - **État** : `risk-state.json` écrit de façon atomique (fichier temporaire + `os.replace`).
  - Tests dans IT-05.

### O-007 · pré-mortem n°7 · contrat Jupiter Prediction faux (ventes partielles, pas de prix limite) · accommodée
- **Réponse** :
  - H-008 est invalidée (`prediction.yaml:685-699` : `POST /orders` avec `isBuy:false`, `positionPubkey`, `contractsMicro`). La vente partielle passe par `POST /orders` ; `DELETE /positions/{pubkey}` est réservé à « tout fermer ».
  - Pas de prix limite côté API : garde d'écart de prix. Si le prix courant a bougé de plus de `max_slippage_bps` depuis la décision, l'ordre est refusé avant `/execute`.
  - Minimum de 5 USD vérifié localement, avec message clair. Défaut `max_order_usd` = 10.
  - Tests dans IT-10.

### O-008 · pré-mortem n°8 · divergence d'état après un arrêt ou une exécution ambiguë · accommodée en partie
- **Réponse** :
  - **Accommodée** : le client d'exécution Jupiter fournit l'état de compte (soldes via RPC Solana public en lecture, `solana_rpc_url` configurable) et des rapports de réconciliation vides : un swap est atomique, sans ordre au repos. Un statut inconnu pose le kill switch.
  - **Accommodée** : `BroStrategy.on_stop` annule ses ordres ouverts par défaut.
  - **Accommodée** : Ctrl+C documenté.
  - **Non accommodée** : gestionnaire de fermeture de la console Windows (`SetConsoleCtrlHandler`). Raison : coût et fragilité. Risque résiduel nommé R-006 : des ordres limites Polymarket et Kalshi peuvent rester au repos, puis Nautilus les réimporte à la réconciliation du démarrage suivant.

### O-009 · pré-mortem n°9 · UX Phantom et limites du coffre Windows · accommodée en partie
- **Réponse** :
  - **Accommodée** : la clé PEM Kalshi n'entre jamais dans `keyring`. Le Gestionnaire d'identification limite un secret à 2 560 octets ; `keyring` stocke en UTF-16, soit ≈ 1 280 caractères, moins qu'un PEM RSA 2048. La clé passe donc par `private_key_path` (fichier hors dépôt) ou `KALSHI_PRIVATE_KEY`. Test qui refuse une clé longue dans le coffre.
  - **Accommodée** : chaque démarrage live affiche une bannière (plateformes, limites, adresses) et attend une confirmation saisie, sauf si `BROTRADING_I_UNDERSTAND_LIVE=yes`.
  - **Accommodée** : le README explique pourquoi Phantom passe par une clé exportée (pas d'API pour un bot ; Server SDK sur invitation) et recommande un compte dédié peu provisionné.
  - **Non accommodée** : supprimer la variable d'environnement (D-002 la garde pour un usage sans surveillance, choix de l'humain).

### O-010 · pré-mortem n°10 · aucun lancement Windows réel · accommodée en partie
- **Réponse** :
  - **Accommodée** : `scripts/install.ps1` (vérifie et installe uv, puis `uv sync` et `brotrading doctor`).
  - **Accommodée** : sortie console en UTF-8 forcée par le CLI, sans couleurs ANSI par défaut.
  - **Accommodée** : workflow CI `.github/workflows/ci.yml` (ubuntu-latest + windows-latest, actions épinglées par SHA). Il tournera sur GitHub dès que la branche y sera poussée.
  - **Accommodée** : `GESTES_PROD` contient un test manuel Windows de 10 minutes.
  - **Non accommodée** : exécution Windows depuis ce conteneur (impossible ici). Dit au rapport.

### O-011 · pré-mortem, hors top 10 · ExactIn seul, matrice MCP/CLI incomplète · accommodée
- **Réponse** :
  - Jupiter Swap V2 n'accepte que `ExactIn` (`swap.yaml:198-204`). Un achat se donne en quantité de quote (`quote_quantity=True`), une vente en quantité de base. Toute autre forme est refusée par `BroStrategy`, en papier comme en live, pour que les deux modes ne divergent pas. Test dans IT-08.
  - La matrice CA-11 cite le CLI officiel `jup` (pré-v1) et le MCP officiel de la doc Jupiter (lecture de doc seulement). Ajouté à IT-17.

### H-007bis · Un `/execute` ambigu se résout sans nouvel ordre · vérifiée par raisonnement sur Solana, à prouver par test
- Remplace H-007 (dont la seule source F-004 vient de la doc Ultra).
- **Énoncé** : resoumettre les mêmes octets signés ne peut pas exécuter deux fois : la signature identifie la transaction, et Solana rejette un doublon tant que le blockhash est valide. Un nouvel `/order` créerait une nouvelle transaction : il est interdit tant que le statut est inconnu.
- **Test** : `test_jupiter_swap.py::test_ambiguous_execute_never_reorders` (IT-08) ; sonde humaine.

### H-008 · invalidée (2026-12-02T22:31Z)
- `openapi-spec/prediction/prediction.yaml:685-699` : la vente partielle existe (`contractsMicro`). Voir O-007.

### R-006 · ouvert · priorité M
- **Énoncé** : parce que la fermeture brutale de la console Windows ne laisse pas le temps d'annuler, des ordres limites Polymarket ou Kalshi peuvent rester au repos, ce qui exposerait l'humain à un fill non suivi (CA-4, CA-5, CA-10).
- **Réponse** : réduire et accepter le reste. `on_stop` annule ; Ctrl+C documenté ; réconciliation au démarrage suivant ; ordres de taille bornée par le RiskGuard.
- **Détection** : `doctor` (lecture des ordres ouverts par plateforme, si clés).

## Décisions et objections issues du relecteur indépendant (P4, rapport reçu à 22:38Z)

### D-012 · Kalshi par un adaptateur BroTrading en Python, dans le nœud unique · acceptée par délégation · 2026-12-02T22:47Z
- **Classe** : T2 (code local, adaptateur remplaçable).
- **Contexte** : l'adaptateur Kalshi de Nautilus n'accepte les ordres que sur un nœud dédié Kalshi avec `LiveRiskEngineConfig.bypass=true`, « Do not enable bypass on a mixed-adapter node » (`docs10/docs/integrations/kalshi.md:649-656`, `:1282-1283`). Un seul `LiveNode` est permis par processus (relecteur, [OUTIL]). Le Sandbox ne sait pas ouvrir d'exposition NO (`kalshi.md:944`). MARKET n'est pas implémenté (`kalshi.md:596`). Le WebSocket ne se reconnecte pas tout seul (`kalshi.md:1270`).
- **Options** (critères et poids écrits avant la notation, échelle 1/3/9) :
  - Critères : sûreté de l'argent (moteur de risque actif, pas de bypass) ×3 ; parité papier/live ×3 ; preuve locale, dont les vecteurs de signature de CA-5, ×2 ; coût de construction et de maintenance ×2 ; un seul processus pour l'humain ×2 ; qualité de la source ×2.
  - **K-A** : deux processus orchestrés par le CLI, adaptateur Nautilus en bypass. 3·3 + 3·3 + 2·3 + 2·3 + 2·3 + 2·9 = **54**.
  - **K-D** : profil Kalshi séparé, deux consoles. 3·3 + 3·3 + 2·3 + 2·9 + 2·1 + 2·9 = **62**.
  - **K-B** : adaptateur Python maison. 3·9 + 3·9 + 2·9 + 2·1 + 2·9 + 2·3 = **98**.
- **Décision** : K-B.
  - **Données** : REST public, sans clé (F-032) : `GET /markets`, `/markets/{ticker}`, `/markets/{ticker}/orderbook`, interrogés à intervalle avec reprise sur erreur.
  - **Instruments** : `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI` (BinaryOption USD). La cotation NO est dérivée du carnet YES (bid_no = 1 − ask_yes).
  - **Ordres** : LIMIT seulement (assistant « limite marketable »), API V2 `POST /portfolio/events/orders` (`side` bid/ask du carnet YES, `price` en dollars à 4 décimales, `count`, `client_order_id`, `reduce_only`). Acheter NO à p = ask YES à 1 − p.
  - **Netting** : refus d'ouvrir le côté opposé tant qu'une position existe sur le même ticker, car Kalshi nette YES et NO.
  - **Signature** : RSA-PSS SHA-256 de `timestamp_ms + METHOD + chemin sans query` (bibliothèque `cryptography`).
  - **Annulation** : `DELETE /portfolio/events/orders/{order_id}`.
  - **Lecture** : `GET /portfolio/orders`, `/portfolio/positions`, `/portfolio/fills`, `/portfolio/balance`.
- **Sources** : code de l'adaptateur Rust de Nautilus au commit `c448352` (`crates/adapters/kalshi/src/http/client.rs`, `http/query.rs:265`, `http/models.rs`, `common/credential.rs`), lu comme référence d'API (LGPL : aucune recopie de code) ; `kalshi.md`.
- **Sensibilité** : si l'API V2 diffère de ce code, le live Kalshi échoue. La sonde démo de l'humain le détecte sans argent (R-007).
- **Coût de retour** : moyen (remplacer l'adaptateur par le nœud dédié K-D).

### D-004 · rejugée le 2026-12-02T22:47Z avec les faits du relecteur (O-022) · maintenue
- Barème d'`AUDIT_FONDATION.md` §2, réappliqué. K1 pour A passe de 3 à 1 : seul Polymarket est encore couvert nativement, Kalshi passant par D-012. K1 pour D passe de 3 à 1 : Kalshi en HTTP direct n'est pas natif.
- **A** = 3·1 + 3·9 + 2·9 + 2·9 + 2·9 + 2·3 + 1·1 = **91**.
- **D** = 3·1 + 3·1 + 2·9 + 2·1 + 2·9 + 2·9 + 1·9 = **71**.
- **Point de bascule** : si K2 de A tombait à 3 (Sandbox inutilisable pour les marchés de prédiction), A = 73 contre D = 71. Jalon : IT-06, IT-10 et IT-12 prouvent le papier sur BinaryOption ; sinon, rouvrir D-004.

### D-013 · Révision du plan en v2 avant le gel · acceptée par délégation · 2026-12-02T22:47Z
- **Changements d'items** (avant le gel, tracés ici pour M6) :
  - nouveaux items IT-19 (`polymarket setup`) et IT-20 (exécution Kalshi) ;
  - IT-12 = données, découverte et signature Kalshi ;
  - un fichier d'oracle par item, qui remplace les sélections `-k` non discriminantes (O-015) ;
  - découverte des marchés dans chaque item de plateforme ;
  - réconciliation dans chaque item d'exécution ;
  - nouveau lot 5 Kalshi, soit 9 lots (0 à 8, dans la tolérance) ;
  - IT-10 : vente partielle par `POST /orders` (O-007) ;
  - IT-08 : signature partielle, fixture à 2 signataires (O-001) ;
  - IT-03 : verrou d'instance (O-021) ;
  - IT-14 et IT-15 non bloquants (O-020).
- **Interprétation de CA-4** (« live via le client officiel ») : l'adaptateur Polymarket de Nautilus implémente le protocole officiel CLOB V2. Le SDK officiel `polymarket-client` sert à l'accueil (identifiants L2, wallet). `py-clob-client` est archivé (F-020).

### D-014 · Preuve live de CA-4 par sonde humaine · acceptée par délégation · 2026-12-02T22:47Z
- **Décision** :
  - En local : câblage, découverte des marchés et cycle limite / annulation / positions en papier (Sandbox, instrument Polymarket tiré d'une fixture).
  - En live : la colonne « vérification » de CA-4 prévoyait déjà la vérification humaine. Sonde `brotrading probe polymarket` (lecture), puis premier ordre minuscule décrit dans `GESTES_PROD`.
  - CA-5 se prouve en local grâce à D-012 (doublures HTTP + vecteurs de signature), puis par la sonde démo.
- **Coût de retour** : nul.

### D-015 · Serveur webhook en bibliothèque standard · acceptée par délégation · 2026-12-02T22:47Z
- **Décision** : `http.server.ThreadingHTTPServer` dans un thread démon. Le thread ne fait que valider la requête et déposer le signal dans une `queue.Queue` bornée. Le thread du nœud vide la file (O-003). Pas de liste d'IP : derrière un tunnel, l'IP vue est celle du tunnel (O-023, m2).
- **Pourquoi** : aucune dépendance ajoutée. Tranche l'alternative laissée ouverte par `RECHERCHE.md:98` (aiohttp ou starlette).
- **Coût de retour** : faible.

### H-009 · reformulée le 2026-12-02T22:47Z
- La surcharge intercepte `self.submit_order(...)` et les appels de la classe de base, mais pas un appel délibéré `Strategy.submit_order(self, o)`, ni `close_*`, ni les chemins internes Rust (relecteur, [OUTIL]). La garde protège contre les erreurs, pas contre une stratégie hostile. Le second filet est `LiveRiskEngineConfig.max_notional_per_order` (O-014).

### O-012 · relecteur B1 · Kalshi live incompatible avec un nœud mixte avec risque · accommodée → D-012

### O-013 · relecteur M1 · papier ≠ live pour Kalshi et Polymarket · accommodée
- Des règles de forme d'ordre par plateforme (`venues/<plateforme>/rules.py`) s'appliquent dans `BroStrategy`, à l'identique en papier et en live. Test : la même stratégie reçoit le même refus dans les deux modes.
  - **Jupiter** : MARKET ; achat en quantité de quote, vente en quantité de base.
  - **Jupiter Prediction** : achat en quote (≥ 5 USD), vente en contrats.
  - **Kalshi** : LIMIT seulement ; YES et NO sans les deux côtés à la fois.
  - **Polymarket** : MARKET BUY en quote (`polymarket.md:850-852`).

### O-014 · relecteur M2 · RiskGuard contournable, mauvais type de config · accommodée en partie
- **Accommodée** :
  - `LiveRiskEngineConfig(max_notional_per_order=…)`, dérivé de `max_order_usd` pour chaque instrument coté en USD ou équivalent, passé par `with_risk_engine_config` (vérifié à 22:42Z). Un instrument sans conversion en USD est refusé à la config.
  - Test avec une stratégie hostile (`Strategy.submit_order(self, o)` sur un ordre trop gros) : l'ordre est refusé par le moteur (`NOTIONAL_EXCEEDS_MAX_PER_ORDER`).
  - `close_*` et `market_exit` sont surchargés dans `BroStrategy` pour être journalisés. Ils restent permis sous kill switch, parce qu'ils réduisent l'exposition.
- **Non accommodée** : empêcher un appel délibéré à la classe Nautilus. Les stratégies sont le code de l'humain ; le filet du moteur borne la taille. Écrit dans le README.

### O-015 · relecteur M3 · vérifications non discriminantes · accommodée
- Un fichier d'oracle par item ; la commande de vérification lance ce fichier seul. Le harnais compte « N passés, 0 échec, N > 0 » : le code 5 (aucun test) vaut échec. Q6 (429) est un test nommé de l'oracle d'IT-07.

### O-016 · relecteur M4 · couverture partielle de CA-4 à CA-6, identifiants introuvables · accommodée
- **Découverte des marchés** : `brotrading markets <plateforme> <recherche>` affiche des identifiants prêts à coller dans la config.
  - Jupiter : recherche de jetons, mint et décimales ;
  - Jupiter Prediction : `GET /events` ;
  - Kalshi : `GET /markets` public ;
  - Polymarket : client public du SDK officiel.
- **CA-5** : D-012 + vecteurs de signature.
- **CA-4** : D-014.
- **Réconciliation** : chaque client d'exécution maison fournit ses rapports (ordres, fills, positions, compte), testés sur fixtures ; le live active la réconciliation.

### O-017 · relecteur M5 · le papier ne signe jamais Jupiter · accommodée (= O-001), maintenant dans IT-08 et IT-16

### O-018 · relecteur M6 · plan non mis à jour · accommodée → D-013, PLANNING v2, FEATURES v2

### O-019 · relecteur M7 · `/execute` ambigu Prediction = double achat · accommodée
- Invariant I4 étendu : avant tout nouvel `/orders` sur le même marché, relire `GET /orders/status/{orderPubkey}`. Statut illisible → kill switch. Test dans IT-10.

### O-020 · relecteur M8 · TA et recherche bloquent la boucle du nœud · accommodée
- TA et Firecrawl tournent dans un pool de threads avec un délai maximal. `tradingview-ta` est appelé avec `timeout` explicite, car `None` par défaut (`main.py:245`). Les résultats reviennent à la stratégie par la file vidée sur le thread du nœud (`on_research`) ou par un cache lu sans blocage (`self.ta.latest`).
- Test : un fournisseur qui bloque 5 s ne retarde pas les minuteries de la stratégie.

### O-021 · relecteur M9 · aucun verrou d'instance · accommodée
- Verrou exclusif `<data_dir>/brotrading.lock` (`msvcrt.locking` sous Windows, `fcntl` ailleurs) ; un second `run` est refusé avec un message clair. Test dans IT-03.

### O-022 · relecteur M10 · audit à rejuger · accommodée → D-004 rejugée (91 contre 71), addendum dans AUDIT_FONDATION

### O-023 · relecteur, mineurs m1 à m12 · triés
- **m1** · accommodée : données Kalshi publiques et réelles en papier (D-012).
- **m2** · accommodée : liste d'IP retirée (D-015).
- **m3** · accommodée : I2 couvre tous les secrets (secret du webhook, clé Jupiter, identifiants L2, PEM Kalshi). Le champ `secret` est retiré avant toute journalisation ; aucune config Nautilus n'est journalisée. Test : journaux d'une exécution papier sans aucun des secrets factices.
- **m4** · accommodée : scan de secrets dans la vérification d'IT-00 ; `.gitignore` Python + `*.pem`, `*.key`, `brotrading.yaml`.
- **m5** · accommodée : IT-18 résout depuis `uv.lock` (`uv export --frozen` puis `uv pip compile`) ; `requires-python = ">=3.13,<3.16"` ; Windows ARM exclu, écrit au README.
- **m6** · accommodée : chaque stratégie déclare un modèle `Params` pydantic avec `extra = forbid`.
- **m7** · accommodée : soldes papier dans la devise de règlement de chaque plateforme (USD Kalshi, pUSD Polymarket, USDC Jupiter).
- **m8** · accommodée en partie :
  - `brotrading init` écrit la config d'exemple, et un `run` sans config le propose en français ;
  - la console affiche les journaux BroTrading en français, ceux de Nautilus à partir de WARN, sans couleurs ;
  - l'arrêt d'environ 10 s est documenté. Non accommodé : le texte anglais de Nautilus dans le fichier journal.
- **m9** · accommodée : matrice CA-11 corrigée (MCP Jupiter officiel en lecture-écriture `mcp.jup.ag`, CLI `jup` ; l'API reste le choix, selon l'ordre du brief).
- **m10** · accommodée : paires Jupiter déclarées par mint et décimales ; `markets jupiter` les trouve.
- **m11** · sans objet : pas de WebSocket Kalshi (D-012) ; les pollers reprennent après une erreur réseau (test).
- **m12** · accommodée :
  - CA-4 : D-013 ;
  - IT-01 rattaché à CA-1 et CA-2 ;
  - « journalise » et « refus journalisé » ajoutés aux descriptions d'IT-06 et IT-05 ;
  - injection de `self.research` testée dans IT-15 ;
  - http.server tranché (D-015).

### R-007 · ouvert · priorité M
- **Énoncé** : parce que l'API Kalshi V2 n'est connue ici que par le code de l'adaptateur Nautilus (docs officielles injoignables), l'adaptateur maison peut mal former un ordre, ce qui ferait échouer le live Kalshi (CA-5).
- **Réponse** : réduire.
  - Doublures tirées des modèles Rust.
  - Sonde démo obligatoire avant tout live Kalshi (`GESTES_PROD`), sans argent réel.
  - Refus franc sur toute réponse inconnue (statut inconnu = rejet explicite).
- **Détection** : `brotrading probe kalshi` en démo.

## Décisions de P5 (cadrage d'implémentation, 2026-12-02T23:03Z)

### D-016 · Gel des oracles lot par lot · acceptée par délégation · 2026-12-02T23:03Z
- **Décision** :
  - En P5, les oracles des lots 0 à 2 (IT-00, IT-18, IT-01 à IT-06) et `tests/conftest.py` sont écrits, vérifiés rouges, puis gelés (sha256 dans `FEATURES.json`).
  - Les oracles des lots 3 à 8 sont écrits, vérifiés rouges et gelés **au début de leur lot**, avant toute ligne de code du lot, contre le contrat `lots/LOT-<n>.md` écrit dès P5.
  - `scripts/verify.py` contrôle les empreintes à chaque niveau sauf `--e2e` ; une empreinte qui change rend la vérification rouge.
- **Pourquoi** : les oracles des plateformes (Jupiter, Kalshi, Polymarket) reposent sur des doublures HTTP tirées des specs et des modèles. Les écrire tous avant le socle obligerait à figer l'interface des adaptateurs sans l'avoir confrontée au nœud réel. Ce qui reste figé dès P5 : les critères, les commandes et le hors-périmètre de chaque lot (contrats).
- **Garde-fou** : un oracle gelé ne se modifie que par une décision D- au registre et une relecture isolée du seul diff du test (règle 9 du skill).
- **Coût de retour** : faible.

### D-017 · Contrat visible des lots 1 et 2, fixé par les oracles · acceptée par délégation · 2026-12-02T23:03Z
- **Décision** : les oracles gelés fixent le contrat suivant, que le code devra tenir.
  - **Variables d'environnement** :
    - `BROTRADING_HOME` : dossier de données ; par défaut `%LOCALAPPDATA%\BroTrading` sous Windows, `~/.brotrading` ailleurs ;
    - `BROTRADING_KEYRING=memory` : coffre en mémoire, pour les tests ;
    - `BROTRADING_I_UNDERSTAND_LIVE=yes` : troisième consentement du live ;
    - `BROTRADING_<NOM>` : secret lu dans l'environnement avant le coffre (exemple : `BROTRADING_SOLANA_PRIVATE_KEY`).
  - **Fichiers dans le dossier de données** : `KILL` (JSON : raison, liquidation), `brotrading.lock`, `logs/brotrading.log`.
  - **Stratégies maison** : fichiers `.py` dans `strategies/`, à côté de `brotrading.yaml`. Nom = attribut `name` de la classe ; une classe qui n'hérite pas de `BroStrategy` est signalée et refusée.
  - **`BroStrategy`** :
    - `Params` (pydantic, `extra=forbid`) et `self.params` ;
    - `watch(instrument)` (ajouté au §6 du plan pour s'abonner aux cotations) ;
    - `buy(instrument, qty)`, `sell(instrument, qty)`, `buy_quote(instrument, usd)`, `limit(instrument, side, qty, price)` : chacun rend un verdict `ok`/`code`/`reason` ;
    - `submit_order` surchargé passe par les règles puis le RiskGuard.
  - **Codes de refus** :
    - RiskGuard : `KILL_SWITCH`, `MAX_ORDER_USD`, `NOT_WHITELISTED`, `DAILY_LOSS`, `NO_USD_PRICE` ;
    - règles de plateforme : `ORDER_SHAPE` ;
    - le kill switch et la perte du jour laissent passer les ordres qui réduisent l'exposition ;
    - liste blanche `risk.whitelist` : motifs glob, par défaut `["*"]`.
  - **Marqueurs du journal** (français) : `mode papier`, `stratégie : <nom>`, `ordre simulé`, `ordre rempli : <BUY|SELL> …`, `ordre refusé (<CODE>)`, `refusé par le moteur de risque`, `ordre annulé`, `kill switch`, `liquidation`, `exclue`, `arrêt propre`.
  - **Plateforme FAKE** : hors ligne. Instrument `DEMO/USD.FAKE`, prix autour de 100 USD, précision 2 pour le prix et 3 pour la quantité, cadence `venues.fake.interval_ms`.
- **Pourquoi** : rendre les oracles exacts et le comportement prévisible pour l'humain (messages stables, cherchables). Le nom `on_signal` de `BroStrategy` recouvre un hook Nautilus du même nom : `BroStrategy` ne s'abonne jamais aux signaux Nautilus, et c'est sa minuterie qui appelle `on_signal`.
- **Coût de retour** : faible, mais il faudra réécrire les oracles par décision.

### D-018 · Correction de l'oracle IT-00 avant son premier commit · acceptée par délégation · 2026-12-02T23:07Z
- **Constat** : le scan de secrets des fichiers indexés a trouvé l'en-tête PEM littéral de `test_it00_socle.py:57`. Une fois committé, ce fichier aurait fait échouer son propre test `test_secret_scan_is_clean_on_repository` : l'oracle se contredisait. Il était gelé depuis 23:03Z et n'avait encore jamais été committé.
- **Décision** : l'échantillon PEM est construit à l'exécution (`"-----BEGIN RSA " + "PRIVATE KEY-----"`). La chaîne testée est la même, aucune assertion ne change. Le sha256 est recalculé dans `FEATURES.json`.
- **Relecture isolée** : le diff de ce seul test (une ligne) est remis au relecteur indépendant du lot 0. Copie d'avant : `.ahhh/run/tmp/test_it00_socle.avant.py`.
- **Leçon** : scanner après `git add`, avant de geler un oracle.
- **Coût de retour** : nul.

## Relecture indépendante du lot 0 (rapport reçu à 2026-12-02T23:19Z)

Verdict du relecteur : « non conforme » à `7483c7d`. Copies de travail du relecteur : scratchpad de la session, `review-lot0/`.

### D-019 · Renforcement de l'oracle IT-18 · acceptée par délégation · 2026-12-02T23:19Z
- **Constat** (M2) : l'oracle passait sur un workflow faux. Le mutant du relecteur avait `runs-on: ubuntu-latest` malgré la matrice, une étape `--fast` en `if: false`, et `echo "scripts/verify.py --e2e"`.
- **Décision** : l'oracle exige désormais :
  - `runs-on` littéral, ou `${{ matrix.os }}` avec une matrice qui contient les deux OS ;
  - des `run:` exacts pour `uv sync --locked`, le scan de secrets, `verify.py --fast` et `--e2e` ;
  - aucun `if` ni `continue-on-error`, ni sur le job ni sur ces étapes.
  C'est un renforcement : aucune assertion retirée.
- **Preuve** : le workflow réel donne 3 passés ; le mutant donne 2 échecs (`.ahhh/run/tmp/mut18/`). Copie d'avant : `.ahhh/run/tmp/test_it18_windows.avant.py`. Le diff isolé du test est remis au relecteur du lot 1.
- **Coût de retour** : nul.

### O-024 · B1 · empreintes des oracles fausses sous Windows (CRLF) · accommodée
`.gitattributes` (`* text=auto eol=lf`), et `verify.py` hache le fichier en fins de ligne LF (`oracle_digest`).

### O-025 · M1 · l'étape `--e2e` de la CI échoue tant qu'IT-06 n'est pas fait · accommodée
`verify.py --e2e` rend « non applicable » tant qu'IT-06 n'est pas `passing`. Dès qu'IT-06 passe (lot 2), le parcours est exigé.

### O-026 · M2 · oracle IT-18 trop faible · accommodée → D-019

### O-027 · M3 · `secret_scan.py` laisse passer des secrets plausibles · accommodée en partie
- **Accommodé** :
  - lecture `errors="replace"` (un fichier non UTF-8 est scanné) ;
  - `--staged` lit l'index (`git show :chemin`) ;
  - tableau JSON de 64 octets sur plusieurs lignes ;
  - 128 hex ; base64 de 64 octets ;
  - PEM DSA et PGP ;
  - phrase de 12 mots BIP39 ou plus ;
  - mots-clés `pk`, `key`, `wallet`, `seed` ;
  - scan de secrets ajouté à la CI.
  Preuve : 12 échantillons détectés, 5 contre-exemples ignorés (empreinte, adresse publique, prose française et anglaise, SHA de commit).
- **Non accommodé** : le hook `pre-commit` local. Le dépôt est committé d'ici, et le scan `--staged` y est lancé avant chaque commit sous `set -o pipefail` (ÉCART du commit `f9c6da7`). La CI scanne chaque push.

### O-028 · m1 · `uv run` réécrit le lock en silence · accommodée
`UV_LOCKED=1` dans toutes les commandes de `verify.py`.

### O-029 · m2 · résumé pytest repoussé par la sortie d'uv · accommodée
Compteurs lus sur stdout seul.

### O-030 · m3 · faux positifs à venir (signatures Solana, `condition_id`, hash de transaction) · accommodée en partie
`signature` et `condition_id` sont exclus de la règle hexadécimale. Les fixtures des lots 3 à 6 générées à l'exécution, ou marquées `secret-scan: allow`, sont tranchées au début de chaque lot.

### O-031 · m4 · Python 3.15 sous Windows sans roues (ckzg, pyyaml) · accommodée
`.python-version` = 3.13. `scripts/install.ps1` (lot 8) installera 3.13.

### O-032 · m5 · `.ahhh/run/` non ignoré sur un clone neuf · accommodée
Ajouté au `.gitignore` racine.

### O-033 · m6 · critères 1 et 2 testés de façon lâche · non accommodée
`__version__` n'est pas comparé à la version du pyproject, et `exclude-newer` n'est testé qu'en présence. Raisons :
- le relecteur a vérifié la valeur (dates d'upload du lock) ;
- une dérive de version est visible par `--version` ;
- en faire une source unique (version dynamique) réécrirait le lock pour un gain faible.

### O-034 · m7 · `.gitignore` hérité de .NET (`[Ll]og/`, `[Bb]in/`), `.env.*` · accommodée en partie
- `!.env.example` ajouté.
- Les motifs .NET, venus du dépôt de l'humain, sont gardés. Aucun dossier `log/` ni `bin/` n'est prévu : le journal est écrit hors du dépôt, dans le dossier de données.


## Relecture indépendante du lot 1 (rapport reçu à 2026-12-02T23:34Z)

Verdict du relecteur : « conforme avec réserves », aucun bloquant. Ses essais ont été rejoués sur un export de `1308b5f`. Ses scripts sont dans le scratchpad de la session, `review-lot1/`.

### D-020 · Renfort des oracles du lot 1 et de IT-18 · acceptée par délégation · 2026-12-02T23:40Z
- **Constat** (M4) : 10 des 12 versions fausses du relecteur passaient les oracles d'IT-01 à IT-03.
- **Décision** : un nouveau fichier d'oracles, `tests/acceptance/test_d020_renfort_lot1.py` (22 tests), gelé dès son ajout et lancé par la vérification d'IT-01, IT-02, IT-03 et IT-18. Aucun test existant n'est modifié ni retiré. Il exige :
  - le live par la ligne de commande seulement avec les trois consentements, et « LIVE » sur une entrée qui n'est pas un terminal ne vaut pas confirmation ;
  - `kill --flatten` écrit `flatten` ;
  - la variable d'environnement l'emporte sur le coffre ;
  - la limite de 1 200 caractères, exacte ;
  - `wallet show` et les erreurs d'arguments ne réaffichent jamais une clé ;
  - la config refuse 10 formes de secret sans les réafficher : hex `0x`, `0X`, 128 caractères, entier YAML, tableau de 64 octets (liste ou texte), phrase BIP39, URL avec identifiants, clé en nom de clé ;
  - le contrôle des noms de clés, même dans `strategies:` ;
  - un `condition_id` Polymarket accepté dans un identifiant d'instrument ;
  - les erreurs en français, y compris entier, fini et clé inconnue ;
  - une config illisible (dossier, cp1252) sans trace Python ;
  - les noms de stratégie maison en double refusés ;
  - la CI déclenchée par `push` et `pull_request`, sans `exclude` ni `include` dans la matrice.
- **Preuves** :
  - Sur le code d'avant les correctifs (`HEAD` = `25020ad`, copie `.ahhh/run/tmp/d020/`) : 14 échecs, 8 passés.
  - Sur le code corrigé : 22 passés.
  - 11 mutants du code corrigé, tous tués, dont les 8 tests déjà verts avant (copie `.ahhh/run/tmp/d020m/`) : coffre avant l'environnement, live forcé, confirmation lue hors terminal, limite à 1 999, `flatten` jamais écrit, noms de clés non contrôlés, tableau JSON, hex `0x`, `wallet show` qui affiche la clé, argparse sans masque, doublons silencieux.
- **Relecture isolée** : le fichier de test entier est remis au relecteur du lot 2.
- **Coût de retour** : nul.

### O-035 · M1 · la config accepte des secrets · accommodée
`redact.py` reprend les motifs de `scripts/secret_scan.py` : PEM, hex 64 ou 128 avec ou sans `0x`/`0X`, base58, base64, tableau de 64 octets (aussi en texte), phrase BIP39, URL avec identifiants. S'y ajoutent les entiers de plus de 64 bits, venus d'un `0x…` sans guillemets. Les noms de clés sont contrôlés aussi.

### O-036 · M2 · des messages d'erreur réaffichaient la clé · accommodée
- `format_validation_error` masque tout fragment de chemin ou de message qui ressemble à un secret.
- Un nom de clé secret est signalé sans être recopié.
- `BroArgumentParser.error` traduit les erreurs d'argparse et masque les secrets.

### O-037 · M3 · faux positif sur le `condition_id` Polymarket · accommodée
Une valeur de la forme `0x<64 hex>…​.POLYMARKET` (motifs glob permis) est un identifiant d'instrument, pas un secret. Une clé `0x…` nue reste refusée.

### O-038 · M4 · oracles trop lâches · accommodée par D-020

### O-039 · M5 · nom de stratégie maison en double · accommodée
Les deux entrées sont refusées : « nom en double dans a.py, b.py ».

### O-040 · m · messages en anglais · accommodée en partie
- Traduits : `int_from_float`, `finite_number`, `dict_keys`, « Keys should be strings », « Input should be a valid », « Field required », et les erreurs courantes d'argparse.
- L'aide d'argparse (`usage:`, `-h`) reste en anglais : ce sont les libellés de la bibliothèque.

### O-041 · m · verrou par dossier de données, coffre commun · accommodée
En live, un second verrou est posé par wallet : `<temp>/brotrading-wallet-<adresse>.lock`. Deux dossiers de données ne peuvent donc pas lancer deux bots live sur le même wallet. En papier, rien ne change.

### O-042 · m · toute `OSError` du verrou devenait « déjà » · accommodée
- Seuls `EAGAIN`, `EWOULDBLOCK`, `EACCES` et `EDEADLK` signifient « déjà tenu ».
- Les autres erreurs donnent `LockError` (« verrou impossible »), une erreur claire.

### O-043 · m · config illisible (cp1252, dossier) : trace Python · accommodée
Message en français : « n'est pas en UTF-8 », « c'est un dossier ».

### O-044 · m · `.inf` accepté · accommodée
`allow_inf_nan=False` sur la config et sur les `Params` des stratégies.

### O-045 · m · registre : `sys.exit()`, `demo.py` maison cassé, import relatif · accommodée
- `sys.exit()` à l'import devient l'erreur « le fichier appelle sys.exit() à l'import ».
- L'erreur d'un fichier dont le nom est déjà pris reste listée, sous le nom du fichier.
- Le paquet parent `brotrading_strategies_maison` existe, donc `from .outils import f` marche.
- Un fichier qui commence par `_` sert d'outil commun et n'est pas une stratégie.

### O-046 · m · variable d'environnement et `wallet` · accommodée
- `wallet import` et `wallet forget` préviennent quand la variable l'emporte ou reste définie.
- Une clé illisible venue de la variable conseille de corriger la variable.
- Si keyring est indisponible, `wallet show` rend 0 dès qu'une ligne est lisible.

### O-047 · m · `KILL` corrompu : `flatten` perdu · non accommodée
Le kill reste posé, ce qui est le point de sûreté. Sans contenu lisible, ne pas liquider est le choix prudent : une liquidation est un geste fort, qui ne doit pas sortir d'un fichier abîmé.

### O-048 · m · `str(Keypair)` rend la clé privée · accommodée par le journal
Le nœud enregistre la clé brute et sa forme `str(Keypair)` dans le filtre du journal (`logs.register_secret`) : elles sont masquées partout. `Wallet.solana_keypair()` n'est appelé que par les adaptateurs (lot 3).

### O-049 · m · coffre mémoire et `api_key_env` · accommodée
- Le coffre mémoire est indexé par le chemin résolu.
- `*_env` est permis comme nom de clé : c'est le nom d'une variable, pas un secret (D-010).

## Lot 3 : décision de cadrage et pré-mortem (2026-12-02T23:56Z)

### D-021 · Point d'injection HTTP et schéma de config Jupiter · acceptée par délégation · 2026-12-02T23:56Z
- **Décision** :
  - Tous les clients HTTP de BroTrading passent par `brotrading.net` ; `brotrading.net.TRANSPORT` (défaut `None` = réseau réel) permet aux oracles de brancher une doublure `httpx.MockTransport`, en processus ou dans le script d'un sous-processus. Rien d'autre n'est propre aux tests dans le code livré.
  - Schéma `venues.jupiter` : `pairs` (`BASE/QUOTE`), `tokens` (`SYMBOLE: {mint, decimals}`, en plus de SOL, USDC et USDT intégrés), `poll_secs`, `max_requests_per_sec` (défaut 0,5 sans clé, F-005), `rpc_url` (RPC Solana public en lecture), `probe_amount` (montant de cotation, en monnaie de cotation).
  - Papier : données publiques sans clé (PLANNING §8). Live : seule la clé Solana du wallet est exigée ; sans clé API Jupiter, un WARN annonce le débit limité.
  - Les fixtures sont une seule doublure gelée, `tests/fixtures/jupiter/jupiter_double.py` (formes de la spec, transaction à 2 signataires construite à l'exécution, aucune clé réelle). Elle est gelée comme les oracles (sha256 dans `FEATURES.json`).
- **Retour arrière** : faible (un module, des clés de config additives).

### Pré-mortem du lot 3
Question : « dans 3 mois, le swap Jupiter a perdu de l'argent ou n'a jamais marché : pourquoi ? ». Chaque cause a sa réponse, outillée par un oracle gelé avant le code (`test_it07_jupiter_data.py`, `test_it08_jupiter_exec.py`, 21 tests, rouges à 23:55Z).

| # | Cause | Réponse | Oracle |
|---|---|---|---|
| O-050 | `/execute` ambigu suivi d'un nouvel `/order` : double achat | Exécution en série par plateforme ; ambigu = une resoumission des mêmes octets, puis statut inconnu, kill switch, CRITICAL, arrêt interne des nouveaux ordres sans attendre la lecture du fichier KILL | IT-08 (timeout ×2 ; 500 puis succès) |
| O-051 | Unités fausses : Nautilus donne 8 décimales à SOL et à USDC, la chaîne 9 et 6 | Montants convertis depuis les décimales déclarées, en `Decimal`, jamais depuis la précision Nautilus ; `size_precision` = décimales | IT-07 (précisions), IT-08 (vente de 13 293 334 lamports exacts) |
| O-052 | Signature à la mauvaise place, ou signature d'une transaction piégée | Signature partielle à l'index du wallet ; refus si le wallet n'est pas signataire, si `inAmount` ≠ montant demandé, ou si le message n'est pas v0 | IT-08 (2 signataires, `foreign`, `wrong_amount`) |
| O-053 | Fill aux montants cotés au lieu des montants réels | Fill tiré de `totalInputAmount` / `totalOutputAmount` | IT-08 (0.013293334, pas 0.013333333) |
| O-054 | 429 et rafales : clé bannie, données gelées | Limiteur partagé, `Retry-After` respecté pour tous les appelants, recul exponentiel borné, essais bornés ; `/execute` a son propre limiteur | IT-07 (3 tests de débit) |
| O-055 | Fuite de `x-api-key` ou de la clé privée | Clé dans l'en-tête seulement, enregistrée au masque des journaux ; le journal `httpx` n'est pas branché | IT-08 (journal, sorties, fichier de log) |
| O-056 | Glissement non borné | `slippageBps` = `risk.max_slippage_bps` sur chaque `/order` signé | IT-08 (`slippageBps=75`) |
| O-057 | Transaction non constructible (fonds, ATA manquant côté JupiterZ) traitée comme un succès ou une panne | Rejet avec la raison de Jupiter relayée | IT-08 (`unbuildable`) |
| O-058 | Doublures fidèles à la spec mais pas à l'API réelle (R-001 à R-003) | Formes tirées de la spec ; preuve réelle par `doctor --deep` (signature à blanc) puis un petit swap, gestes de l'humain. **Non accommodée localement** : le proxy refuse `api.jup.ag` | — (GESTES_PROD) |
| O-059 | RPC de soldes en panne au démarrage : ordres sur un compte inconnu | Sans état de compte, aucun ordre (refus net) ; nouvel essai périodique, ERROR lisible | test unitaire du lot |
| O-060 | Papier sur données Jupiter avec un solde en USD au lieu d'USDC : ordres refusés | Sandbox JUPITER crédité dans la monnaie de cotation des paires | IT-07 (achat puis vente en papier) |

## Relecture indépendante du lot 2 (rapport reçu à 2026-12-03T00:11Z)

Verdict du relecteur : « non conforme » à `cd88cb3`. Ses scripts sont dans le scratchpad de la session, sous `review-lot2/`.

### D-022 · Renfort des oracles du lot 2 · acceptée par délégation · 2026-12-03T00:37Z
- **Constat** : le relecteur a trouvé deux bloquants et cinq majeurs (O-061 à O-067). Il a aussi fait passer six versions fausses du code à travers les oracles du lot 2, et cinq à travers D-020 (O-068).
- **Décision** :
  - un nouveau fichier, `tests/acceptance/test_d022_renfort_lot2.py`, de 31 cas. Aucun oracle existant n'est modifié ;
  - il s'ajoute à la vérification de IT-04, IT-05 et IT-06 ;
  - il fixe aussi quelques compléments de contrat, listés ci-dessous.
- **Compléments de contrat** :
  - `DailyPnl(..., keep_positions=True)` en live ;
  - `brotrading.lock.wallet_lock_path(adresse)` ;
  - `--duration` fini et positif ;
  - SIGTERM arrête proprement ;
  - les codes de refus `UNKNOWN_INSTRUMENT` et `STOPPING` s'ajoutent à D-017 (O-076).
- **Preuve du rouge** (ancien code, `0bc6199` + lot 3) :
  - 20 échecs sur 27 cas lancés (`.ahhh/run/tmp/d022/rouge_avant.txt`) ;
  - `--duration=0` et `-1` sont rouges ;
  - `nan` et `inf` n'ont pas été lancés sur l'ancien code, car `inf` tourne sans fin ;
  - les 8 cas verts sur l'ancien code tuent chacun une version fausse citée par le relecteur : PnL sans latent, exécutions non enregistrées, ordres après l'arrêt, kill à la première erreur, live sans `--live`, CI filtrée, verrou, réaffichage, `sys.exit`.
- **Empreinte** : sha256 `20a4fa6921d6e38e72f160272968063d59f118829e11ec6046f5c867764de68b`. Copie gelée : `.ahhh/run/tmp/d022/test_d022_gele.py`.
- **Coût de retour** : faible. Le fichier est autonome.

### O-061 · B1 · une vente à cours limité était évaluée au prix limite · accommodée (en part pour les marchés binaires)
- **Correctif** :
  - une vente vaut désormais `quantité × max(prix limite, prix acheteur)`. Sans cotation, sa valeur est inconnue et l'ordre est refusé (`NO_USD_PRICE`) ;
  - un achat à cours limité reste évalué à son prix limite, qui est un plafond ;
  - les comptes papier FAKE et Jupiter passent au comptant (`AccountType.CASH`) : pas de vente à découvert en simulation (m7).
- **Où** :
  - `strategies/base.py`, `_bro_notional_usd` ;
  - `venues/fake.py` ;
  - `venues/jupiter/__init__.py`.
- **Preuve** : D-022 `test_limit_sell_is_valued_at_bid_and_paper_account_cannot_short`. La grosse vente bradée est refusée (`MAX_ORDER_USD`). Sur le chemin direct, deux ventes de 0,05 pour 0,05 détenu donnent une seule exécution.
- **Reste** : pour Kalshi et Polymarket, une vente à découvert engage `(1 − p) × quantité`. C'est à traiter avec ces plateformes (lots 5 et 6) : le pré-mortem de ces lots le reprend.
- **Limite admise** : le filet du moteur Nautilus (`max_notional_per_order`) calcule toujours une vente limite au prix limite. Il ne vaut que pour le chemin direct `Strategy.submit_order`, qui contourne BroTrading (à écrire dans le README, m8).

### O-062 · B2 · « réduit l'exposition » ignorait les ordres en vol · accommodée
- **Correctif** :
  - un ordre réduit l'exposition s'il est couvert par la position tenue moins les ordres du même sens pas encore clos (`cache.orders`, `leaves_qty`) ;
  - nouvelle aide publique `pending(instrument, side)` ;
  - `tv_signal` vend `position − ventes en vol`, et ignore une seconde alerte « close ».
- **Preuve** : D-022 `test_reducing_orders_count_orders_in_flight_and_ignore_the_flag` (`OK,KILL_SWITCH,KILL_SWITCH,KILL_SWITCH`, position finale 0) et `test_tv_signal_does_not_sell_twice_on_two_close_alerts`.

### O-063 · M1 · un deuxième kill avec liquidation était ignoré · accommodée
- **Correctif** :
  - l'état appliqué est gardé en deux parties : kill vu, liquidation vue. Une liquidation qui passe à vrai est appliquée ;
  - un kill avec liquidation posé avant la course est appliqué au démarrage ;
  - la liquidation reprend à chaque tour de surveillance (1 s) tant qu'une position reste : ordre découpé sous le plafond, instrument surveillé s'il n'a pas de cotation, poussière ignorée. Elle s'appuie sur le registre de BroTrading, gardé en live (O-066), et plus sur `market_exit` de Nautilus, qui ignore les positions d'avant le redémarrage.
- **Preuve** : D-022 `test_second_kill_with_flatten_liquidates`, `test_flatten_kill_engaged_before_run_is_applied_at_start` ; IT-05 `test_kill_switch_cancels_flattens_and_blocks` reste vert.

### O-064 · M2 · un crochet hérité d'un mixin échappait à l'encadrement · accommodée
- **Correctif** : `_wrap_hooks` résout chaque crochet par `getattr(cls, nom)`, donc par la chaîne d'héritage, et encadre toute fonction Python qui ne l'est pas encore.
- **Preuve** : D-022 `test_hooks_inherited_from_a_mixin_are_framed`. On y voit l'exécution enregistrée (position 0,050), l'ordre ouvert annulé par le kill et le crochet du mixin appelé.

### O-065 · M4 · le drapeau `reduce_only` était cru · accommodée
- **Correctif** : le drapeau est ignoré. Seule la position tenue décide.
- **Preuve** : D-022. Un achat `reduce_only` sous kill, sans position à découvert, est refusé (`KILL_SWITCH`).

### O-066 · M3 · positions non gardées au redémarrage · accommodée
- **Correctif** :
  - `DailyPnl(..., keep_positions=True)` en live garde les positions, le coût moyen et le dernier prix dans `<données>/pnl/positions.json` ;
  - le papier ne garde rien, car le simulateur repart de zéro.
- **Limite** : une vente faite à la main dans Phantom n'est pas vue. Le registre peut alors surestimer la position. Le rapprochement avec le solde du wallet sera repris au lot 7 (`doctor`).
- **Preuve** : D-022 `test_daily_pnl_keeps_positions_only_when_asked`, et `test_live_position_is_known_after_restart` (doublure Jupiter : 0,013293334 SOL connus au second lancement).

### O-067 · M5 · six versions fausses passaient les oracles du lot 2 · accommodée par D-022
Chacune est tuée par un cas de D-022 :
- vente toujours « réduisante » : sous kill, la vente sans position est refusée ;
- PnL sans latent : `test_daily_pnl_counts_unrealized_loss` ;
- exécutions non enregistrées : `test_fills_feed_the_daily_loss_on_the_node` et le mixin ;
- filtre de secrets retiré : `test_secrets_are_masked_in_every_python_log_and_in_the_kill_file` ;
- ordres après l'arrêt : `STOPPING` dans `on_stop` ;
- kill à la première erreur : `test_one_error_is_not_a_kill_and_no_order_after_stop`.

### O-068 · D-020 · cinq versions fausses survivantes, et m2 (secrets hors du journal) · accommodée
- **Survivants de D-020** :
  - live sans `--live` : `mode: live` + `yes`, sans le drapeau, reste en papier ;
  - CI filtrée par branche : refusée ;
  - verrous : une erreur autre qu'« occupé » n'est pas « tourne déjà », et le verrou par wallet est vérifié par `run_node` en live (`wallet_lock_path`) ;
  - réaffichage du tableau de 64 octets ou du mot de passe d'URL : vérifié ;
  - `sys.exit()` dans un fichier maison : signalé, pas fatal.
- **m2** :
  - la console et le fichier sont branchés sur le logger racine, avec le masque. Le journal `logging.getLogger(__name__)` d'une stratégie maison est masqué et arrive dans `brotrading.log` ;
  - la raison écrite dans `KILL` est masquée ;
  - les bibliothèques bavardes (httpx…) restent au niveau WARNING ;
  - limite : le journal Rust de Nautilus (`self.log`) n'est pas masqué (README, lot 8).

### O-069 · m1 · exceptions non comptées hors des crochets encadrés · accommodée
- **Correctif** : tous les crochets `on_*` de `Strategy` sont encadrés. Ceux du cycle de vie (`on_stop`, `on_save`…) tournent même stratégie suspendue.
- **Limite** : une minuterie posée directement par `clock.set_timer` n'est pas encadrée. `every()` l'est.
- **Preuve** : D-022 `test_errors_in_any_strategy_hook_are_counted` (`on_order_submitted`).

### O-070 · m3 · les aides levaient au lieu de rendre un verdict · accommodée
- **Correctif** :
  - une quantité ou un prix non fini, nul, négatif, ou nul à la précision de l'instrument, donne `ORDER_SHAPE` ;
  - les quantités sont arrondies vers zéro : jamais plus que demandé.
- **Preuve** : D-022 `test_helpers_return_a_verdict_for_impossible_sizes_and_refusals_are_spaced`.

### O-071 · m4 · règles trop permissives sur la taille · accommodée
- **Correctif** : toute taille donnée doit être finie et positive, comme tout prix donné.
- **Preuve** : D-022 `test_rules_refuse_sizes_that_are_not_finite_and_positive`.

### O-072 · m6 · durée et arrêt · accommodée (Windows non vérifié)
- **Correctif** :
  - `--duration` doit être fini et positif (code 2 sinon) ;
  - SIGTERM arrête proprement : `on_stop`, puis « arrêt propre », code 0 ;
  - sous Windows, SIGBREAK (Ctrl+Pause) est branché sur le même arrêt.
- **Non vérifié** : Windows, et la fermeture de la console. C'est à la liste de vérification humaine.
- **Preuve** : D-022 `test_run_refuses_a_duration_that_is_not_finite_and_positive`, `test_sigterm_stops_cleanly` (POSIX).

### O-073 · m5 · `brotrading secret set` n'existait pas · accommodée au lot 3
- **Preuve** : `cli.py` (`secret set|list|forget`).

### O-074 · m8 · le chemin direct `Strategy.submit_order` ignore le kill switch · à documenter (lot 8)
- Admis par le contrat (critère 5 du lot 2).
- Au comptant, il ne peut plus vendre à découvert en papier.

### O-075 · m9 · disque qui refuse l'écriture · accommodée
- **Correctif** :
  - `kill` et `unkill` donnent un message et le code 1 ;
  - un PnL qui ne peut pas être sauvé donne un avertissement espacé, et le registre continue en mémoire ;
  - un `KILL` impossible à écrire après trois erreurs suspend quand même la stratégie.
- **Preuve** : D-022 `test_kill_and_unkill_report_disk_errors_without_traceback`, `test_a_pnl_file_that_cannot_be_written_does_not_hide_fills`.

### O-076 · m10 · codes hors contrat et refus non espacés · accommodée
- **Contrat** : D-017 est complété par D-022. Les codes de refus avant le RiskGuard comprennent aussi :
  - `UNKNOWN_INSTRUMENT` : instrument inconnu ou plateforme exclue ;
  - `STOPPING` : la stratégie s'arrête.
- **Correctif** : les refus avant le RiskGuard (`ORDER_SHAPE`, `UNKNOWN_INSTRUMENT`, `NO_USD_PRICE`) sont espacés comme ceux du RiskGuard (5 s par code et instrument).
- **Preuve** : D-022 (un ou deux refus `ORDER_SHAPE` à l'écran pour 26 tentatives).

## Lot 4 · Jupiter Prediction

### D-023 · Contrat de l'adaptateur Jupiter Prediction · acceptée par délégation · 2026-12-03T01:00Z
- **Sources** : spec `prediction.yaml` de `jup-ag/docs` (copie locale `.ahhh/run/tmp/oss/jupdocs/openapi-spec/prediction/`), pages `prediction/*.mdx` ; fiches F-010 à F-015.
- **Configuration** `venues.jupiter_predict` :
  - `markets` : liste de `marketId` (lettres, chiffres, `_` et `-`, 64 caractères au plus, sans doublon) ; liste vide = plateforme exclue avec sa raison, pas une erreur de config (IT-06 reste vrai) ;
  - `poll_secs` (défaut 5), `max_requests_per_sec` (défaut 1 avec la clé), `rpc_url` (solde USDC du wallet), `fill_timeout_secs` (défaut 60).
- **Prérequis** : la clé `jupiter_api_key` en papier comme en live (l'API l'exige partout, F-010) ; en live, la clé Solana du wallet en plus.
- **Instruments** : deux `BinaryOption` par marché, `<marketId>-YES.JUPPRED` et `<marketId>-NO.JUPPRED`, en USDC, prix et tailles à 6 décimales (micro-USD, micro-contrats), ouverture et échéance tirées de `GET /markets/{marketId}`. Un marché introuvable est ignoré avec un WARN.
- **Cotations** : une lecture par marché et par intervalle, pour les deux côtés.
  - Prix : `pricing` (micro-USD). OUI : offre = `sellYesPriceUsd`, demande = `buyYesPriceUsd` ; NON : `sellNoPriceUsd`, `buyNoPriceUsd`. Un prix absent ou nul : pas de cotation pour ce côté.
  - Tailles : carnet `GET /orderbook/{marketId}`, champs `yes_dollars` et `no_dollars` (offres d'achat OUI et NON, prix croissants). Taille offerte OUI = meilleure offre OUI ; taille demandée OUI = meilleure offre NON (un vendeur de OUI est un acheteur de NON) ; symétrique pour NON. Carnet illisible ou côté vide : taille nominale de 1 000 contrats, car le Sandbox refuse un ordre sur une taille nulle (essai du 2026-12-03 : « No market … to convert quote quantity »).
- **Papier** : données réelles (avec la clé), exécution simulée par le Sandbox de Nautilus, compte au comptant en USDC. Les frais de Jupiter ne sont pas simulés.
- **Live** : un ordre à la fois, au marché seulement.
  - Achat : en USD (`take_usd`), au moins 5 USD, refusé localement avant tout appel. `POST /orders` (`ownerPubkey`, `marketId`, `isYes`, `isBuy: true`, `depositAmount` en unités USDC, `depositMint` USDC). Seul l'USDC est pris en charge comme dépôt.
  - Vente : en contrats. La position est lue par `GET /positions` (`ownerPubkey`, `marketId`, `isYes`) au moment de vendre. Quantité inférieure à la position : `POST /orders` (`isBuy: false`, `positionPubkey`, `contractsMicro`). Quantité égale : `DELETE /positions/{positionPubkey}`. Quantité supérieure, ou aucune position : refus.
  - Avant de signer : transaction présente, réponse conforme à la demande (`marketId`, `isYes`, `isBuy`, `positionPubkey`, `contractsMicro`), wallet parmi les signataires requis, message v0 ; écart estimé (`order.slippageBps`) borné par `risk.max_slippage_bps`, et prix plafond de l'ordre (`order.maxBuyPriceUsd` à l'achat, `order.minSellPriceUsd` à la vente) à moins de `risk.max_slippage_bps` de la dernière cotation (demande à l'achat, offre à la vente). Sinon rien n'est signé.
    - Pourquoi le prix plafond plutôt que `orderCostUsd` / contrats : la spec ne dit pas si `orderCostUsd` inclut les frais ; le plafond est ce que le keeper respecte.
  - `GET /trading-status` avant chaque ordre : `trading_active: false` = refus.
  - Exécution : signature du wallet à son index, puis `POST /execute` avec le `context` reçu, tel quel.
    - `Success` : l'ordre a atterri ; il n'est pas encore rempli (remplissage par un keeper).
    - `Failed` ou HTTP 4xx : rejet, sans nouvel essai.
    - Ambigu (réseau, délai, 5xx, réponse illisible) : **aucune resoumission** ; relecture de `GET /orders/status/{orderPubkey}` jusqu'à `fill_timeout_secs`.
  - Suivi : `GET /orders/status/{orderPubkey}` jusqu'à `filled` ou `failed`. `filled` : fill aux montants de `GET /history` (événements `order_filled` de cet ordre : `filledContractsMicro`, `avgFillPriceUsd`, `feeUsd`) ; à défaut, montants estimés de `POST /orders` avec un WARN. `failed` : rejet.
  - Statut absent (404) ou illisible jusqu'au délai, ou ordre encore en attente au délai : statut inconnu, kill switch, CRITICAL, plus aucun ordre de cette plateforme (I4).
  - Au plus un `POST /orders` et un `POST /execute` par ordre de stratégie.
  - État du compte : solde USDC du wallet par RPC Solana en lecture ; positions de la plateforme lues et journalisées à la connexion.
- **Règles de forme** (`JupiterPredictRules`) : achat au marché exprimé en USD seulement (`take` convertit des contrats en USD au prix demandé) ; un achat exprimé en contrats est refusé, en papier comme en live.
- **Hors périmètre** : `POST /positions/{pk}/claim` (encaisser un marché gagné), `DELETE /positions` (tout fermer d'un coup), JupUSD comme dépôt, création de marchés.
  - Marchés Jupiter Forecast (`provider=bisonfi`, `executionModel: atomic_swap`, `order.orderPubkey` nul) : sans compte d'ordre, le suivi par statut ne s'applique pas. Un ordre dont la réponse n'a pas d'`orderPubkey` est refusé avant signature. Source : notes produit du dépôt `jup-ag/docs` (`.claude/rules/product-learning.md`, section Jupiter Forecast), lues comme donnée.
- **Doublure** : `tests/fixtures/jupiter_predict/jupiter_predict_double.py`, gelée avec les oracles (sha256 dans `FEATURES.json`).
- **Retour arrière** : faible (une plateforme, des clés de config additives, une règle de forme).

### Pré-mortem du lot 4
Question : « dans 3 mois, le bot a perdu de l'argent sur Jupiter Prediction, ou n'y a jamais tradé : pourquoi ? ». Chaque cause a sa réponse, outillée par un oracle gelé avant le code (`test_it09_jupiter_predict_data.py`, `test_it10_jupiter_predict_exec.py`).

| # | Cause | Réponse | Oracle |
|---|---|---|---|
| O-077 | `/execute` ambigu suivi d'un nouvel ordre : double achat | Un ordre à la fois ; jamais de second `/orders` ni de second `/execute` ; ambigu = relecture du statut ; statut absent ou illisible au délai = kill switch, CRITICAL, arrêt de la plateforme | IT-10 (délai puis rempli ; 500 puis statut illisible ; délai sans atterrissage) |
| O-078 | `Success` de `/execute` pris pour un fill : positions fausses | Fill seulement au statut `filled`, aux montants de `/history` | IT-10 (9,110429 contrats réels, pas 9,138461 estimés) |
| O-079 | Unités fausses (micro-USD, micro-contrats, 6 décimales de l'USDC) | Conversions en `Decimal` à un seul endroit ; précisions des instruments à 6 | IT-10 (`depositAmount` 6000000, `contractsMicro` 4000000) ; IT-09 (précisions) |
| O-080 | Vente partielle traitée comme « tout fermer », ou l'inverse | Inférieure : `POST /orders` ; égale : `DELETE /positions/{pk}` ; supérieure : refus | IT-10 |
| O-081 | Position inconnue de BroTrading (achat dans l'interface de jup.ag) ou divergente | Position de la plateforme lue au moment de vendre ; positions journalisées à la connexion | IT-10 (position de 20 contrats déjà détenue) |
| O-082 | Pas de prix limite : le prix bouge entre la décision et l'exécution | Refus avant signature si l'écart estimé ou le prix plafond de l'ordre dépasse `risk.max_slippage_bps` | IT-10 (écart 120 bps ; plafond 0,70 contre une demande à 0,65) |
| O-083 | Achat sous 5 USD : refus de l'API après coup, ou essais en boucle | Refus local (règle de forme, papier = live), sans appel HTTP | IT-10 ; IT-05 |
| O-084 | Signature d'une transaction piégée (autre marché, autre côté, wallet non signataire) | Contrôles de la réponse avant de signer ; sinon rien n'est signé | IT-10 (`foreign`, `wrong_market`) |
| O-085 | Trading suspendu ou marché fermé : ordres perdus | `GET /trading-status` avant chaque ordre ; refus net | IT-10 (`trading_active: false`) |
| O-086 | Fuite de `x-api-key` ou de la clé privée | En-tête seulement, masque des journaux | IT-09, IT-10 |
| O-087 | Quota dépassé : N marchés × (pricing + carnet) | Limiteur par plateforme (1 req/s avec la clé par défaut), `Retry-After` et recul repris du lot 3, une lecture par marché pour les deux côtés | IT-09 (429 avec `Retry-After`) |
| O-088 | Doublure fidèle à la spec bêta mais pas à l'API réelle (clés `true`/`false` contre `yes`/`no` du carnet, sens de `Failed`, 404 précoce du statut) | Lecture de `yes_dollars`/`no_dollars`, présents dans la spec et la doc ; preuve réelle par un premier achat de 5 USD, geste de l'humain. **Non accommodée localement** : le proxy refuse `api.jup.ag` | — (GESTES_PROD) |
| O-089 | Papier impossible sur une option binaire achetée en USD | Essai du 2026-12-03 : 10 USD → 23,81 contrats à 0,42 dans le Sandbox au comptant ; papier en USDC | IT-09 (achat puis vente en papier) |
| O-090 | Marché résolu gagnant jamais encaissé | **Non accommodée** dans ce lot : l'encaissement (`claim`) se fait dans jup.ag ; écrit dans le README (lot 8) | — |

## Relectures indépendantes du lot 3 et des correctifs du lot 2 (rapports reçus à 2026-12-03T01:13Z et 01:19Z)

Verdicts :
- **lot 3** (Jupiter Swap, `7753461`) : « non conforme ». Trois bloquants, quatre majeurs, onze mineurs ; 10 mutants survivants sur 17. Rapport : scratchpad de la session, `review_lot3.md`.
- **correctifs du lot 2** (`7fbd9c8`) : « conforme avec réserves ». Aucun bloquant, cinq majeurs (N1 à N5), sept mineurs (N6 à N12) ; 10 mutants survivants sur 24 lancés (M25 à M28 non terminés). Rapport : `review_lot2_fix.md`, scripts sous `review-lot2-fix/`.

### D-024 · Renfort des lots 2 et 3 avant la suite · acceptée par délégation · 2026-12-03T01:32Z
- **Constat** : les deux relectures trouvent des chemins réalistes où une seule intention part en plusieurs swaps (B1 à B3), où le wallet signe une transaction qu'il n'a pas inspectée (M1), et où `kill --flatten` ne liquide jamais en live (M4 = N1). Ces défauts touchent R-001 (perte d'argent réel) : ils passent avant Kalshi et Polymarket, qui réutiliseraient les mêmes schémas.
- **Décision** :
  - deux nouveaux fichiers d'oracles, sans toucher aux oracles gelés : `tests/acceptance/test_d024_renfort_lot3.py` (Jupiter Swap, et la parité JUPPRED quand elle s'applique) et `tests/acceptance/test_d024_renfort_lot2.py` (stratégies, risque, journal) ;
  - les doublures gelées ne changent pas : les cas nouveaux passent par des sous-classes définies dans les fichiers d'oracles ;
  - chaque fichier est écrit d'abord, montré rouge sur le code actuel, puis gelé (sha256 dans `FEATURES.json`, ajouté à la vérification de IT-04 à IT-08 et IT-10) ;
  - les correctifs suivent, en deux chantiers aux fichiers disjoints : adaptateurs Jupiter et JUPPRED (`venues/jupiter*/`, `config.py`, `markets.py`) d'un côté ; stratégies, risque, journal, nœud (`strategies/`, `risk.py`, `logs.py`, `node.py`, `cli.py`) de l'autre.
- **Lignes de conduite fixées ici** :
  - **un ordre à la fois, visible** : un adaptateur live accepte l'ordre dès sa prise en charge (identifiant provisoire), refuse net un second ordre tant que le premier est en vol, et les stratégies intégrées comptent aussi les ordres en vol ;
  - **après l'envoi, jamais de rejet net** : dès le premier `/execute`, toute issue qui n'est pas un succès lisible ou un échec certain (non diffusé, ou atterri en échec) passe par le statut inconnu (kill switch, CRITICAL) ; après un premier envoi ambigu, seul un succès conclut ;
  - **une trace durable avant l'envoi** : `<données>/inflight/<plateforme>.json` (requestId, signature si connue, ordre, heure), effacée à l'issue connue ; présente au démarrage, elle pose le kill switch avec un CRITICAL ;
  - **sous kill switch, un adaptateur au comptant laisse passer les ventes** (elles ne peuvent que réduire une position tenue) ; il refuse toujours les achats, et tout ordre après un statut inconnu ;
  - **inspection de la transaction avant signature** : toute instruction qui reçoit le wallet doit viser un programme connu (Compute Budget, System, ATA, Token, Token-2022, Memo, Jupiter v6, moteur JupiterZ, plus `venues.jupiter.extra_programs`) ; virements System et créations de compte payés par le wallet bornés (montant d'entrée en SOL, plus 0,01 SOL) ; `Approve`, `SetAuthority` et `CloseAccount` vers un tiers refusés ;
  - **limite admise (JUPPRED)** : le programme de Jupiter Prediction n'est pas documenté (seul l'émetteur Forecast l'est). L'adaptateur applique les bornes System et Token, journalise les programmes vus, et ne peut pas refuser un programme inconnu. Le reste du risque (un programme appelé qui détourne la signature) est couvert seulement par la confiance TLS en `api.jup.ag`. La simulation avant signature (`simulateTransaction`) est la vraie parade : travail futur, noté au rapport final ;
  - **liquidation** : trois rejets de suite sur un instrument arrêtent la liquidation de cet instrument avec un CRITICAL « liquidation impossible : <raison> ».
- **Coût de retour** : moyen. Les correctifs touchent le chemin d'exécution ; chaque comportement est tenu par un oracle nommé ci-dessous.

| Id | Source | Constat | Traitement | Oracle |
|---|---|---|---|---|
| O-091 | lot 3 B1 | Ordre en vol invisible : plusieurs swaps pour une intention | Accepté dès la prise en charge, second ordre refusé net, stratégies intégrées comptent `orders_inflight_count()` | D-024 lot 3 (`/execute` lent : un swap) |
| O-092 | lot 3 B2 | Réponse « définitive » crue après un envoi ambigu | Seul un succès conclut après un envoi ambigu ; sinon statut inconnu | D-024 lot 3 (`timeout`→`failed:-2003`, `500`→`400`) |
| O-093 | lot 3 B3 | Exception après l'envoi classée « avant envoi » | Marque « envoyé » avant le premier `/execute` ; après elle, toute exception passe par le statut inconnu ; référence locale au client HTTP | D-024 lot 3 (montant illisible après succès) |
| O-094 | lot 3 M1 | Transaction signée sans inspection | Inspection des instructions (programmes connus, bornes System et Token) ; JUPPRED : bornes seulement (limite admise ci-dessus) | D-024 lot 3 (virement de 1 SOL ajouté : refus) |
| O-095 | lot 3 M2 | Échec on-chain connu, 429 ou code pré-envoi non listé posent le kill switch | `Failed` avec signature et code programme positif, et -1007, -4, -5 : définitifs au premier envoi ; 429 persistant sur `/execute` au premier envoi : rien n'est parti, rejet sans kill | D-024 lot 3 (`failed:6001`, 429 ×8) |
| O-096 | lot 3 M3 | Arrêt pendant `/execute` : ni kill, ni trace, ordres envoyés après l'arrêt | Trace `inflight/`, refus après la demande d'arrêt, ordre en vol à l'arrêt = statut inconnu | D-024 lot 3 (arrêt pendant un `/execute` long, puis redémarrage) |
| O-097 | lot 3 M4, lot 2 N1 | `kill --flatten` ne liquide jamais en live ; boucle de rejets sans fin | Ventes permises sous kill dans les adaptateurs au comptant ; trois rejets de suite arrêtent la liquidation d'un instrument (CRITICAL) | D-024 lot 3 (vente envoyée) et lot 2 (abandon après trois rejets) |
| O-098 | lot 3 m1, M17 | `x-ratelimit-reset` ignoré, `Retry-After` non réellement testé | `x-ratelimit-reset` lu (horodatage Unix), `Retry-After` en repli ; partagé avec JUPPRED | D-024 lot 3 (reset à +3 s ; `Retry-After: 3`) |
| O-099 | lot 3 m2, m5, m10, m11 | Signature `1111…` des routes RFQ ; soldes en flottant ; tâches non attendues ; raison de rejet non masquée pour le journal Rust | Signature par défaut écartée ; `Money` depuis la chaîne ; tâches attendues à la déconnexion ; raisons masquées avant Nautilus | D-024 lot 3 (solde à 9 décimales exact) |
| O-100 | lot 3 m3, m8, m9 | Une seule resoumission ; fill aux montants cotés ; débit jusqu'à 50 req/s sans avertissement | Gardés (contrat D-021), écrits au README ; avertissement au-delà de 1 req/s ; relecture des soldes après chaque fill | — (README, lot 8) |
| O-101 | lot 3 m4 | O-059 sans test | Gelé : RPC en panne au démarrage, aucun `/order` | D-024 lot 3 |
| O-102 | lot 3 m6, m7 | Devise Nautilus écrasée, mint en double, `markets` propose un jeton non vérifié | Symbole déjà connu de Nautilus (hors SOL et USDC intégrés) ou mint en double : config refusée ; `markets` préfère `isVerified` et refuse une clé qui masque un jeton intégré | D-024 lot 3 |
| O-103 | lot 3 mutants M01 à M11, M17 | 10 survivants | Un cas par mutant dans le renfort lot 3 | D-024 lot 3 |
| O-104 | lot 2 N2 | `logging.basicConfig()` d'une stratégie affiche les secrets en clair | Masquage à la création de l'enregistrement (`setLogRecordFactory` : message, arguments et trace) | D-024 lot 2 |
| O-105 | lot 2 N3, N7, N8 | Réentrance d'un crochet hors cadre ; minuteries et formes de crochets non encadrées | Réentrance encadrée (suspension et `try`), annulations hors du `except` ; minuteries : aide encadrée et doc ; formes rares : doc | D-024 lot 2 |
| O-106 | lot 2 N4, N5 | PnL du jour : latent mesuré depuis le coût d'achat ; papier et live partagent le même fichier | Référence du latent remise à la marque du jour au changement de jour ; un fichier de PnL par mode | D-024 lot 2 |
| O-107 | lot 2 N6, N10, N11 | `positions.json` corrompu écrasé en silence ; SIGTERM précoce et SIGHUP ; poussière d'arrondi après `close` | Fichier mis de côté, kill switch en live, valeurs non finies refusées ; gestionnaires posés dès `run_node`, SIGHUP traité ; `position − en vol` arrondi avant l'arrondi vers zéro | D-024 lot 2 |
| O-108 | lot 2 N9, N12, mutants M06, M07, M10, M11, M12, M18, M19, M21, M22, M23 | Plafond contourné par le chemin direct ; limites de la liquidation ; 10 survivants | N9, N12 : README (lot 8) et pré-mortem des lots 5 et 6 ; un cas par mutant dans le renfort lot 2 | D-024 lot 2 |

#### Exécution de D-024 (2026-12-03T02:08Z)
- **Écart à la décision** : les doublures hostiles ne sont pas des sous-classes dans les fichiers d'oracles, mais dans deux nouveaux fichiers de fixtures (`tests/fixtures/jupiter/jupiter_hostile.py`, `tests/fixtures/jupiter_predict/jupiter_predict_hostile.py`), gelés avec eux. Les doublures gelées des lots 3 et 4 ne changent pas : le principe tient, seul l'emplacement diffère (lisibilité des oracles).
- **Gel** : lot 2, 27 cas, 16 rouges et 11 gardes sur `30871c8` ; lot 3, 41 cas, 28 rouges et 13 gardes sur `2bfa908`. Empreintes notées avant tout correctif, inchangées après (`.ahhh/run/tmp/d024/`). Seul changement entre la preuve rouge et le gel du lot 3 : mise au style (ruff format, f-strings au lieu de `%`), sans changement de sens.
- **Ajout au rattachement prévu** : IT-07 et IT-10 lancent seulement leurs cas du lot 3 (`-k`), IT-08 tout le reste, pour ne pas lancer trois fois un fichier de 9 minutes.

| Id | Source | Constat | Traitement | Oracle |
|---|---|---|---|---|
| O-109 | D-024 lot 3, oracle « un seul swap en vol » rouge après le premier correctif | Nautilus 2.0 attend la fin de `_submit_order` avant la commande suivante : un swap attendu dans `_submit_order` laisse les ordres suivants s'empiler sans rejet, puis partir un à un, y compris après « arrêt du nœud » (11 swaps après l'arrêt dans l'essai) | Le swap (Jupiter) et l'ordre (JUPPRED) tournent dans leur propre tâche ; `_submit_order` rend la main aussitôt, un ordre arrivé pendant ce temps est rejeté net ; la tâche est annulée à la déconnexion (statut inconnu si l'envoi a eu lieu, rejet sinon). **Règle pour tout adaptateur à venir (Kalshi, Polymarket)** : jamais d'attente longue dans `_submit_order` | D-024 lot 3 (`never_has_two_swaps_in_flight`, mutant N8 qui remet l'attente) |

### D-025 · Marque d'autorisation dans l'oracle gelé du lot 3 · acceptée par délégation · 2026-12-03T02:10Z
- **Constat** : `secret_scan.py --staged` signale `test_d024_renfort_lot3.py:439` (« secret affecté en clair ») : la clé d'API factice « jup-doublure-cle » passée au client HTTP de la doublure. Le scanner a raison sur la forme ; l'affaiblir serait pire.
- **Décision** : la ligne reçoit la marque prévue par le scanner (`# secret-scan: allow clé factice de la doublure`) et l'appel passe sur quatre lignes pour tenir dans 110 caractères. Aucun changement de sens : mêmes arguments, mêmes assertions. Nouvelle empreinte `f287dfc5…c851` dans `FEATURES.json` (ancienne `90ce4e6c…c173`), copie dans `.ahhh/run/tmp/d024/`.
- **Relecture isolée** : le diff de l'oracle (4 lignes) est remis au relecteur indépendant du lot 4 et de D-024.
- **Coût de retour** : nul.

## Lot 5 (Kalshi) : conception et pré-mortem

### D-026 · Contrat de l'adaptateur Kalshi · acceptée par délégation · 2026-12-03T02:26Z
- **Source** : fiche `scratchpad/lot5/API_KALSHI.md` (agent de lecture, 2026-12-03), tirée du code Rust de Nautilus `c448352` (lu, jamais recopié). Elle confirme D-012 pour les ordres (`POST /portfolio/events/orders`, `side` bid/ask du carnet YES, `price` YES en dollars à 4 décimales, LIMIT seulement, signature RSA-PSS SHA-256) et le complète.
- **Décision** :
  - **Instruments** : on garde D-012, deux `BinaryOption` en USD par ticker, `<ticker>-YES.KALSHI` et `<ticker>-NO.KALSHI` (Nautilus n'en fait qu'un ; c'est un choix de modèle, pas une contrainte de l'API). Prix au pas de 0,0001, quantités au pas de 0,01 (contrats fractionnaires de Kalshi).
  - **Correspondance** : acheter YES à p = `bid` p ; vendre YES à p = `ask` p ; acheter NO à q = `ask` 1 − q ; vendre NO à q = `bid` 1 − q. `count` en chaîne (2 décimales au plus), `price` en chaîne à 4 décimales, `exchange_index` du marché, `subaccount` 0, `self_trade_prevention_type` `taker_at_cross`, `client_order_id` = identifiant Nautilus.
  - **Cotations** : carnet `GET /markets/{ticker}/orderbook` (bids YES et bids NO). YES : bid = max(yes), ask = 1 − max(no) ; NO : bid = max(no), ask = 1 − max(yes) ; tailles des niveaux. Un côté vide (`[]`, `null`, absent) : pas de cotation pour l'instrument concerné.
  - **Position longue seulement, par instrument** : une vente ne dépasse jamais la quantité tenue (pas de vente à découvert binaire, qui engagerait 1 − p) ; un achat sur le côté opposé d'une position tenue est refusé (Kalshi nette YES et NO). Contrôle dans la stratégie, avant les règles : même verdict en papier et en live (`OrderShape` reçoit la position tenue et celle du côté opposé).
  - **`take` sur une plateforme à ordres limites** : ordre limite **IOC** au prix opposé de la cotation (« exécutable tout de suite ») ; non exécuté, il est annulé, jamais laissé au repos (N12). Une vente IOC part avec `reduce_only` (permis par Kalshi seulement en IOC) : Kalshi ne peut pas retourner la position. `limit()` reste GTC, documenté.
  - **Hôtes** : la lecture publique (papier, `markets kalshi`) passe par la production, sans clé ni signature (données réelles, aucune écriture). En live, données et ordres suivent `environment` : démo par défaut, production seulement avec `mode: live` et `environment: production`.
  - **Clés** : identifiant de clé par le coffre (`kalshi_api_key_id`) ; clé privée PEM par `venues.kalshi.private_key_path` (fichier hors dépôt) ou la variable `BROTRADING_KALSHI_PRIVATE_KEY`, jamais par le coffre (O-009). Exigées en live seulement. RSA (PKCS#1 ou PKCS#8) ou Ed25519 ; clé chiffrée refusée avec un message clair. Les deux valeurs sont masquées dans les journaux.
  - **Signature** : `KALSHI-ACCESS-KEY`, `KALSHI-ACCESS-TIMESTAMP` (ms), `KALSHI-ACCESS-SIGNATURE` (Base64) ; message `timestamp_ms + METHODE + chemin complet` (préfixe `/trade-api/v2` inclus, query exclue) ; RSA-PSS, SHA-256, MGF1-SHA-256, sel de 32 octets. Seuls les endpoints `/portfolio/*` sont signés.
  - **Envoi (lignes de conduite D-024, O-109)** : chaque envoi tourne dans sa tâche ; un ordre arrivé pendant un envoi est rejeté net ; l'ordre est accepté dès la prise en charge. Le `POST` part une seule fois. Une issue ambiguë (délai, 5xx, réponse illisible, code inconnu) se résout par `GET /portfolio/orders?ticker=…` sur le `client_order_id` : trouvé, l'ordre est suivi ; absent de deux lectures réussies, il est rejeté ; lecture impossible, statut inconnu (kill switch, CRITICAL, plus aucun ordre Kalshi). Un refus certain (HTTP 400, 401, 403, 404, 409, 422, 429) est un rejet net, sans kill switch.
  - **Suivi** : à chaque intervalle, `GET /portfolio/orders/{id}` pour chaque ordre ouvert ; nouveaux fills lus par `GET /portfolio/fills?order_id=…`, dédoublonnés sur `fill_id` ; prix du fill dans les termes de l'instrument (`no_price_dollars` pour NO), frais `fee_cost` en USD. `canceled` après les fills = annulation.
  - **Annulation** : `DELETE /portfolio/events/orders/{id}?subaccount=0&exchange_index=E&market_ticker=T` ; l'identité de la réponse n'est pas crue (défaut documenté) : l'état se confirme par `GET /portfolio/orders/{id}`.
  - **Compte et réconciliation** : solde `balance_dollars` (USD), positions `position_fp` signé (YES = max(n, 0), NO = max(−n, 0)), rapports d'ordres au repos, de fills récents et de positions pour la réconciliation du démarrage ; un ordre au repos trouvé au démarrage est signalé (WARN). Lecture impossible au démarrage : aucun ordre Kalshi.
  - **Sous kill switch** : achats refusés, ventes permises (elles réduisent une position tenue).
  - **Débit** : 10 requêtes/s par défaut (`max_requests_per_sec`) ; un 429 de lecture recule, un 429 d'écriture est un rejet.
  - **`markets kalshi <recherche>`** : marchés ouverts (`GET /markets?status=open`, pages par `cursor`, au plus 5 pages), filtrés sur le ticker et les titres ; affiche ticker, titre, prix et l'extrait de config.
- **Hors périmètre** : WebSocket, modification d'ordre (amend, decrease), lots d'ordres, règlement des marchés (une position réglée disparaît chez Kalshi ; le registre du PnL la garde jusqu'à la vente refusée, dit au README).
- **Coût de retour** : moyen (adaptateur remplaçable par le nœud dédié de D-012 K-D).

### O-122 · Écart mesuré à la doublure sous charge · ouvert, surveillé · 2026-12-03T02:45Z
- **Constat** : `verify --full` (02:11Z → 02:39Z) lancé pendant que le relecteur indépendant rejouait des mutants : un cas de débit d'IT-09 a mesuré 4 ms entre deux requêtes (limite 40 ms). Rejoué seul : 3/3 verts ; `verify --item IT-09` vert.
- **Analyse** : le limiteur (`RateLimiter.wait`, sous verrou) pose `_next` sur l'heure réelle après le sommeil ; l'oracle note l'heure à l'arrivée dans la doublure, après les `await` internes de httpx. Une boucle saturée retarde une requête plus que la suivante : l'écart mesuré se resserre sans que l'envoi viole le débit.
- **Parade** : ne jamais lancer une vérification complète en même temps qu'un travail lourd (relecteur, mutants) ; la vérification de G7 se rejoue sur une machine au repos. Si le cas retombe au repos : vrai défaut, à corriger dans le limiteur.

### D-027 · Suites de la relecture du lot 4 et de D-024 · acceptée par délégation · 2026-12-03T03:00Z
- **Source** : relecteur indépendant neuf, `scratchpad/review_lot4.md` (verdict « conforme avec réserves » : 3 majeurs, 12 mineurs, 11 mutants survivants sur 24), tests de relecture `scratchpad/review-lot4/copy/tests/review/`.
- **Décision** : tout ce qui touche l'argent est corrigé avant le lot 6, oracle gelé d'abord, puis le code (rouge prouvé et commité seul, recommandation D-025 du relecteur).
  - **M1** (liquidation abandonnée sur ses propres rejets « déjà en cours ») : `_bro_flatten_step` ne soumet pas de tranche sur une plateforme qui a déjà un ordre ouvert ou en vol ; un rejet « occupé » ne compte pas comme échec. Oracle : liquidation live en plusieurs tranches, `/execute` lent, deux instruments.
  - **M2** (JUPPRED : `Failed` ou 4xx après `/execute` = rejet net sans relecture) : D-024 fait foi, « après l'envoi, jamais de rejet net ». La signature (wallet seul signataire) est écrite dans la trace avant l'envoi. Sur `Failed` ou 4xx : relecture de `getSignatureStatuses` jusqu'à `lastValidBlockHeight` (`getBlockHeight`) : atterrie et réussie = suivi du statut et fill ; atterrie en échec = rejet net ; non atterrie après expiration du blockhash = rejet net (elle ne peut plus atterrir) ; lecture impossible = statut inconnu, kill switch. `partiallyfilled` puis `failed` : fill partiel émis depuis `/history`, sinon statut inconnu. **IT-10 `[failed]` et `[400]` rouverts** : l'oracle exige cette relecture (doublure RPC étendue par sous-classe, la doublure gelée ne change pas) ; relecture isolée du seul diff des tests.
  - **M3** (inspection) : Compute Budget décodé (limite × prix) et compté dans la sortie SOL du payeur, comparé à `prioritizationFeeLamports` ; virement Token signé par le wallet accepté seulement depuis le compte source attendu (ATA du mint d'entrée), tout autre refusé ; `CreateAccount` compté.
  - **Mineurs** : m1 kill switch relu juste avant l'écriture de la trace ; m2 trace gardée après un statut inconnu ; m3 contrôles de forme avant toute requête ; m4 `markets` masque la clé ; m5 masque sûr même si `getMessage` lève ; m6 signature dans la trace JUPPRED et chemin de la trace dans le CRITICAL ; m7 programmes vus en INFO ; m8 `fsync` du fichier et du dossier (trace, KILL) ; m9 cotation de référence JUPPRED trop vieille refusée ; m11 PnL papier illisible : CRITICAL et arrêt du papier, sans le KILL commun ; m12 `orderCostUsd` au-delà du dépôt refusé. m10 : au README (lot 8).
  - **Oracles** : parité JUPPRED (un ordre à la fois, kill achat refusé et vente permise, trace au démarrage, trace illisible), pièges à la limite exacte des bornes avec assertion de la raison, ML2 (« de suite »), ML5 (poussière à la liquidation), ML7.
- **Exécution** : un agent en worktree pour Jupiter, JUPPRED, `solana_tx`, `logs`, `risk`, `inflight` et la liquidation de `strategies/base.py` ; la session principale garde `markets.py` (m4) et le reste de `base.py` (lot 5). Fusion, puis relecture isolée du diff des tests d'IT-10.
- **Coût de retour** : faible (correctifs locaux, oracles additionnels).

### D-028 · Précisions d'implémentation de l'adaptateur Kalshi · acceptée par délégation · 2026-12-03T03:20Z
- **Source** : mise au vert d'IT-12 et IT-20 (oracles gelés, inchangés), écarts constatés pendant le code.
- **Décision** :
  - **Contrôles avant l'acceptation** : statut du marché et grille `price_ranges` sont lus à la connexion puis toutes les 60 s, et vérifiés sans attente dans `_submit_order`, avant `accepted`. Un refus arrive donc avant que la stratégie n'enchaîne (IT-20 « hors grille » : sinon le second ordre part pendant le premier et tombe sur « déjà en cours »). Kalshi refuse de toute façon un ordre sur un marché fermé entre deux relectures (400, rejet net).
  - **Réconciliation** : rapports Nautilus vides, comme JUPPRED ; au démarrage, solde (`balance_dollars`, le plus petit des shards des marchés déclarés), positions et ordres au repos sont **journalisés** (WARN pour un ordre au repos), jamais injectés. Un rapport d'ordre externe ferait apparaître dans le cache un ordre que la stratégie pourrait annuler, et un rapport de position contredirait le registre du PnL. Écart à D-026 (« rapports … pour la réconciliation »), assumé.
  - **Ordres au repos au démarrage** : une seule lecture (pas de reculs) : un simple signalement ne retarde pas la connexion.
  - **Suivi** : fills relus quand `fill_count_fp` augmente, et toutes les 3 s tant qu'un ordre partiellement rempli reste ouvert (filet contre un fill listé en retard ; IT-20 doublons).
  - **Issue ambiguë** : première lecture à +1 s, puis toutes les 1,5 s ; absent de deux lectures réussies = rejet ; aucune conclusion à +6 s = statut inconnu.
  - **Prix de référence NON** : si la cotation NON manque encore, il est tiré de la cotation OUI (NON = 1 − OUI : même carnet), règle `complementary` de Kalshi. Sans cela, une stratégie qui enchaîne sur le fill du OUI en papier trouve « aucune cotation » pour le NON publié une milliseconde plus tard.
  - **`cancel_order`** : `BroStrategy.cancel_order` accepte l'ordre, son `client_order_id` ou ce texte (Nautilus 2 n'accepte que l'identifiant).
  - **Messages** : l'adaptateur dit « exécuté en entier » ; « ordre rempli » reste le message du bot, une fois par fill.
- **Coût de retour** : faible (local à l'adaptateur et à deux méthodes de la stratégie de base).

### Pré-mortem du lot 5 (2026-12-03T02:26Z)
« Le lot 5 a échoué, voici pourquoi » :
| Id | Scénario | Parade | Oracle |
|---|---|---|---|
| O-110 | Un `POST` sans réponse est renvoyé : deux ordres pour une intention | `POST` unique ; résolution par `client_order_id` ; jamais de second `POST` | IT-20 ambigu ×3 |
| O-111 | Vendre YES sans le tenir ouvre une exposition NO (perte possible 1 − p par contrat) ; acheter NO en tenant YES ferme YES au lieu d'ouvrir NO | Position longue seulement par instrument, refus avant l'envoi, papier et live ; `reduce_only` sur les ventes IOC | IT-20 (vente à découvert, côté opposé, papier et live) |
| O-112 | Prix NO envoyé tel quel au lieu de 1 − q, ou fill NO lu au prix YES : PnL et ordres faux | Table de correspondance ; fill au `no_price_dollars` | IT-20 (corps et fills NO) |
| O-113 | Ordre de liquidation au repos jamais reprix (N12) | `take` en IOC | IT-20 (`time_in_force` IOC, `reduce_only`) |
| O-114 | Production touchée sans le vouloir | Hôte par mode et `environment` ; papier sans signature | IT-12 (hôtes) |
| O-115 | Clé privée ou identifiant dans un journal | Masque ; aucun en-tête journalisé | IT-12, IT-20 |
| O-116 | Signature refusée en live (préfixe, query, sel) | Vecteurs vérifiés par la clé publique, chemin complet, query exclue | IT-12 (signature), IT-20 (doublure qui vérifie) |
| O-117 | Réponse d'annulation d'un autre ordre crue | Confirmation par `GET /portfolio/orders/{id}` | IT-20 |
| O-118 | Fill compté deux fois | Dédoublonnage `fill_id` | IT-20 |
| O-119 | Ordres empilés derrière un envoi lent, partis après l'arrêt (O-109) | Tâche par envoi, rejet net | IT-20 (envoi lent) |
| O-120 | Ordre au repos laissé par une course précédente, ignoré | Réconciliation et WARN au démarrage | IT-20 |
| O-121 | Prix hors de la grille du marché, ou marché inactif : rejet opaque de Kalshi | Contrôle de `price_ranges` et du statut avant l'envoi, message clair | IT-20 |

### D-029 · Contrat de l'adaptateur Polymarket · acceptée par délégation · 2026-12-03T04:05Z
- **Sources** :
  - fiche `preuves/lot6/API_POLYMARKET.md` : agent de lecture, SDK `polymarket-client` 0.20.0 installé, code Rust de Nautilus au tag `v2.0.0rc10` ;
  - essai `preuves/lot6/spike_pm.py` : le client de données Rust de Nautilus, pointé sur un faux serveur local (Gamma `/markets/keyset` et WebSocket `/ws/market`), charge les deux instruments (BinaryOption, pUSD, précision 4, pas 0,01, tailles à 6 décimales) et publie les cotations ; une limite y est acceptée puis annulée sur la Sandbox, solde 1000 pUSD, en 8 s ;
  - sonde `preuves/lot6/sdk_spike.py` : séquence réelle de `SecureClient.create` sur une doublure HTTP, de bout en bout.
- **Décision** :
  - **Instruments** : ils sont déclarés par leur identifiant Nautilus `<condition_id>-<token_id>.POLYMARKET` dans `venues.polymarket.instruments`. Un identifiant de condition fait `0x` + 64 hexadécimaux ; un jeton, de 1 à 78 chiffres. Les doublons sont refusés. Les identifiants se copient depuis `markets polymarket`. Le même `PolymarketInstrumentProviderConfig(load_ids=…)` sert aux données et à l'exécution : c'est le seul périmètre de réconciliation (DOC:3363).
  - **Données** : le client Rust de Nautilus sert en papier comme en live. Il est public et sans clé.
    - Un instrument déclaré introuvable est signalé par un WARN, et le reste tourne.
    - Les tests font tourner ce client contre un faux serveur local (HTTP et WebSocket). Les adresses sont injectées par `brotrading.venues.polymarket.ENDPOINTS`, point d'injection de test comme `net.TRANSPORT`. Vide, Nautilus prend ses hôtes de production.
  - **Papier** : Sandbox, compte CASH en pUSD, solde `paper.starting_balance_usd`, frais par `PolymarketFeeModel` (tirés de `info.fee_schedule` de l'instrument, comme en live).
  - **Live** :
    - `PolymarketExecutionClientFactory`, compte `POLYMARKET-001` ;
    - `signature_type` vaut `eoa`, `proxy`, `safe` ou `deposit`, `deposit` par défaut (Deposit Wallet des comptes ouverts depuis mai 2026, DOC:157) ;
    - `funder` : exigé et distinct du signataire, sauf en `eoa`, où il est absent ou égal au signataire (`execution/mod.rs:279-310`) ;
    - clé EVM du wallet, identifiants L2 du coffre (`polymarket_api_key`, `polymarket_api_secret`, `polymarket_passphrase`).
    - Chaque champ est passé explicitement. Avant la construction du nœud, les variables `POLYMARKET_*` sont retirées de l'environnement du processus, avec un WARN : Nautilus les lirait en silence pour tout champ absent (`credential.rs:344-391`).
    - Délai de déconnexion et délai après l'arrêt : 30 s (DOC:836-838).
  - **Forme d'ordre** (mêmes règles en papier et en live) :
    - LIMIT seulement. MARKET est retiré : un achat au marché exige une quantité en pUSD et une durée IOC ou FOK, ce que la Sandbox ne reproduit pas. `take` devient une limite IOC au prix opposé, comme pour Kalshi. **Révise O-013** (« MARKET BUY en quote »).
    - Le prix est sur la grille `price_increment` de l'instrument et dans [pas ; 1 − pas] (`order_builder.rs:508-530`).
    - Un achat porte sur au moins `info.min_order_size` parts. Un achat immédiat (IOC ou FOK) engage au moins 1 pUSD (DOC:965-973). La vente d'un reste plus petit que le minimum reste permise : c'est Polymarket qui tranche.
    - Position longue seulement : une vente ne dépasse pas ce qui est tenu, moins les ventes en vol.
    - Pas de `reduce_only`, que Nautilus refuse sur LIMIT (`order_builder.rs:290-294`) ; il n'est posé que sur les plateformes qui l'acceptent (Kalshi).
    - Tenir les deux issues d'un marché est permis : pas de règle de côté opposé, à la différence de Kalshi.
  - **`markets polymarket <recherche>`** :
    - Gamma `GET /public-search` en httpx (doublure `net.TRANSPORT`), sans clé.
    - Marchés ouverts seulement : `active`, non `closed`, `acceptingOrders`.
    - Pour chaque issue : `instrument_id` copiable, prix, et l'extrait de config. Le jeton vient de `positionIds` pour `version: v2`, de `clobTokenIds` pour `v1` ; les autres versions sont ignorées (DOC:19-22).
  - **`polymarket setup`** : SDK officiel, `SecureClient.create(private_key, wallet=funder ou None)`.
    - Une seule confirmation, avant tout appel. La création des identifiants L2 est une écriture distante : `POST /auth/api-key`, avec repli sur `GET /auth/derive-api-key` si la réponse est 400.
    - Ensuite : identifiants rangés dans le coffre, jamais affichés ; funder et type affichés avec l'extrait de config ; état des approbations lu (`get_trading_approvals_state`) et affiché.
    - **Ni déploiement du Deposit Wallet, ni envoi d'approbations.** Le SDK les ferait par le relais sans gaz, qui exige une clé Builder ou Relayer (sonde : `UserInputError`). polymarket.com les fait à la première connexion du wallet et à l'activation du trading, et le message le dit.
    - Précision du critère 4 de `LOT-6.md` : la seule écriture distante de `setup` est confirmée ; les deux autres reviennent à l'humain (`GESTES_PROD`).
- **Coût de retour** : faible à moyen. Le changement reste local à `venues/polymarket/`, aux règles et à deux lignes de la stratégie de base.

### Pré-mortem du lot 6 (2026-12-03T04:05Z)
« Le lot 6 a échoué, voici pourquoi » :
| Id | Scénario | Parade | Oracle |
|---|---|---|---|
| O-123 | Identifiants lus en silence dans des variables `POLYMARKET_*` laissées par un autre outil : mauvais compte | Champs passés explicitement ; variables retirées avec un WARN | IT-11 |
| O-124 | `funder` ou type faux : ordres refusés ou fonds introuvables | Forme validée ; distinct du signataire hors `eoa` ; `setup` affiche l'extrait juste | IT-11, IT-19 |
| O-125 | Clé EVM, secret L2 ou passphrase dans un journal, un `repr` ou la sortie de `setup` | Masque ; champs masqués de Nautilus ; jamais affichés | IT-11, IT-19 |
| O-126 | `setup` écrit à distance sans confirmation (clé, déploiement, approbations) | Confirmation avant `create` ; ni déploiement ni approbation | IT-19 (aucun `POST` sans « oui », aucun `/submit`) |
| O-127 | Prix hors grille ou taille sous le minimum : accepté en papier, refusé en live | Règles tirées de l'instrument, papier = live | IT-11 |
| O-128 | Vente au-delà de la position | Position longue seulement | IT-11 |
| O-129 | Instrument v2 mal identifié (`clobTokenIds` au lieu de `positionIds`) | `markets polymarket` suit `version` | IT-11 |
| O-130 | Instrument déclaré introuvable (marché fermé, identifiant faux) : nœud arrêté | WARN, les autres instruments tournent | IT-11 |
| O-131 | Données papier tirées d'un autre chemin que le live | Même client Rust, testé contre un faux serveur | IT-11 |
| O-132 | Région bloquée (403) pendant `setup` | Message clair, rien rangé | IT-19 |
| O-133 | Deposit Wallet non déployé | Message vers polymarket.com, rien rangé, rien déployé | IT-19 |

### D-030 · Tests changés par D-027 · acceptée par délégation · 2026-12-03T04:30Z
- **Faits** (rapport de l'agent D-027, empreintes relues après la fusion `efec3f1`) :
  - `7d08e2d` retire de `test_it10_jupiter_predict_exec.py::test_definitive_failure_is_rejected_without_resubmission` les cas `{"executes": ["failed"]}` et `{"executes": ["400"]}` : depuis D-027, `Failed` et un 4xx de `/execute` ne sont plus des rejets nets (la transaction signée a pu atterrir). Leurs remplaçants, plus exigeants (lecture de la chaîne, `[failed_landed]`, `[400_landed]`, `[failed_lost]`, `[400_lost]`), sont dans `test_d027_renfort.py`.
  - `88b6956`, **après** le commit du correctif `62c494b` : M1-a et M1-b gagnent une assertion (un rejet « déjà en cours » ne suit qu'un fill, au plus un par fill). Ajout seulement ; rouge sur `49ace89` (« 1 rejets, 0 fills »), vert trois fois sur le correctif, tue les trois mutants M1 qui survivaient.
- **Décision** : les deux changements sont gardés. Le second déroge à « oracle gelé avant le code » (D-025) ; il est accepté parce qu'il n'ajoute qu'une exigence, qu'il est vu rouge sur le code d'avant et qu'il tue des mutants. Une relecture isolée du seul diff des tests (agent neuf, sans le code) juge s'ils affaiblissent quoi que ce soit.
- **Empreintes gelées** : FEATURES `oracles` (D-027 : `36b11358…`, doublures `681a54f7…`, `e5cb99d1…` ; IT-10 : `0e8b2fc3…`).
- **Aussi** : `d027_rouge.txt` déplacé de `tests/acceptance/` vers `preuves/d027/rouge.txt` ; deux `I001` préexistants dans des oracles gelés (`test_it03_modes.py`, `test_it07_jupiter_data.py`), masqués par le cache de ruff, sont exemptés nommément dans `pyproject.toml` plutôt que corrigés (les corriger changerait les oracles).
- **Coût de retour** : faible (rétablir deux cas de paramètres, retirer une assertion).

### D-031 · Implémentation de Polymarket (lot 6) · acceptée par délégation · 2026-12-03T04:31Z
- **Contexte** : le code du lot 6 met IT-11 et IT-19 au vert (34 sur 34 sur l'arbre fusionné avec D-027). Ces choix ne sont pas dictés par les oracles ; ils sont pris par délégation pour la relecture.
- **Décisions** :
  1. **Exécution live par le client de Nautilus** (`PolymarketExecutionClientFactory`), sans le « un ordre à la fois » ni la trace en vol de D-024, propres aux adaptateurs écrits pour Jupiter et Kalshi. Raisons : l'adaptateur Polymarket est tenu en amont, avec sa propre réconciliation par `client_order_id`. Les contrôles BroTrading (règles de la plateforme, limites de risque, mode) restent appliqués avant `submit_order`. Risque résiduel : un double envoi au redémarrage reste couvert par la réconciliation de Nautilus seule.
  2. **Prix exacts** (`VenueRules.exact_prices`, vrai pour Polymarket seulement). Le prix est construit tel quel (`Price(valeur, précision)`) puis refusé s'il sort de la grille. Avant, `make_price` arrondissait 0,305 à 0,30 en silence. Jupiter et Kalshi gardent l'arrondi pour ne pas changer le comportement du lot 5. Ordre des refus : `reduce_only`, bornes `[pas ; 1 − pas]`, grille, vente au-delà de la position, minimum, achat immédiat (IOC/FOK) sous 1 pUSD.
  3. **pUSD compté comme un dollar** dans les limites de notionnel : la comparaison à `USD_LIKE` se fait en majuscules.
  4. **WARN d'instrument déclaré introuvable pour toutes les plateformes** (`BroServices.declared`, rempli par `known_instruments` de chaque plateforme prête). Les autres instruments tournent. Écrit pour O-130, utile partout.
  5. **Variables `POLYMARKET_*` retirées en papier comme en live**, avec un WARN par nom et sans jamais leur valeur. Le même chemin dans les deux modes est plus simple à tester ; le papier n'en a de toute façon pas besoin.
  6. **Identifiants d'instrument `0x<64 hex>-<n>.<PLATEFORME>` non masqués** : `redact` exclut ce motif de la règle « 0x + 64 hex » et la détection de secret dans la config l'ignore. Sinon, les journaux et la config devenaient illisibles et `0x…-1.KALSHI` était refusé comme secret.
  7. **`setup` lit la confirmation sur stdin même hors terminal** : un « oui » envoyé dans un tube est un consentement explicite (c'est ainsi que les tests l'exercent). Rien d'autre que « oui » ne passe ; une fin de fichier vaut refus.
  8. **Ordre du SDK dans `setup`** : `SecureClient.create` crée la clé L2 (`POST /auth/api-key`) avant de vérifier le déploiement du wallet. Avec un Deposit Wallet non déployé, la clé existe donc chez Polymarket sans être rangée ; le prochain `setup` la retrouve (400 puis `derive-api-key`). Ce n'est pas un secret perdu, et c'est dit dans `GESTES_PROD`.
  9. **`ENDPOINTS`** dans `venues/polymarket` : point d'injection des hôtes pour les tests, vide en usage normal (même principe que `brotrading.net.TRANSPORT`).
- **Coût de retour** : faible pour 2 à 9 (local au lot). Pour 1, moyen : brancher la file D-024 sur Polymarket demande un client d'exécution propre ou une enveloppe du client Nautilus.

### Relecture indépendante du lot 5 (rapport reçu à 2026-12-03T04:35Z)
Verdict du relecteur : « conforme avec réserves », sans bloquant, avec 5 majeurs et 12 mineurs. Sur 36 mutants, 13 survivent. Rapport : `preuves/lot5/review_lot5.md` ; tests de relecture R1 à R7 : `preuves/lot5/test_review_lot5.py.txt` ; mutants : `preuves/lot5/mutants_relecteur.jsonl`. Commit relu : `2273dfb`.

### D-032 · Suites de la relecture du lot 5 · acceptée par délégation · 2026-12-03T04:37Z
- **Principe** : tout est corrigé avant le lot 7, oracles d'abord, comme pour D-027.
  - Un nouvel oracle, `tests/acceptance/test_d032_renfort.py`, avec une doublure dérivée `tests/fixtures/kalshi/kalshi_d032.py` (sous-classe ; la doublure gelée ne change pas), est vu rouge sur `903ae98` pour la raison visée, puis gelé et commité seul. Viennent ensuite les correctifs.
  - D-024 fait foi là où D-026 s'en écarte.
- **M1, issue ambiguë** (D-026 corrigée) :
  - **Rien n'est parti** (échec de connexion, `ConnectTimeout`, signature impossible) : rejet net immédiat.
  - **A pu partir** (`ReadTimeout`, erreur de protocole, 5xx, 2xx illisible ou dont le `client_order_id` diffère de celui envoyé, m2) : l'adaptateur cherche l'ordre par `client_order_id`, borné dans le temps (`min_ts` ≈ heure du POST − 60 s, ou pagination jusqu'à l'ordre). Il garde le créneau occupé et la trace `inflight` pendant au moins 30 s, plus que le délai HTTP.
    - Trouvé : l'ordre est suivi.
    - Toujours absent à la fin : **statut inconnu** (kill switch, CRITICAL, trace gardée), conforme à D-024.
  - Les cas IT-20 `[timeout_lost]` et `[500_lost]` attendaient un rejet net. Ils sont **retirés** d'IT-20 et remplacés dans le renfort par des cas plus exigeants : visible à +4 s = suivi, sans second ordre ; jamais visible = statut inconnu ; échec de connexion = rejet net. Relecture isolée du seul diff des tests (D-016).
- **M2, 409 et 404** : ce ne sont plus des refus certains. Kalshi a traité la requête, donc la relecture est fiable : trouvé = suivi ; absent de deux lectures = rejet net, avec « HTTP 409 » (ou 404) gardé dans le message. Le cas IT-20 `[409]` reste vert.
- **M3, liquidation** (`strategies/base.py`, partie liquidation) :
  - au plus une tranche par plateforme et par tour, en tournant : l'instrument tenté le moins récemment passe d'abord ;
  - un rejet « déjà en cours » (`risk.BUSY_MARK`) n'est pas compté (D-027) ;
  - un IOC de liquidation annulé sans aucun fill compte comme un échec de l'instrument. Après `FLATTEN_MAX_FAILURES`, CRITICAL et créneau libéré ;
  - deux positions Kalshi dont la première est sans contrepartie : la seconde est soldée.
- **M4, positions Kalshi** :
  - (a) à l'arrêt, l'adaptateur annule ses ordres au repos (DELETE confirmé par lecture) et fait un dernier `_sync` borné, environ 10 s au total. Tout ordre non confirmé est listé en WARN en français (« ordre resté chez Kalshi après l'arrêt : <client_order_id> ») ;
  - (b) au démarrage, chaque position Kalshi d'un marché déclaré est comparée au registre de l'adaptateur (journal D-028). En cas d'écart : CRITICAL (marché, quantité Kalshi, quantité du registre), et les achats sur ce marché sont refusés jusqu'au redémarrage ; les ventes dans la limite de la position Kalshi restent permises ;
  - (c) l'adaptateur tient la position Kalshi : lue au démarrage, puis mise à jour à chaque fill et relue avec le solde toutes les 60 s. Il refuse avant `accepted` (D-028) une vente au-delà de la position Kalshi de ce côté, nette des ventes en vol et au repos, et un achat du côté opposé à une position tenue chez Kalshi. Ces refus valent aussi sous kill switch ;
  - m3 : si positions ou ordres au repos sont illisibles au démarrage, aucun ordre jusqu'à une lecture réussie (relue toutes les 60 s), avec un WARN (D-026) ;
  - m7 : un ordre au repos dont le `client_order_id` porte le préfixe du bot est signalé « laissé par une session précédente de BroTrading », jamais touché.
- **M5, oracles des survivants**, dans le renfort :
  - M13 : résolution par `client_order_id` quand un ordre antérieur existe sur le même ticker ;
  - M14 : `cancels: ["500"]` sur un GTC au repos ;
  - M20 : trace au démarrage, sur le modèle du test R7 du relecteur ;
  - M21 : vente refusée après un statut inconnu ;
  - M24 et M25 : ordres en vol ou au repos comptés par la règle de position ;
  - M26 : fills listés après `canceled` ;
  - M07 : fills en double au-delà de la quantité ;
  - M30 : aucune valeur `KALSHI-ACCESS-SIGNATURE` reçue par la doublure n'apparaît dans la sortie ni dans `brotrading.log`, y compris en `log_level: DEBUG` ;
  - M32 : annulation pendant l'envoi, sur le modèle de R1 ;
  - M15 : achat par le chemin direct `Strategy.submit_order` sous kill, refusé par l'adaptateur.
  - M04 (grille vérifiée sur le prix NON, grille symétrique) et M19b (redondance voulue) restent survivants, assumés.
- **Mineurs** :
  - m1 : kill et arrêt relus juste après l'attente du limiteur, trace posée seulement là ;
  - m4 : annulations dans une tâche, `_cancel_all_orders` tient compte de l'ordre en vol ;
  - m6 : `exchange_index` illisible = refus clair ;
  - m8 : rejets de l'adaptateur en INFO ; un IOC non exécuté est journalisé « non exécuté (IOC) » ;
  - m9 : critère 7 de `LOT-5.md` corrigé ;
  - m10 : un seul analyseur d'identifiant ;
  - m11 : frais à la précision donnée par Kalshi ;
  - m12 : le CRITICAL de statut inconnu dit « puis redémarrez ».
- **Papier ≠ live** (R6) :
  - en papier, un prix Kalshi hors grille est refusé par la règle de forme, comme en live (même message) ;
  - au démarrage en papier, un WARN en français liste ce qui n'est pas simulé : frais, statut du marché, un ordre à la fois, profondeur au-delà du meilleur niveau, netting OUI/NON, règlement, données de production contre démo en live. Le README le reprendra (lot 8).
- **Coût de retour** : moyen, local à `venues/kalshi/`, à la liquidation et à `KalshiRules`.

### Relecture isolée du diff des tests de D-027 (D-030), rapport reçu à 2026-12-03T04:41Z
Verdict : **aucun affaiblissement**.
- Les cas retirés d'IT-10 exigeaient moins que leurs remplaçants (`[failed_lost]`, `[400_lost]`, plus les cas atterri, atterri en échec et chaîne illisible).
- Le renfort M1 est vu rouge par le relecteur lui-même sur `49ace89`, et il n'est pas vide sur le correctif.
- Rapport : `preuves/d027/review_d030.md`.

### O-134 · relecteur D-030, M-1 et mineurs · règle d'expiration de M2 non fixée par l'oracle · à faire (renfort de test)
- **Constat** : dans `test_d027_renfort.py`, l'expiration arrive toujours à la 3e lecture, avant `fill_timeout_secs`, avec `lastValidBlockHeight` = 1000. Trois codes faux passent donc :
  - un rejet net à `fill_timeout` ;
  - un rejet après un nombre fixe de lectures ;
  - un statut lu avant la hauteur, sans relecture.
  En production, l'expiration prend 60 à 90 s.
- **Règle** : déjà tranchée par D-027, et le code la suit (`jupiter_predict/execution.py`, `_chain_outcome`). La hauteur est lue avant le statut. Le rejet n'a lieu que si le statut est absent alors que la hauteur dépasse `lastValidBlockHeight`. Sans issue après `CHAIN_WAIT_MAX_SECS` (150 s), le statut est inconnu (kill switch, CRITICAL), indépendamment de `fill_timeout_secs`.
- **À faire** : un renfort de test, sans changement de code attendu.
  - Une doublure dérivée avec `height_start`, `height_step` et un `lastValidBlockHeight` propre à l'ordre.
  - Un cas où l'expiration tombe après `fill_timeout`. Contrôles sur le journal : aucun rejet avant une hauteur supérieure à `lastValidBlockHeight`, une lecture du statut après cette hauteur, un nombre de lectures qui suit `txMeta`.
  - Un cas sans issue avec une limite injectable, donnant un statut inconnu.
  - Les mineurs m-1 à m-7 du rapport : `Failed` sans signature, compteur M1 par fill, contrôle sur le journal, comptes de `/execute` et `create_order`, `400_onchain_err`, cas sur nœud resserrés.
  - Preuve : les trois mutants ci-dessus tués.
  Réalisé après la fusion de D-032, avant P7.

### D-033 · Contrat du lot 7 · acceptée par délégation · 2026-12-03T04:42Z
- **Découpage** :
  - 7a = IT-13, IT-14, IT-15 : oracles gelés puis code, tout de suite ;
  - 7b = IT-16 (doctor, sondes) : oracle gelé puis code, après la fusion de D-032, parce que `probe kalshi` s'appuie sur l'adaptateur Kalshi que D-032 change.
  Chaque partie a ses oracles gelés avant son code (D-016).
- **Webhook TradingView (IT-13)**, `brotrading.signals.webhook` :
  - **Objet** : `WebhookServer(hub, secret, host="127.0.0.1", port=8787, max_body=65536, read_timeout=5.0)` ; `start()` lie le port (0 = port libre) et sert dans un thread démon `brotrading-webhook` ; `.port` donne le port réel ; `stop()` ferme. Serveur `ThreadingHTTPServer` (D-015).
  - **Route** `POST /webhook/tradingview`, query ignorée. Codes de réponse :
    - autre chemin : 404 ;
    - autre méthode : 405 ;
    - sans `Content-Length` : 411 ;
    - corps de plus de 64 Kio : 413, sans lire le corps ;
    - corps incomplet au bout de `read_timeout` : 408 ;
    - JSON UTF-8 qui n'est pas un objet : 400 ;
    - `secret` absent ou faux : 401, comparé par `hmac.compare_digest` **avant** tout autre champ ;
    - `action` qui n'est pas une chaîne non vide, ou ni `instrument` ni `symbol` en chaîne non vide : 422 ;
    - file pleine : 503 ;
    - sinon : 200 `{"ok": true}`.
    Les réponses d'erreur valent `{"ok": false, "error": "<français>"}` et ne renvoient jamais l'entrée.
  - **Signal déposé** (`hub.put_signal`) : un `dict` neuf. C'est le corps sans `secret`, avec `action` en minuscules, plus `source: "tradingview"` et `received_at` (ISO 8601 UTC). Même forme que les signaux des oracles gelés (`action`, `instrument`, `amount_usd`) : `tv_signal` ne change pas.
  - **Stratégie visée** : un signal dont `strategy` désigne une autre stratégie que celle qui tourne n'est pas livré, avec un INFO « alerte TradingView ignorée : destinée à la stratégie X ». C'est la vidange de `BroStrategy` qui filtre.
  - **Journal** :
    - INFO « alerte TradingView reçue : <action> <instrument ou symbol> » ;
    - WARN sur 401 (« secret invalide »), 400, 413, 422 et 503, sans le corps ;
    - ni le corps ni le secret, à aucun niveau, DEBUG compris ;
    - journal d'accès de `http.server` coupé.
  - **Nœud** :
    - démarré si `tradingview.webhook.enabled`, en papier comme en live ;
    - secret `tradingview_webhook_secret`, lu dans le coffre ou dans `BROTRADING_TRADINGVIEW_WEBHOOK_SECRET`, et enregistré au masque ;
    - secret absent ou de moins de 16 caractères : webhook non démarré, WARN avec la commande `brotrading secret set tradingview_webhook_secret` (et, pour un secret trop court, « au moins 16 caractères »), et le bot tourne ;
    - port déjà pris : ERROR, et le bot tourne ;
    - INFO « webhook TradingView à l'écoute sur http://<hôte>:<port>/webhook/tradingview » ;
    - `host` autre que 127.0.0.1 ou localhost : WARN « exposé au réseau : préférez un tunnel HTTPS » ;
    - arrêté avec le nœud.
  - Le récepteur ne touche à aucun objet Nautilus et ne passe aucun ordre (I3, I5).
- **Analyse technique (IT-14)**, `brotrading.signals.ta` :
  - **Config** `tradingview.ta` :
    - `exchange` (défaut BINANCE) ;
    - `screener` (crypto) ;
    - `interval` (1h, parmi les intervalles de `tradingview-ta`) ;
    - `timeout_secs` (5, plus de 0 et au plus 30) ;
    - `ttl_secs` (60, au moins 5).
  - **Objet** : `TaProvider(exchange, screener, interval, timeout_secs, ttl_secs)`, avec `TaProvider.from_config(cfg)`, `latest(symbol, interval=None) -> TaReading` et `close()`. Un symbole `BOURSE:SYMBOLE` prend sa bourse.
  - **`TaReading`**, dataclass figée :
    - `symbol`, `interval` ;
    - `status` : « ok », « en attente » ou « indisponible » ;
    - `recommendation` (chaîne ou None), `summary`, `indicators` ;
    - `at` (UTC ou None), `reason`.
  - **`latest` n'attend jamais** :
    - cache frais : rendu tel quel ;
    - sinon : un rafraîchissement part dans un pool de 2 threads, un à la fois par (symbole, intervalle), et `latest` rend la dernière lecture, même périmée, ou « en attente » ;
    - erreur de lecture : « indisponible », avec la raison ;
    - lecture en cours depuis plus de `timeout_secs` + 1 s : « indisponible » (« délai dépassé ») ; un résultat tardif reste accepté ;
    - WARN au passage à « indisponible », une fois par passage ; INFO au retour à « ok ».
  - **`FETCH`**, point d'injection du module :
    - `None` = `tradingview_ta.TA_Handler(symbol=…, exchange=…, screener=…, interval=…, timeout=timeout_secs).get_analysis()`, avec le délai toujours passé ;
    - sinon un appelable `(symbol, exchange, screener, interval, timeout) -> {"summary", "indicators", …}`.
  - **Dans la stratégie** : `self.ta`, toujours présent (services `ta`). Le pool est fermé à l'arrêt.
- **Recherche (IT-15)**, `brotrading.research` :
  - **Port `ResearchProvider`**, synchrone (pour le doctor et la façade) :
    - `health()`, qui lève `ResearchError` en cas de problème ;
    - `scrape(url) -> Page` ;
    - `search(query, limit=5) -> list[SearchHit]`.
    `Page` porte `url`, `markdown`, `title`, `status_code`. `SearchHit` porte `kind` (web, news, images), `url`, `title`, `description`, `markdown`.
  - **Adaptateur `research.firecrawl.FirecrawlProvider(base_url, api_key=None, timeout_secs=30)`** :
    - `GET /health/liveness` ;
    - `POST /v2/scrape` avec `{"url", "formats": ["markdown"], "onlyMainContent": true}` ;
    - `POST /v2/search` avec `{"query", "limit"}` ; `data` est une liste ou `{web, news, images}`, et les résultats sont rendus dans l'ordre web, news, images (RECHERCHE F-061, F-062) ;
    - `success: false` ou erreur HTTP : `ResearchError` « Firecrawl : <erreur> (HTTP n) » ;
    - hôte injoignable : « Firecrawl indisponible (<url>) : <raison> » ;
    - clé facultative `firecrawl_api_key` (en-tête Bearer) ;
    - client httpx synchrone `brotrading.net.client()`, nouveau, avec le même point d'injection `TRANSPORT`.
  - **Façade `research.Research(provider, hub, max_parallel)`** = `self.research`, fermée à l'arrêt par `close()` :
    - `scrape(url)`, `search(query, limit=5)` et `health()` rendent un `request_id` sans attendre ;
    - le résultat est déposé par `hub.put_research` et arrive à `on_research(result)` sur le thread du nœud ;
    - `ResearchResult`, dataclass figée : `request_id`, `kind`, `query`, `ok`, `data`, `error` ;
    - échec : `ok=False`, WARN, et le bot tourne ;
    - file pleine : WARN « résultat de recherche perdu (file pleine) ».
  - **Config** `research` : `firecrawl_url` (URL http(s), défaut `http://localhost:3002`), `timeout_secs` (30), `max_parallel` (2). Aucun appel réseau au démarrage.
- **Doctor et sondes (IT-16, lot 7b)** :
  - **`doctor [--config] [--deep]`**, en lecture seule (requêtes GET seulement) :
    - une ligne par contrôle : `[OK]`, `[INDISPONIBLE]`, `[NON CONFIGURÉ]` ou `[À FAIRE]`, puis le nom et le détail ;
    - contrôles : config, wallet, Firecrawl (facultatif), webhook, puis chaque plateforme. Une plateforme désactivée est « non configuré » ; un prérequis manquant est « à faire » avec le message de `missing` ; sinon une lecture publique dit « OK » ou « indisponible » ;
    - code 0 sans « à faire » ni « indisponible » sur la config et les plateformes activées ; 1 sinon ; 2 si la config est invalide.
  - **`doctor --deep`** : signature à blanc Jupiter. `GET /swap/v2/order` sur un petit montant avec taker = wallet, inspection, signature locale, **jamais `/execute`**.
  - **`probe kalshi`**, démo seulement :
    1. lecture du statut et du solde ;
    2. plan affiché ;
    3. confirmation « oui » ;
    4. un ordre limite d'achat d'un contrat au prix le plus bas sur un marché déclaré (ou `--ticker`), relu, annulé, puis relu « annulé ».
    Un refus envoie rien.
  - **`probe polymarket`**, en lecture seule :
    - lit la clé EVM, les identifiants L2 rangés et le `funder` ;
    - pose sur le transport du SDK une garde qui refuse toute requête non GET avant envoi ;
    - affiche le funder, le solde pUSD, les approbations et les ordres ouverts ;
    - identifiants inactifs : arrêt, avec le conseil `polymarket setup`.
- **Coût de retour** : faible, car le lot est neuf et local à `signals/`, `research/`, `doctor.py` et `probe.py`.

### D-035 · Précisions du contrat du lot 7b (oracle IT-16) · acceptée par délégation · 2026-12-03T05:55Z
- **Contexte** : l'oracle IT-16 a été écrit par un agent neuf, en boîte noire, à partir de D-033 et de précisions [P] (`preuves/lot7/brief_oracle_7b.md`). Il est relu (couverture de D-033, discrimination : POST, code de sortie, secret affiché, écriture avant « oui » ou vers la production, POST Polymarket laissé passer, `/execute`), puis gelé avant tout code : 55 rouges sur 55, tous pour « commande inconnue » (`preuves/lot7/rouge_7b.txt`).
- **Précisions** (rapport de l'écrivain, `scratchpad/oracle_7b.md`) :
  1. lectures publiques du doctor :
     - Jupiter : `GET /swap/v2/order` **sans** `taker` (la cotation du client de données) ;
     - Jupiter Prediction : `GET /prediction/v1/markets/<premier marché déclaré>`, avec la clé d'API ;
     - Kalshi : `GET /trade-api/v2/exchange/status`, non signé, sur la production en papier et sur l'hôte de `environment` en live ;
     - Polymarket : Gamma `GET /public-search` par `brotrading.net`, sans le SDK ;
     - Firecrawl : `GET /health/liveness` ;
     - FAKE : hors ligne ;
  2. les cinq lignes de plateforme sont toujours présentes, dans l'ordre fake, jupiter, jupiter_predict, kalshi, polymarket (désactivée : `[NON CONFIGURÉ]`) ;
  3. le mode du doctor est `config.mode` : `missing()` est évalué dans ce mode ;
  4. le détail `[À FAIRE]` d'une plateforme contient le texte exact de `missing()` ;
  5. `[INDISPONIBLE]` pour une erreur HTTP ou un hôte injoignable, avec une raison ;
  6. ligne `deep` (ou `jupiter (signature à blanc)`), seulement avec `--deep` : Jupiter désactivé → `[NON CONFIGURÉ]` sans aucune requête ; `[À FAIRE]` ou `[INDISPONIBLE]` → code 1 ; une transaction refusée par l'inspection, ou absente, n'est jamais `[OK]` ;
  7. petit montant de `--deep` : au plus 10 USD (`probe_amount`, 10 USDC par défaut) ;
  8. URL du webhook affichée : `http://<host>:<port>/webhook/tradingview` ;
  9. wallet avec la seule clé Solana : son adresse est affichée ;
  10. config absente ou invalide : code 2, le texte contient « configuration », aucune ligne de plateforme, même avec `--deep` ;
  11. `probe kalshi` : réponse lue sur l'entrée standard, même hors terminal ; seul `oui` exact confirme ; le plan donne le ticker, « 1 contrat » et 0,01 ; le solde est affiché ; achat `bid` à 0,01 qui reste au carnet, relu, annulé par `DELETE`, relu ; démo forcée en papier comme en live ; dernière ligne de la sortie avec « annulé » ;
  12. `probe polymarket` : plateforme en `deposit` avec `funder` ; sortie avec le funder, le solde pUSD à décimales, une ligne « ordre » avec le nombre, une ligne « approbation » (avec « manquant » ou « incompl » s'il en manque) ; code 0 même avec des approbations manquantes ; la garde enveloppe `polymarket.clients.secure.SyncTransport` **tel qu'il est au moment de l'appel** ;
  13. aucun secret, ni dans la sortie ni dans `logs/brotrading.log`.
- **Doutes notés** : l'oracle suit le SDK installé (`polymarket-client` 0.20.0, épinglé) ; la garde n'est prouvée que par le cas « identifiants inactifs » (le seul où le SDK tente un POST). Une sonde qui contrôlerait elle-même les identifiants avant `SecureClient.create` passerait sans garde : le code du lot 7b passe donc par `SecureClient.create`, garde posée.
- **Gel** : `tests/acceptance/test_it16_doctor.py`, `tests/fixtures/doctor/doctor_it16.py`, `tests/fixtures/polymarket/polymarket_it16.py` (empreintes dans FEATURES).
- **Coût de retour** : faible (précisions d'un contrat neuf, local au lot 7b).

### D-034 · Sortie des sous-processus de test tamponnée · acceptée par délégation · 2026-12-03T06:07Z
- **Constat** : non-régression propre de 29429af (`preuves/lot7/regress.txt`) : `test_live_node_builds_from_the_values_passed_by_brotrading` (IT-11) échoue, la ligne `CONSTRUIT LiveNode` étant coupée par des lignes du journal de Nautilus.
- **Cause** : l'environnement de développement pose `PYTHONUNBUFFERED=1`, hérité par les sous-processus de test. Un `print(a, b, flush=True)` part alors en écritures séparées (4 contre 1 sous strace : `preuves/lot7/d034_preuve_ecritures.txt`), que le thread Rust du journal de Nautilus, qui écrit sur la même sortie, peut couper. Le défaut est dans l'outillage des tests, pas dans BroTrading.
- **Décision** : `tests/conftest.py` construit l'environnement des sous-processus de `run_py` et `uv_cli` par `_child_env()`, qui retire `PYTHONUNBUFFERED` (UTF-8 inchangé). C'est le mode de la CI et d'un poste ordinaire.
- **Relecture isolée du seul diff** (agent neuf, `preuves/lot7/review_d034.md`) : **accepté**. Diagnostic reproduit : ligne coupée 2 fois sur 40 avec la variable, 0 sur 40 sans. Aucun test affaibli ni passant à tort : les 13 scénarios `run_py` et les `uv_cli` finissent normalement, tous leurs `print` ont `flush=True`. Les tests qui cherchent des lignes (COTE, SOLDES, REJETE) sont même renforcés. Les tests qui lancent leurs propres sous-processus (d022, d024, it00, it03) ne cherchent que des lignes écrites d'un bloc. IT-11 passe avec le diff (22 réussis).
- **Gel** : nouvelle empreinte de `tests/conftest.py` dans FEATURES.
- **Coût de retour** : nul (outillage de test, deux fixtures).

### D-036 · Suites de la relecture du lot 6 (Polymarket) et O-134 · acceptée par délégation · 2026-12-03T07:34Z
- **Origine** : relecture indépendante du lot 6 (`preuves/lot6/review_lot6.md`, conforme avec réserves : M-1, M-2, m-1 à m-9) et O-134 (oracle d'expiration de D-027).
- **Contrat** (brief `preuves/lot6/brief_oracle_d036.md`, points A à I) :
  - A : `modify_order`, `modify_orders`, `submit_order_list` ne transmettent rien (verdict `ORDER_SHAPE`, WARN « annulez puis passez un nouvel ordre » ou « un par un »), papier et live, kill ou non ;
  - B : à l'arrêt (fin de `--duration`, Ctrl+C), les ordres ouverts de la stratégie sont annulés sur toutes les plateformes avant l'arrêt du nœud, INFO « arrêt : annulation de N ordre(s) ouvert(s) » ;
  - C : le kill switch annule les ordres ouverts des instruments concernés, quelle que soit la stratégie (`EXTERNAL` compris) ;
  - D : un prix à cours limité plus fin que la précision de l'instrument est refusé (« hors de la grille »), sur toutes les plateformes, jamais arrondi ;
  - E : un achat Polymarket marchand (prix ≥ prix vendeur de la dernière cotation), toute durée, engage au moins 1 pUSD ;
  - F : `polymarket setup` s'arrête (code 1, message avec « session », rien de rangé, aucun extrait) quand le SDK classe le signataire en clé de session ;
  - G : `polymarket setup` range les identifiants et nomme la variable `BROTRADING_POLYMARKET_*` posée qui masque le coffre (jamais sa valeur) ;
  - H : gardes (frais papier au fill, PnL net ; deux ventes IOC au-delà de la position, la seconde refusée) ;
  - I : expiration JUPPRED seulement sur deux lectures successives d'un statut absent, chacune après une hauteur au-delà de `lastValidBlockHeight` + 5 (`EXPIRY_MARGIN_BLOCKS`) ; `processed` n'est ni atterri ni absent ; sans issue au bout de `CHAIN_WAIT_MAX_SECS`, statut inconnu.
- **Précisions tranchées par l'écrivain des oracles** (`preuves/lot6/oracle_d036.md`) et acceptées : D vaut aussi sur FAKE ; F lit le type de signataire dans `client._ctx` (le SDK 0.20.0 n'a pas d'attribut public) ; G ne nomme que la variable posée ; C est testé en papier avec des ordres `EXTERNAL` et `AUTRE-001` passés par l'API de base de Nautilus.
- **Oracles** : `tests/acceptance/test_d036_renfort.py` (24 tests), doublures `polymarket_d036.py` et `jupiter_predict_d036.py`. Rouge : 21 échecs pour comportement absent, 3 vertes (gardes H, témoin F) (`preuves/lot6/rouge_d036.txt`). Mutants : 31 sur 31 tués. Une esquisse jetable, sur copie, fait passer les 24 tests et les tests gelés voisins.
- **Non vérifiable ici** : réconciliation live réelle de Polymarket et annulation des ordres `EXTERNAL` par le client live ; Ctrl+C testé sous POSIX seulement.
- **Point à surveiller** : le test gelé D-027 `…never_landed…` perd environ 4 s de marge sous la règle I.
- **Coût de retour** : faible à moyen (`base.py`, `rules.py`, `polymarket/setup.py`, `jupiter_predict/execution.py`).

### D-037 · Suites de la relecture du lot 7a · acceptée par délégation · 2026-12-03T08:10Z
- **Origine** : relecture indépendante du lot 7a (`preuves/lot7/review_lot7a.md`, conforme avec réserves : M-1 à M-5, m-1 à m-22).
- **Contrat** : les 33 points du brief `preuves/lot7/brief_oracle_d037.md` (webhook 1 à 16, stratégie 17 et 18, analyse technique 19 à 25, recherche 26 à 32, intervalles 33).
- **Précisions tranchées par l'écrivain des oracles** et acceptées (`preuves/lot7/oracle_d037.md`, 21 points), dont :
  - 16 connexions servies au plus, 503 en moins de 1,5 s au-delà, au plus 20 threads de plus pour 100 connexions, places rendues à la fermeture ;
  - délai total compté depuis la connexion ; 431 aussi pour des en-têtes non terminés, et le client doit le recevoir (vidange comme `_reply_and_linger`) ;
  - réponses d'erreur JSON sans écho de la méthode, de l'URI ni de la version ;
  - WARN de refus regroupés par fenêtre de 10 s, avec le nombre ;
  - au plus 32 ou 33 recherches en attente (la requête en cours peut compter) ;
  - **extension** : coffre `keyring` en panne → `brotrading run` tourne avec les secrets de l'environnement, masqués (défaut neuf trouvé par l'écrivain : plantage avec trace à `node.py:64`) ; gardée.
- **Retouche de l'auteur avant le gel** : `test_16_31` écoute sur 127.0.0.2 sous Windows (même WARN « exposé au réseau », sans l'invite du pare-feu pendant les tests de l'utilisateur), sur 0.0.0.0 ailleurs.
- **Oracles** : `tests/acceptance/test_d037_renfort.py` (80 tests). Rouge : 60 échecs pour comportement absent, 19 gardes vertes, 1 sauté hors Windows (`SO_EXCLUSIVEADDRUSE`) ; mêmes statuts sur deux courses et après la retouche (`preuves/lot7/rouge_d037.txt`). Contre-épreuve : un prototype jetable, hors dépôt, fait passer les 80 tests sur 4 courses. Mutants de la relecture : 13 sur 14 tués (M23 `stop()` sans `server_close()`, probablement équivalent).
- **Non vérifiable ici** : registre de proxy Windows (simulé par les variables), `SO_EXCLUSIVEADDRUSE`, tunnels réels.
- **Coût de retour** : faible (`signals/`, `research/`, `pool.py`, `net.py`, `node.py`, `config.py`, `strategies/base.py` pour le point 17).

### D-038 · Suites de la relecture du lot 7b · acceptée par délégation · 2026-12-03T08:51Z
- **Origine** : relecture indépendante du lot 7b (`preuves/lot7/review_lot7b.md`, conforme avec réserves : 1 majeur, 12 mineurs ; lot 8 : 31 constats traités, 1 nouveau tant que D-036 B n'est pas livré, 2 mineurs).
- **Contrat** :
  - M-1 : la question de `probe kalshi` est posée hors de toute boucle asyncio, par `brotrading.probe._ask` lue à l'appel ; Ctrl+C à la question : rien n'est envoyé, code 1, sans trace ; Ctrl+C après l'envoi : l'ordre est cherché et annulé, la sortie le dit (« interrompu »), code 1, sans trace ;
  - m1 : `--deep` demande au plus 10 USD (`min(probe_amount, 10)` en USDC ou USDT) ; une première paire cotée hors USDC/USDT → `[À FAIRE]` qui nomme USDC, sans ordre ;
  - m2 : `pairs: []` → `[À FAIRE]` « venues.jupiter.pairs » (par `missing()` de Jupiter, donc aussi au lancement) ; toute erreur de `--deep` → une ligne, jamais une trace ;
  - m3 : `--deep` et `probe kalshi` lisent en un seul essai (`/swap/v2/order` par `doctor._get` ; Kalshi par `once`) ; le chemin n'est pas répété dans le message ;
  - m4 : l'ordre de la sonde est `post_only` ; un ordre relu `executed` est dit tel quel (« rien à annuler »), code 1 ;
  - m5 : création ambiguë → l'ordre est cherché par son `client_order_id` (`orders_for`) : trouvé, il est annulé (code 0, dernière ligne « annulé ») ; absent, « aucun ordre n'a été créé », code 1 ;
  - m6 : marché absent de la démo (404) → message qui parle de la démo et de `--ticker`, code 1, sans ordre ;
  - m7 : la garde de `probe polymarket` est doublée d'un crochet httpx (`event_hooks["request"]`) qui refuse tout ce qui n'est pas GET ;
  - m9 : montants des sondes avec une virgule décimale ;
  - m10 : `VenueContext.has_secret` lit la variable d'environnement quand le coffre manque ;
  - m11 : toute sortie des sondes passe par le masque ;
  - m12 : lignes vides en trop retirées (`execution.py`) ;
  - m8 : README : « les commandes citées par BroTrading se tapent `uv run brotrading …` » ;
  - lot 8 : README : prérequis de `probe kalshi` (compte et clé de la démo, marché pris sur demo.kalshi.co : `markets kalshi` cherche en production) ; chemin PEM entre guillemets simples dans le YAML (les guillemets doubles font des `\` des échappements).
- **Oracle** : `tests/acceptance/test_d038_renfort.py` (15 tests, réutilise le banc gelé d'IT-16), écrit par l'auteur avant le code ; rouge : 14 échecs pour comportement absent, 1 garde verte (`preuves/lot7/rouge_d038.txt`). m7, m8, m11, m12 et le README ne sont pas couverts par l'oracle (défense en profondeur, texte) : vérifiés par relecture.
- **Non vérifiable ici** : la console Windows réelle (Ctrl+C dans `input`).
- **Coût de retour** : faible (`doctor.py`, `probe.py`, `venues/__init__.py`, `venues/jupiter/__init__.py`, README).

### D-039 · Tests gelés de D-032 : un retrait accepté, un oracle faux corrigé · acceptée par délégation · 2026-12-03T09:47Z
- **Relecture isolée du seul diff des tests** (agent neuf, `preuves/d032/review_tests_d032.md`) :
  - **IT-20, cas `[timeout_lost]` et `[500_lost]` retirés** (`cafdc04`) : accepté avec réserves, **sans affaiblissement** : `never_visible` (`test_d032_renfort.py`) reprend les mêmes cas en plus strict (statut inconnu, kill switch, pas de second ordre) ; les 6 tests M1 passent.
  - **Oracle gelé faux** `test_m1_signing_failure_is_rejected_at_once` : défaut réel (il comptait la lecture des ordres au repos faite à la connexion, exigée par m7 et IT-20). La correction de l'auteur de D-032 laissait survivre 3 mutants sur 4 ; la **version stricte** du relecteur est appliquée (`preuves/d032/d039_m1.diff`) : seule la première signature du POST échoue, et aucune `create_order`, `orders_list`, `order` ni `auth_refusee` ne doit suivre le repère. Elle passe sur le code de D-032 (3 sur 3) et échoue sur 607eb10 pour la raison visée ; elle tue les 4 mutants.
- **Docstring d'IT-20** alignée sur D-032 (issue ambiguë : 30 s au moins, puis statut inconnu ; échec de connexion = rejet net). Aucune assertion changée.
- **Réserves notées** (non bloquantes) : un mutant qui retire `_halted` de `_unknown` (`kalshi/execution.py`) survit, faute d'un test qui tente un ordre après un statut inconnu dans la même session ; l'état final (`final()`, `kalshi_net()`) n'est pas vérifié dans ce cas. → O-135, renfort d'oracle à faire.
- **Gel** : nouvelles empreintes de `test_d032_renfort.py` et `test_it20_kalshi_exec.py` dans FEATURES.
- **Coût de retour** : nul (tests seulement).

### O-135 · relecture isolée des tests de D-032 · arrêt de Kalshi après un statut inconnu non fixé par un oracle · à faire (renfort de test)
- **Constat** : un mutant qui retire `_halted` de `_unknown` (`venues/kalshi/execution.py`) survit : aucun test ne tente un nouvel ordre Kalshi après un statut inconnu, dans la même session ; l'état final (`final()`, `kalshi_net()`) n'est pas vérifié dans ce cas.
- **Atténuation actuelle** : le kill switch est posé au statut inconnu (testé) et refuse tout achat ; seule une vente resterait permise par la règle du kill switch.
- **À faire** : un cas du renfort Kalshi qui, après un statut inconnu, tente un achat puis une vente et vérifie qu'aucun envoi n'atteint la doublure, plus l'état final.

### D-040 · Suites de l'audit final (P7) · acceptée par délégation · 2026-12-03T12:03Z
- **Origine** : audit final indépendant (`preuves/p7/audit_final.md`) : pas prêt à `0f74f2a` (B-1 bundle périmé, B-2 oracle faux de D-032 → D-039) ; 6 majeurs, 16 mineurs.
- **Code** (agent en worktree, oracle d'abord : `9d557f0` oracle seul, `788201c` code, `5d16019` preuves ; fusion `1783d55`) :
  - M-1 : prix miroir NON (Kalshi) calculé en `Decimal`, ramené à la précision (vers le bas pour le prix acheteur, vers le haut pour le vendeur) ; décimales d'un prix jugées sur `round(price, 12)` : le bruit de flottant passe, 0,30004 reste refusé ;
  - M-4 : `STOP_TIMEOUT_SECS` = 90 s (30 s d'après-arrêt + 30 s de déconnexion de Polymarket + 30 s de marge) ;
  - m-1 : clé YAML en double refusée (clé et ligne nommées) ; m-2 : Ctrl+C ou fin d'entrée à l'invite `LIVE` et à `wallet import` : message, code 1, sans trace ; m-3 : messages du kill alignés sur le README ;
  - m-5 : une seule liste de dollars (USD, USDC, USDT, PUSD) : PYUSD et USDS ne comptent plus comme un dollar (choix prudent) ;
  - m-6 : une stratégie suspendue n'envoie plus rien, ventes comprises ; seule la liquidation de `kill --flatten` passe ;
  - m-7 : l'annulation à l'arrêt vise aussi les ordres en vol ; m-16 : `PendingVenueSpec` et `_secret_hint` retirés.
- **Oracle** : `tests/acceptance/test_d040_renfort.py` (29 tests ; doublures `fake_d040.py`, `kalshi_d040.py`) : 25 rouges sur `e35fcb3` pour le défaut visé, 4 gardes ; vert 29/29, trois courses ; non-régression de 17 fichiers (`preuves/p7/rouge_d040.txt`, `vert_d040.txt`).
- **Par l'auteur** : M-2 (chaque renfort ajouté à la vérification de son item, donc à `verify.py` et à la CI ; CI 150 min) ; M-3 (geste E5 de GESTES_PROD, stratégie `examples/strategies/essai_ordre.py` essayée en papier sur FAKE) ; M-5 et M-6 (limites du README, épinglage du programme JUPPRED au premier achat réel) ; m-14 (GESTES_PROD §R) ; README aligné sur D-040.
- **Restent ouverts (risques résiduels du rapport final)** : m-4, m-8 à m-13, m-15 ; M-5 (programme JUPPRED non épinglé) ; M-6 (frais Solana hors PnL) ; O-135 ; un test de D-036 B observé instable en papier sur le code d'avant D-040 (2 rouges sur 6 sur `e35fcb3`, 6 verts sur 6 avec D-040).
- **Coût de retour** : faible (local à `base.py`, `config.py`, `cli.py`, `node.py`, `risk.py`, `venues/`).

### D-041 · Arrêt papier : délai d'après-arrêt non nul ; banc de vérification · acceptée par délégation · 2026-12-03T13:14Z
- **Origine** : vérification complète finale (`verify.py --full` sur un worktree propre de `3dc5a38`, 12:04Z → 13:09Z) **rouge** sur 3 items :
  - IT-11 : `test_d036_renfort::test_b` (D-036 B) laisse 3 ordres `PENDING_CANCEL` (« Residual ») à l'arrêt du nœud papier. Il est instable, à 2 rouges sur 12 sur le code actuel (`preuves/d041/rouge_d041.txt`). Le « 6 verts sur 6 avec D-040 » noté en D-040 était un échantillon trop court : m-7 n'en était pas la cause.
  - IT-20 : `test_d032_renfort.py` (≈ 946 s sur 4 cœurs) coupé par le délai de 900 s par commande de `verify.py` : défaut du banc de vérification, non du produit.
  - IT-18 : `uv export --frozen` refusé (« `UV_LOCKED` ne s'emploie pas avec `--frozen` ») : `UV_LOCKED=1` hérité de la commande de lancement, alors que `verify.py` ne le pose lui-même que sans `--frozen`. C'est un défaut du lancement, et le banc ne s'en protégeait pas.
- **Cause d'IT-11** (source de Nautilus, `crates/live/src/node/mod.rs`) : `initiate_shutdown` arrête le trader (les annulations de `on_stop` partent) puis fixe l'échéance `now + delay_post_stop`. La boucle `select!` est `biased` et sa branche d'échéance précède les événements. En papier, `node.py` posait `with_delay_post_stop_secs(0)` : un accusé d'annulation qui n'arrive pas avant le premier tour de boucle n'est jamais traité. En live, ce délai vaut 10 s (défaut) ou 30 s (Polymarket).
- **Décision** :
  - **Produit.** En papier, le nœud garde 1 s d'après-arrêt (le minimum entier de Nautilus). Coût : 1 s de plus à chaque arrêt papier.
  - **Banc de vérification** (`scripts/verify.py`). Délai par commande porté à 1800 s. `UV_LOCKED` retiré de l'environnement des commandes `--frozen`, même s'il est hérité.
- **Oracle** : `tests/acceptance/test_d041_renfort.py`, sur la doublure `tests/fixtures/fake/fake_d041.py` : la plateforme FAKE accepte l'ordre tout de suite et accuse l'annulation 0,3 s plus tard, et le délai papier de BroTrading est gardé. Il est rouge 3 sur 3 sur le code actuel, pour le défaut visé (`Residual … PENDING_CANCEL`), et gelé avant le code. Il est ajouté à la vérification d'IT-06 (arrêt propre après `--duration`).
- **Coût de retour** : nul (une ligne de `node.py`, deux de `verify.py`).
- **Relecture indépendante** (`preuves/d041/review_d041.md`). Verdict : prêt, 6 mineurs, aucun bloquant ni majeur. Points confirmés :
  - la cause, vérifiée dans la source du tag `v2.0.0rc10` ;
  - le Sandbox sans `latency_model` met l'accusé en file aussitôt, d'où 1 s largement suffisant ;
  - l'oracle discrimine (mutants « délai 0 » et « sans annulation à l'arrêt » rouges) et reste vert sous charge ;
  - D-036 B passe 31 fois sur 31 ;
  - le live est inchangé, et aucun effet de bord sur les tests n'apparaît.
  Suites :
  - m-1 : docstring de `node.py` corrigée ;
  - m-2 (précision de la cause) : l'accusé du Sandbox est **déjà en file** quand l'échéance est fixée. Il se perd parce que l'échéance, arrondie à la milliseconde suivante, passe avant les événements dans le `select!`. À 0, l'issue dépend donc du moment ;
  - m-3 : la docstring de l'oracle annonce « clos (ANNULE) », ce qu'aucune assertion ne vérifie ; c'est l'accusé `cancel_ack` qui est vérifié. L'oracle n'est pas re-gelé pour une docstring : à reformuler au prochain re-gel ;
  - m-4 : `verify.py` retire aussi `UV_FROZEN` hérité pour les commandes sans `--frozen`. Les deux cas ont été rejoués : rc=0 avec `UV_FROZEN=1 UV_LOCKED=1` hérités ;
  - m-5 (risque résiduel) : la marge de 1800 s n'est mesurée que sous Linux, et la CI Windows ne lance que `--fast`. Après un délai dépassé, seul `uv` est tué, et le pytest qu'il a lancé peut survivre (défaut antérieur) ;
  - m-6 : la vérification complète est rejouée sur un worktree propre du commit corrigé, avant que le rapport final ne la dise verte.

### D-042 · CI Windows : test de durabilité corrigé ; fusion dans main · acceptée par délégation · 2026-12-04T16:10Z
- **Origine** : l'humain demande de terminer le cycle git (« tout prêt pour un clone GitHub »). Avant fusion, la CI GitHub des deux pushs du 2026-12-03 (`c86b854`, `582966d`) : Linux **vert**, Windows **rouge** sur `verify --fast`, IT-10, `test_d027_renfort.py` : 58 passés, 1 échec, les deux fois. Premier passage réel du projet sous Windows.
- **Cause** : `test_m8_trace_and_kill_file_are_written_durably` exige un `fsync` de dossier ; `risk.write_durably` ne le fait que si `os.O_DIRECTORY` existe (POSIX), par conception, Windows ne synchronisant pas un dossier. Le test ignorait Windows ; le code est conforme à D-027. Reproduit sous Linux en retirant `os.O_DIRECTORY` : même échec (`preuves/d042/rouge_d042_windows_simule.txt`).
- **Décision** :
  - **Test** : la synchronisation du dossier est exigée exactement quand `os.O_DIRECTORY` existe ; celle du fichier, toujours. Sous POSIX, l'exigence est inchangée : un mutant qui ne synchronise plus le dossier reste rouge (`preuves/d042/mutant_d042_posix_sans_dossier.txt`). Windows simulé : vert (`vert_d042_windows_simule.txt`).
  - **CI** : une étape affiche le journal détaillé de `verify.py` quand une étape échoue (le résumé seul ne nommait pas le test).
  - **Git** : PR 1 (`claude/loving-einstein-ag5cc1` → `main`), fusion par commit de fusion une fois la CI verte sur les deux systèmes, tag `v0.1.0` ; un `git clone` simple donne alors le projet.
- **Oracle** : `test_d027_renfort.py` re-gelé (nouvelle empreinte dans FEATURES) après relecture isolée du seul diff des tests.
- **Relecture isolée** (`preuves/d042/review_d042.md`) : non affaibli, correct. Renforcement proposé et retenu : `test_m8` vérifie l'ordre exact `fichier, remplacement[, dossier]` (espion sur `os.fsync` et `os.replace`), ce qui attrape deux mutants qui passaient avant D-042 (« dossier synchronisé avant le remplacement », « fichier synchronisé après le remplacement »). Mutants rejoués (`mutants_m8.py`, `mutants_d042.txt`) : code réel vert sous POSIX et Windows simulé, 9 mutants rouges. Condition gardée : `hasattr(os, "O_DIRECTORY")` (celle du code, et elle permet de simuler Windows sous Linux).
- **Risque résiduel** : sous Windows, la durabilité du remplacement lui-même est confiée à la journalisation de NTFS (aucun dossier synchronisé, `os.replace` sans écriture directe).
- **Coût de retour** : nul (deux assertions, une étape de CI).
