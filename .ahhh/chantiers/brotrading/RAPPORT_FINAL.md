# Rapport final : BroTrading — 2026-12-03

> **Écrit pour** : toi, qui reviens après le chantier et dois décider vite. Ce qui marche d'abord ; chaque affirmation renvoie à sa preuve ; ce qui n'est pas vérifié est dit franchement.
> Heures : Zurich (UTC+1). Code livré et vérifié : `2ce3e69` (branche `claude/loving-einstein-ag5cc1` ; les commits suivants ne touchent que le dossier du chantier, le dernier est donné dans le message de livraison).

> **Depuis le 2026-12-24 (U-D17)** : TradingView sert à valider BroTrading, jamais à le faire tourner. Alertes en papier seulement, indicateurs calculés par le bot. Voir `docs/VALIDATION_TRADINGVIEW.md`.

## 1. Ce qui marche maintenant

BroTrading est un bot de trading Windows bâti sur **NautilusTrader 2.0.0rc10**, retenu après un audit open source (`AUDIT_FONDATION.md`). **Tout est simulé par défaut** ; le live exige trois consentements.

- **Papier, sans aucune clé, en 30 s** : `uv run brotrading init`, puis `uv run brotrading run --duration 30` (attendu : « mode papier », des « ordre simulé » de la stratégie `demo`, « arrêt propre »).
- **Changer de stratégie** : un nom (`strategy:` ou `--strategy`), quatre stratégies intégrées (`demo`, `ema_cross`, `threshold`, `tv_signal`), et des stratégies maison en un fichier `.py` (exemple complet dans le README, lancé par les tests).
- **Plateformes**, en papier sur données réelles et en live :
  - Jupiter Swap : `/swap/v2/order`, puis inspection de la transaction, signature locale et `/execute` ;
  - Jupiter Prediction (API bêta) ;
  - Polymarket : client de NautilusTrader, et accueil par le SDK officiel (`polymarket setup`) ;
  - Kalshi : adaptateur BroTrading, démo par défaut.
