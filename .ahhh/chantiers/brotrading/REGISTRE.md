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
| H-003 | H | TradingView = webhooks d'alertes + lecture TA non officielle | non vérifiée | 2026-12-02 |
| H-004 | H | Firecrawl : port + adaptateur minimal maintenant, client complet en phase 2 | non vérifiée | 2026-12-02 |
| H-005 | H | Phantom : clé d'un compte dédié exportée, ou signature manuelle | non vérifiée | 2026-12-02 |
| H-006 | H | Windows natif, Python ≥ 3.11, sans WSL | non vérifiée | 2026-12-02 |
| R-001 | R | Perte d'argent réel par un ordre non voulu | ouvert | 2026-12-02 |
| R-002 | R | Fuite d'une clé privée | ouvert | 2026-12-02 |
| R-003 | R | Écart entre doublures et API réelles | ouvert | 2026-12-02 |
| R-004 | R | Accès juridique aux plateformes selon le pays de l'humain | ouvert | 2026-12-02 |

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

## H — Hypothèses

### H-001 · Fuseau Europe/Zurich · non vérifiée
- **Pourquoi** : brief en français, service connecté en `.ch`. **Si fausse** : heures du rapport décalées. **Test** : réponse de l'humain.

### H-002 · Moteur à stratégies enfichables · non vérifiée
- **Pourquoi** : « changer de stratégie simplement » + mention MCP et recherche web. **Si fausse** (l'humain voulait un agent LLM d'abord) : le moteur reste la base ; une stratégie LLM s'ajoute comme plugin. **Test** : relecture humaine du rapport.

### H-003 · TradingView par webhooks + TA non officielle · non vérifiée
- **Test** : fiche P2 TradingView.

### H-004 · Firecrawl : port + adaptateur minimal · non vérifiée
- **Test** : fiche P2 Firecrawl (forme de l'API auto-hébergée).

### H-005 · Phantom : clé exportée d'un compte dédié, ou signature manuelle · non vérifiée
- **Test** : fiche P2 Phantom.

### H-006 · Windows natif · non vérifiée
- **Test** : P1 (support Windows de la base retenue), vérification humaine.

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
