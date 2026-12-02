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
| D-006 | D | Accès GitHub en écriture pour pousser la branche | en attente humain | 2026-12-02 |
| D-007 | D | Wallet Phantom : clé exportée d'un compte dédié ; mode approbation remis à plus tard | acceptée par délégation | 2026-12-02 |
| D-008 | D | Mode papier = SandboxExecutionClient de Nautilus pour toutes les plateformes | acceptée par délégation | 2026-12-02 |
| D-009 | D | Jupiter : Swap V2 (/swap/v2/order + /execute) en httpx + solders, sans jup-python-sdk | acceptée par délégation | 2026-12-02 |
| H-008 | H | Une vente Jupiter Prediction ferme la position entière | invalidée (O-007) | 2026-12-02 |
| H-009 | H | Une sous-classe de `Strategy` porte ses paramètres et intercepte `submit_order` | vérifiée (spike) | 2026-12-02 |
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

### D-006 · Accès GitHub pour le push · en attente humain · 2026-12-02T22:29Z
- **Classe** : T1 frontière externe (cas c : accès que seul l'humain détient).
- **Contexte** : `git push -u origin claude/loving-einstein-ag5cc1` → 403, « Claude doesn't have GitHub access to TheDiRocco/BroTrading ». La machine est éphémère : sans push, le travail est perdu quand le conteneur est récupéré.
- **Options** : (1) l'humain connecte GitHub et installe l'app Claude sur le dépôt, puis je pousse ; (2) repli : un `git bundle` de la branche, envoyé comme fichier à l'humain.
- **Recommandation** : (1), et (2) en filet à chaque gate tant que (1) n'est pas fait.
- **Bloqué** : seulement la livraison par push (G7). Tout le reste avance.
- **Ping** : message groupé + notification du 2026-12-02T22:30Z.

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