- **Wallet Phantom** : clés Solana et EVM exportées, rangées dans le coffre de Windows (`wallet import`), jamais affichées.
- **TradingView** :
  - alertes reçues par webhook (secret d'au moins 16 caractères, tunnel HTTPS) ;
  - analyse technique lue sans jamais bloquer la stratégie (`self.ta.latest`).
- **Recherche web** par ton Firecrawl local (`self.research.search` et `.scrape`, résultats dans `on_research`).
- **Sécurité de l'argent** :
  - plafond par ordre, perte du jour et liste blanche ;
  - kill switch (`kill`, `kill --flatten`, `unkill`) ;
  - suspension de la stratégie après des erreurs ;
  - un ordre en vol à la fois sur les plateformes on-chain, avec une trace qui pose le kill switch si son issue reste inconnue ;
  - annulation des ordres ouverts à l'arrêt.
- **Diagnostic** :
  - `uv run brotrading doctor`, en lecture seule ; avec `--deep`, signature à blanc chez Jupiter, jamais envoyée ;
  - `probe kalshi` en démo (ordre d'1 contrat à 0,01 $, posé puis annulé) ;
  - `probe polymarket` en lecture seule.
- **Installation Windows** : `powershell -ExecutionPolicy Bypass -File scripts\install.ps1` (uv, Python 3.13, dépendances exactes du `uv.lock`).

Preuve d'ensemble : **21 items sur 21 `passing`** (`FEATURES.json`). La vérification complète est rejouée sur un worktree propre du code livré, `2ce3e69` (les commits suivants ne touchent que le dossier du chantier) (`preuves/p7/verify_full.txt`) : **VERT**, 27 contrôles sur 27 (`uv lock --check`, ruff, compileall, scan de secrets, 49 oracles gelés intacts, les 21 items), plus le parcours papier de bout en bout (`preuves/p7/verify_e2e.txt`), le 2026-12-03 de 14:26 à 15:35.

## 2. Décisions prises par délégation, à relire

Les plus lourdes d'abord (impact × coût de retour arrière) :

| D- | Décision | Pourquoi (preuve) | Coût de retour arrière | Ce qui la ferait changer |
|---|---|---|---|---|
| D-004 | NautilusTrader 2.0.0rc10 comme base (préversion épinglée) | seul candidat avec moteur de risque, papier et adaptateurs Polymarket/Kalshi ; spike et notation dans `AUDIT_FONDATION.md` | cher (tout le code s'appuie dessus) | une 2.0.0 finale incompatible, ou un abandon du projet |
| D-007 | clé Phantom exportée et signée localement | aucune API serveur pour un wallet d'extension (RECHERCHE F-052) | moyen | un SDK serveur Phantom ouvert |
| D-012 | adaptateur Kalshi maison (pas celui de Nautilus) | celui de Nautilus exige un nœud séparé (bypass) | moyen | un adaptateur Nautilus intégrable au même nœud |
| D-024, D-032 | conduite d'exécution : un ordre en vol à la fois, issue ambiguë cherchée 30 s puis statut inconnu et kill switch | évite tout double ordre (relectures des lots 3 et 5) | moyen | un usage à haute fréquence |
| D-031 | Polymarket live par le client de Nautilus, sans la file « un à la fois » | le client gère son cycle de vie ; relu au lot 6 | moyen | un incident d'issue ambiguë sur Polymarket |
| D-036 | modification d'ordre refusée, ordres annulés à l'arrêt, kill sur toute stratégie, prix plus fin que la grille refusé | relecture du lot 6 | faible | une stratégie qui a besoin de `modify_order` |
| D-002 | papier par défaut, live à trois consentements | sécurité | faible | — |
| D-040 | suites de l'audit final (prix miroir Kalshi, délai d'arrêt 90 s, clés YAML en double refusées, stratégie suspendue muette) | `preuves/p7/audit_final.md` | faible | — |
| D-041 | papier : le nœud garde 1 s après l'arrêt pour recevoir les accusés d'annulation ; `verify.py` : délai par commande 1800 s, `UV_LOCKED` retiré pour `--frozen` | vérification complète rouge sur `3dc5a38` (`preuves/d041/`) | nul | — |
| D-042 | test de durabilité rendu juste sous Windows (dossier synchronisé seulement sous POSIX) ; journal détaillé de CI en cas d'échec ; fusion dans `main`, tag `v0.1.0` | premier passage réel sous Windows (CI GitHub) : 1 test rouge, le code conforme (`preuves/d042/`) | nul | — |

Les autres : `REGISTRE.md` (D-001 à D-042, O-001 à O-135, R-001 à R-007).

## 3. Ce qui attend l'humain

- **Accès GitHub (D-006, close le 2026-12-03)** : l'accès donné, la branche `claude/loving-einstein-ag5cc1` est poussée sur `TheDiRocco/BroTrading`. Le **bundle git** reste un repli (`brotrading.bundle` ; son empreinte SHA-256 est dans le message de livraison, puisqu'un fichier du bundle ne peut pas contenir l'empreinte du bundle).
- **Gestes de prod** : `GESTES_PROD.md`, dans l'ordre A → G, ≈ 2 h 30 au total. Première action : A0, puis A1 (récupérer le code).
- **Git** : fait, à ta demande (D-042). La branche `claude/loving-einstein-ag5cc1` est fusionnée dans `main` par la PR 1 (commit de fusion, historique gardé), une fois la CI GitHub verte sous Linux et Windows ; le tag `v0.1.0` marque la fusion. Un `git clone https://github.com/TheDiRocco/BroTrading.git` suffit. Le dossier du chantier (`.ahhh/chantiers/brotrading/`) est dans `main`, comme archive ; supprime-le si tu ne veux pas le garder. **Le dépôt est public** : tout ce dossier, journaux compris, est lisible par tous (aucun secret : scan à chaque commit).
- **Décisions en attente** : aucune.
- **Commandes soumises à approbation non lancées** : aucune.

## 4. État des items

Les 21 items (IT-00 à IT-20) sont `passing`, chacun avec sa preuve dans `FEATURES.json`. Non vérifiés en vrai, par construction : aucun appel n'a pu être fait vers une vraie plateforme (voir §5). Windows : la CI GitHub (`windows-latest`) passe la vérification rapide et le parcours papier de bout en bout (D-042) ; le reste (console, Ctrl+Pause, coffre Windows de ton poste) se vérifie aux gestes B.

| Critère | Tenu | Preuve | Reste à prouver en vrai |
|---|---|---|---|
| CA-1 papier sans clé sous Windows | localement | IT-00, IT-01, IT-06, IT-18 | B1 à B4 sur ton poste |
| CA-2 changer de stratégie | oui | IT-04, IT-17 | — |
| CA-3 Jupiter Swap | localement | IT-07, IT-08, D-024, D-027, IT-16 | C4 (`doctor --deep`), G (5 USD) |
| CA-4 Polymarket | localement | IT-11, IT-19, D-036 | E (setup, sonde, ordre posé puis annulé) |
| CA-5 Kalshi | localement | IT-12, IT-20, D-032, D-040 | D (`probe kalshi` en démo) |
| CA-6 Jupiter Prediction | localement | IT-09, IT-10, D-027, D-036 I | G (5 USD) |
| CA-7 TradingView | oui | IT-13, IT-14, D-037 | F (tunnel, alerte réelle) |
| CA-8 wallet Phantom | localement | IT-02, D-020 | C2 |
| CA-9 Firecrawl | oui | IT-15, IT-16, D-037 | ton instance locale |
| CA-10 limites, kill, consentements | oui | IT-03, IT-05, D-022, D-036, D-040 | — |
| CA-11 matrice API > CLI > MCP | oui | README, IT-17 | — |
| CA-12 audit open source | oui | `AUDIT_FONDATION.md`, G1 | — |

## 5. Qualité et risques résiduels

- **Relectures indépendantes** : une par lot (lots 1 à 8), chacune suivie de décisions (D-020 à D-038), plus un audit final (`preuves/p7/audit_final.md`), et la vérification complète finale, rouge une première fois (D-041 : un test d'arrêt papier instable, deux défauts du banc), puis rejouée après correction : **verte**, 27 sur 27, parcours de bout en bout compris. Verdict de l'audit : « pas prêt » à `0f74f2a`, puis « prêt avec réserves » une fois levés ses deux bloquants (bundle à régénérer, oracle faux de D-032) et les majeurs M-1 à M-4. C'est fait : D-039, D-040, geste E5, bundle régénéré.
- **Tests** :
  - T0 : 0 test ; fin : 32 fichiers d'acceptation, 707 tests (un seul sauté par système : sous Linux, le cas Windows `SO_EXCLUSIVEADDRUSE` ; sous Windows, son jumeau POSIX), plus le scan de secrets, ruff et la vérification des empreintes.
  - Oracles écrits avant le code et gelés (empreintes dans FEATURES).
  - **Tests modifiés**, chacun par une décision et une relecture isolée du seul diff :
    - `tests/conftest.py` (D-034 : sous-processus sans `PYTHONUNBUFFERED`) ;
    - deux cas d'IT-20 remplacés par des cas plus stricts (D-032, D-039) ;
    - un oracle faux de D-032 corrigé (D-039) ;
    - deux cas d'IT-10 remplacés (D-030).
    Aucun affaiblissement, selon chaque relecture isolée.
- **Risques résiduels** (la borne réelle de chacun est le solde du wallet dédié : garde-le petit) :
  - R-001 ordre non voulu, R-002 fuite de clé, R-003 doublures contre API réelles (rien n'a été essayé en vrai), R-004 accès selon le pays (Polymarket bloqué en France, restrictions en Suisse, à vérifier), R-005 Nautilus en préversion, R-006 ordres au repos après une fermeture brutale de la console, R-007 API Kalshi connue par le code et la doc seulement ;
  - **signature à l'aveugle** : le programme de Jupiter Prediction n'est pas restreint (à épingler au premier achat réel, GESTES G) ; un programme connu de Jupiter Swap qui débiterait plus que prévu ne serait pas vu (aucune simulation avant signature) ;
  - **Polymarket hors file D-024** : pas de trace `inflight`, issue ambiguë laissée au client de Nautilus ;
  - **frais réseau Solana** hors PnL et hors perte du jour ; aucune limite de fréquence d'ordres ;
  - **veille, hibernation ou mise à jour Windows** : comme une console fermée, sans prévenir ;
  - **secret du webhook** = jeton au porteur : quiconque le détient passe des ordres jusqu'aux plafonds ;
  - **coffre Windows** lisible par tout programme de ta session ; variables `BROTRADING_*` en clair ;
  - **registre des positions** : il ignore ce qui est fait hors du bot ;
  - **horloge du PC** : un décalage fait refuser les signatures Kalshi ;
  - **RPC Solana public** par défaut ; **compte Kalshi** sans verrou d'instance ;
  - O-135 : arrêt de Kalshi après un statut inconnu, non fixé par un oracle.
- **Bilan de la recherche** : les choix de P2 ont tenu à l'implémentation et à la revérification de P7 (Swap V2 inchangé ; `lastValidBlockHeight` facultatif ; Prediction toujours en bêta ; TradingView reconfirmé). Deux corrections en route :
  - Kalshi par l'adaptateur maison (D-012) ;
  - Polymarket : le Deposit Wallet est le défaut depuis mai 2026 (D-029).

## 6. Constats relevés en route

1. **Environnement de développement** :
   - il pose `PYTHONUNBUFFERED=1`, ce qui coupe les lignes imprimées par morceaux pendant les tests (D-034) ;
   - une boucle d'attente `ps | grep pytest` se voit elle-même ;
   - bash lit un script au fil de l'exécution : ne jamais modifier un script en cours.
2. **GitHub** : l'application « Claude » est installée sur ton compte avec un accès par dépôt. BroGambling est dans la liste, BroTrading non. Une organisation dédiée aux projets menés par des agents éviterait ce piège.
3. **developers.jup.ag** n'est pas joignable depuis l'environnement cloud. Le dépôt `jup-ag/docs` (GitHub) donne les mêmes spécifications.
4. **TradingView** : les webhooks exigent la double authentification et un plan payant (page officielle).

## 7. Pour la suite (propositions, rien n'est créé)

- **Skill de contexte `get-brotrading-context`** : oui. Le chantier est gros, et un agent qui reprend gagnerait à lire d'emblée l'architecture, les invariants et les pièges (`HANDOFF.md` §10).
- **Fiches mémoire proposées** :
  - « auto-compaction : la garder active en autonomie (seuil 1 M) » ;
  - « GitHub : ajouter chaque nouveau dépôt à l'application Claude avant de lancer une session cloud ».
- **Améliorations du skill `ahhh-autonomous-bro`** observées pendant ce chantier :
  - fournir un `run_serial.sh` (verrou et attente sans auto-détection) pour la machine partagée ;
  - copies propres par `git worktree add --detach`, pas `git archive` ;
  - dans les briefs d'oracle, exiger qu'un `KeyboardInterrupt` simulé ne sorte jamais du test ;
  - prévoir le cas « push impossible » dès P0 (bundle comme livraison de repli).
- **Travail futur** :
  - `simulateTransaction` avant signature ;
  - épingler le programme de Jupiter Prediction ;
  - compter les frais Solana dans le PnL ;
  - O-135 ;
  - les mineurs de l'audit non traités (m-4, m-8 à m-13, m-15).

## Prochaine action (moins de 2 minutes)

Sur GitHub, ajoute `BroTrading` à l'application « Claude » (Settings → Applications → Claude → Configure), puis dis-le-moi : je pousse la branche. Sinon, enregistre `brotrading.bundle` dans ton dossier Téléchargements et suis GESTES_PROD, partie A.
