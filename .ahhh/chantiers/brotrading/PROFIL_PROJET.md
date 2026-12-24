# Profil du projet : BroTrading — 2026-12-02

## 1. Instructions et priorité

| Niveau | Source | Points qui contraignent ce chantier |
|---|---|---|
| Machine | prompt système de la session cloud ; `/root/.claude/launcher-settings.json` | branche `claude/loving-einstein-ag5cc1`, push sur elle seule ; aucune PR sans demande ; mode auto ; réseau limité (proxy) ; hook Stop de contrôle git |
| Utilisateur | `~/.claude/CLAUDE.md` : absent (`cat` → rien) | — |
| Projet | `README.md` (« # BroTrading »), `.gitignore` .NET ; aucun CLAUDE.md, AGENTS.md ni ADR | green field |
| Mémoire | notes générales de l'humain : aucune note (index vide) | — |
| Brief | `JOURNAL.md` §Lancement | — |

## 2. Sonde de l'environnement (P0)

| Capacité | Résultat | Preuve | Bloque ? |
|---|---|---|---|
| Dépôt cible = dépôt de la session | oui, `/home/user/BroTrading`, écriture permise | `pwd`, `git status` | non |
| Réseau | limité ; PyPI, npm, GitHub (git + api) joignables ; API des plateformes refusées par le proxy (403) | journal 22:07Z | non (D-003) |
| Docker | 29.9.3 présent | `docker --version` | non |
| Outils | Python 3.13.18, uv 0.11.32, node 22.23.5, pnpm 10.28.0, rustc 1.97.0, gh 2.89.0 | `--version` | non |
| Règles ask / deny | deny : lecture de `~/.claude/remote`, `/run/ccr`, édition des réglages du lanceur | `launcher-settings.json` | non |
| Mode de permission | auto | prompt système | non |
| Compaction automatique | active, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=92` | `env` | non |
| Notification | `PushNotification` chargé | ToolSearch | non |
| Hooks du skill | dormants (aucun `.claude/settings.json` dans le dépôt) | `ls .claude` → absent | non |
| Lecture de la prod | sans objet (aucune prod) | — | non |
| Écritures distantes autorisées | push de la branche de session (machine) | C-001 | non |
| Session cloud éphémère | oui, `CLAUDE_CODE_REMOTE=true` | `env` | push obligatoire en fin de lot |
| Jetons de test | aucun ; aucun compte Kalshi, Polymarket ni wallet | — | non (mode papier, doublures) |

## 3. Rôles génériques → équivalents

| Rôle | Équivalent | Preuve |
|---|---|---|
| Dossier du chantier | `.ahhh/chantiers/brotrading/` (versionné sur la branche, archive) | ce fichier |
| Plannings et ADR | `docs/` du dépôt (à créer en P3) | — |
| Build et tests | à créer en P5 (`uv`, `pytest`) | — |
| Vérification à 3 niveaux | à créer en P5 : `scripts/verify.py --fast | --full | --e2e` | — |
| Secrets | coffre Windows (keyring) ou variables d'environnement ; jamais dans le dépôt | R-002 |
| CI et déploiement | aucune CI ; exécution par l'humain sous Windows | brief |
| Conventions git | un commit par item vérifié, `lot-<n>/<id> : …`, attribution de la session | prompt système |

## 4. Surfaces

| Surface | Concernée | Quoi |
|---|---|---|
| Moteur et stratégies | oui | cœur |
| Connecteurs de marchés | oui | Jupiter swap, Jupiter Prediction, Polymarket, Kalshi |
| Signaux | oui, en papier seulement (U-D17) | alertes TradingView |
| Recherche | oui (port) | Firecrawl |
| Wallet | oui | Phantom |
| CLI | oui | commandes `brotrading …` |
| Interface web | non concernée (hors périmètre) | — |

## 5. Commandes vérifiées

À remplir en P5.

## 6. Pièges propres au projet

- Les API des plateformes sont injoignables d'ici : ne pas conclure qu'un endpoint « n'existe pas » sur la foi d'un refus du proxy.
